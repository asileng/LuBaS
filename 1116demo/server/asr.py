"""ASR 客户端：4agent 不跑模型，把音频交给外部服务。

两条路径（`ASR_PROVIDER` 选择）：

1. `http`（默认）—— 自建 HTTP 服务，契约见 HANDOFF-A §0.1 / A3：
       POST <ASR_URL>  multipart(file) + Authorization: Bearer <ASR_TOKEN>
       -> {text, segments?, duration_sec}
   目前由 kodwa 上的 faster-whisper 服务提供（D:\\asr\\asr_server.py）。

2. `dashscope` —— 阿里云百炼 Qwen3-ASR-Flash（同步调用）：
       POST .../services/aigc/multimodal-generation/generation
       body: {model, input.messages[0].content[0].audio = data URI, parameters.asr_options}
   单次上限 5 分钟 / 10MB（base64 后），所以本地先按 `DASHSCOPE_CHUNK_SEC` 切片再逐段识别。

4agent 只做：ffmpeg 转码/切片（临时）→ 调外部 → 删临时文件；原始 webm/mp4 永久保留。
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import wave
from pathlib import Path

PROVIDER = (os.environ.get("ASR_PROVIDER") or "http").strip().lower()

ASR_URL = (os.environ.get("ASR_URL") or "").strip()
ASR_TOKEN = (os.environ.get("ASR_TOKEN") or "").strip()
ASR_TIMEOUT = float(os.environ.get("ASR_TIMEOUT", "600"))
ASR_LANG = os.environ.get("ASR_LANG", "en")
ASR_MAX_SEC = float(os.environ.get("ASR_MAX_SEC", "600"))
FFMPEG = os.environ.get("FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("FFPROBE", "ffprobe")

DASHSCOPE_KEY = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
DASHSCOPE_MODEL = os.environ.get("DASHSCOPE_ASR_MODEL", "qwen3-asr-flash")
DASHSCOPE_URL = os.environ.get(
    "DASHSCOPE_ASR_URL",
    "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
)
# 官方限制：单次最长 5 分钟 / base64 后 10MB。留一点余量。
DASHSCOPE_CHUNK_SEC = float(os.environ.get("DASHSCOPE_CHUNK_SEC", "280"))
DASHSCOPE_MAX_BYTES = int(float(os.environ.get("DASHSCOPE_MAX_MB", "9.5")) * 1024 * 1024)


class AsrError(RuntimeError):
    pass


def configured() -> bool:
    if PROVIDER == "dashscope":
        return bool(DASHSCOPE_KEY)
    return bool(ASR_URL and ASR_TOKEN)


def _safe_url() -> str:
    target = DASHSCOPE_URL if PROVIDER == "dashscope" else ASR_URL
    try:
        parsed = urllib.parse.urlsplit(target)
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
    except Exception:  # noqa: BLE001
        return "(invalid url)"


def _to_wav(src: Path, dst: Path) -> float:
    """转 16k 单声道 wav，返回时长（秒）。"""
    try:
        proc = subprocess.run(
            [
                FFMPEG, "-y", "-v", "error",
                "-i", str(src),
                "-ac", "1", "-ar", "16000", "-f", "wav", str(dst),
            ],
            capture_output=True, timeout=300,
        )
    except FileNotFoundError as exc:
        raise AsrError("服务器没有 ffmpeg") from exc
    except subprocess.TimeoutExpired as exc:
        raise AsrError("ffmpeg 转码超时") from exc

    if proc.returncode != 0 or not dst.exists() or dst.stat().st_size < 1000:
        msg = proc.stderr.decode("utf-8", "ignore")[:300]
        raise AsrError(f"音频解码失败：{msg or '文件为空'}")

    with wave.open(str(dst), "rb") as wf:
        frames, rate = wf.getnframes(), wf.getframerate()
    return frames / float(rate or 16000)


def _duration(src: Path) -> float:
    try:
        proc = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(src)],
            capture_output=True, text=True, timeout=60,
        )
        return float((proc.stdout or "").strip() or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0


def _multipart(wav_path: Path) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{wav_path.name}"\r\n'
        "Content-Type: audio/wav\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return b"".join([head, wav_path.read_bytes(), tail]), f"multipart/form-data; boundary={boundary}"


# ---------------------------------------------------------------- http 供应商

def _transcribe_http(path: str | Path) -> dict:
    if not (ASR_URL and ASR_TOKEN):
        raise AsrError("ASR_URL / ASR_TOKEN 未配置")

    src = Path(path)
    if not src.exists():
        raise AsrError(f"文件不存在：{src}")

    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="asr-client-") as tmp:
        wav = Path(tmp) / "audio.wav"
        duration = _to_wav(src, wav)
        if duration < 0.5:
            raise AsrError(f"音频太短（{duration:.1f}s）")
        if duration > ASR_MAX_SEC:
            raise AsrError(f"音频太长（{duration:.0f}s），上限 {ASR_MAX_SEC:.0f}s")

        body, content_type = _multipart(wav)
        req = urllib.request.Request(
            ASR_URL,
            data=body,
            method="POST",
            headers={
                "Content-Type": content_type,
                "Authorization": f"Bearer {ASR_TOKEN}",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=ASR_TIMEOUT) as res:
                raw = res.read()
                status = res.status
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:300]
            raise AsrError(f"ASR HTTP {exc.code}：{detail}") from exc
        except urllib.error.URLError as exc:
            raise AsrError(f"ASR 连接失败：{exc.reason}") from exc
        except TimeoutError as exc:
            raise AsrError(f"ASR 超时（>{ASR_TIMEOUT:.0f}s）") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AsrError(f"ASR 返回不是 JSON（HTTP {status}）：{raw[:200]!r}") from exc

    text = str(data.get("text") or "").strip()
    if not text:
        raise AsrError("ASR 没有识别到语音")

    return {
        "text": text,
        "duration_sec": round(float(data.get("duration_sec") or duration), 1),
        "elapsed_sec": round(time.time() - t0, 1),
        "segments": data.get("segments"),
        "language": data.get("language", ASR_LANG),
    }


# ---------------------------------------------------------------- DashScope（Qwen3-ASR-Flash）

def _dashscope_once(mp3: Path, language: str | None) -> str:
    payload = base64.b64encode(mp3.read_bytes()).decode()
    if len(payload) > DASHSCOPE_MAX_BYTES:
        raise AsrError(
            f"切片 base64 后 {len(payload) / 1024 / 1024:.1f}MB，超过 DashScope 限制"
            f"（{DASHSCOPE_MAX_BYTES / 1024 / 1024:.1f}MB），请调小 DASHSCOPE_CHUNK_SEC"
        )
    asr_options: dict = {"enable_itn": False}
    if language:
        asr_options["language"] = language
    body = {
        "model": DASHSCOPE_MODEL,
        "input": {
            "messages": [
                {"role": "user", "content": [{"audio": f"data:audio/mpeg;base64,{payload}"}]}
            ]
        },
        "parameters": {"asr_options": asr_options},
    }
    req = urllib.request.Request(
        DASHSCOPE_URL,
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {DASHSCOPE_KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=ASR_TIMEOUT) as res:
            raw = res.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:400]
        raise AsrError(f"DashScope HTTP {exc.code}：{detail}") from exc
    except urllib.error.URLError as exc:
        raise AsrError(f"DashScope 连接失败：{exc.reason}") from exc
    except TimeoutError as exc:
        raise AsrError(f"DashScope 超时（>{ASR_TIMEOUT:.0f}s）") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AsrError(f"DashScope 返回不是 JSON：{raw[:200]!r}") from exc

    output = data.get("output") or {}
    text = ""
    for choice in output.get("choices") or []:
        message = choice.get("message") or {}
        for item in message.get("content") or []:
            if isinstance(item, dict) and item.get("text"):
                text += (" " if text else "") + str(item["text"]).strip()
    if not text:
        text = str(output.get("text") or "").strip()
    return text


def _transcribe_dashscope(path: str | Path) -> dict:
    if not DASHSCOPE_KEY:
        raise AsrError("DASHSCOPE_API_KEY 未配置")

    src = Path(path)
    if not src.exists():
        raise AsrError(f"文件不存在：{src}")

    t0 = time.time()
    lang = (ASR_LANG or "").strip() or None
    duration = _duration(src)

    with tempfile.TemporaryDirectory(prefix="asr-ds-") as tmp:
        tmpdir = Path(tmp)
        wav = tmpdir / "src.wav"
        duration = _to_wav(src, wav) or duration
        if duration < 0.5:
            raise AsrError(f"音频太短（{duration:.1f}s）")

        chunk = max(30.0, DASHSCOPE_CHUNK_SEC)
        pieces: list[str] = []
        start = 0.0
        index = 0
        while start < duration - 0.05:
            index += 1
            length = min(chunk, duration - start)
            mp3 = tmpdir / f"part{index:02d}.mp3"
            proc = subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{length:.2f}",
                 "-i", str(wav), "-ac", "1", "-ar", "16000",
                 "-c:a", "libmp3lame", "-b:a", "64k", str(mp3)],
                capture_output=True, timeout=300,
            )
            if proc.returncode != 0 or not mp3.exists() or mp3.stat().st_size < 500:
                msg = proc.stderr.decode("utf-8", "ignore")[:200]
                raise AsrError(f"切片失败（第 {index} 段）：{msg or '空文件'}")
            text = _dashscope_once(mp3, lang)
            if text:
                pieces.append(text)
            start += length

    text = " ".join(pieces).strip()
    if not text:
        raise AsrError("DashScope 没有识别到语音")
    return {
        "text": text,
        "duration_sec": round(duration, 1),
        "elapsed_sec": round(time.time() - t0, 1),
        "segments": [],
        "language": lang or "auto",
    }


# ---------------------------------------------------------------- 入口

def transcribe_file(path: str | Path, provider: str | None = None) -> dict:
    """把本地音频交给外部 ASR。返回 {text, duration_sec, elapsed_sec, segments}。

    provider 可单次覆盖（"http" | "dashscope"），不传就用环境变量 ASR_PROVIDER。
    """
    chosen = (provider or PROVIDER or "http").strip().lower()
    if chosen == "dashscope":
        return _transcribe_dashscope(path)
    return _transcribe_http(path)


def warmup() -> dict:
    """启动时只检查配置，不加载任何模型。"""
    return {
        "ok": configured(),
        "provider": PROVIDER,
        "url": _safe_url(),
        "model": DASHSCOPE_MODEL if PROVIDER == "dashscope" else "faster-whisper-large-v3-turbo",
        "language": ASR_LANG,
        "timeout_sec": ASR_TIMEOUT,
    }


def health() -> dict:
    return {
        "configured": configured(),
        "provider": PROVIDER,
        "url": _safe_url(),
        "model": DASHSCOPE_MODEL if PROVIDER == "dashscope" else "faster-whisper-large-v3-turbo",
        "language": ASR_LANG,
        "timeout_sec": ASR_TIMEOUT,
        "max_audio_sec": ASR_MAX_SEC,
        "chunk_sec": DASHSCOPE_CHUNK_SEC if PROVIDER == "dashscope" else None,
    }

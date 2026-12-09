"""音频修正探针：导入手机录音 + 裁掉开头/结尾并重转（真实 ffmpeg + 真实 ASR）。

场景：单麦录整场时，上一段的收尾会落进下一段开头；或者网络断了只能用手机录。
两个入口都在 /review 里，对应两个接口：

    POST /api/turns/{id}/audio   （source=phone，导入手机录音）
    POST /api/turns/{id}/trim    （start_sec/end_sec，裁切后重新转写并设为主用）

启动（本地临时端口，不碰 8011）：

    ROOM_STATE_FILE=/tmp/opencode/fix-room.json \\
    AUDIO_ROOT=/tmp/opencode/fix-audio \\
    ASR_URL=http://100.68.148.62:9100/transcribe ASR_TOKEN=... ASR_LANG=en \\
    .venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 18032

    .venv/bin/python server/http_probe_audio_fix.py --base http://127.0.0.1:18032 \\
        --audio /tmp/opencode/fake-mic.m4a
"""
from __future__ import annotations

import argparse
import json
import subprocess
import urllib.request
import uuid
from pathlib import Path

FAILS: list[str] = []


def check(name: str, cond, extra: str = "") -> bool:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)
    return bool(cond)


def get(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return json.loads(r.read())


def post_json(base: str, path: str, body: dict):
    req = urllib.request.Request(
        base + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())


def post_file(base: str, path: str, audio: Path, source: str = "phone"):
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{audio.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()
    mid = f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"source\"\r\n\r\n{source}\r\n".encode()
    tail = f"\r\n--{boundary}--\r\n".encode()
    body = head + audio.read_bytes() + mid + tail
    req = urllib.request.Request(
        base + path, data=body, method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18032")
    ap.add_argument("--audio", required=True, help="一段真实英语语音（.m4a/.wav 都行）")
    args = ap.parse_args()
    base = args.base.rstrip("/")
    audio = Path(args.audio)

    post_json(base, "/api/rooms", {
        "motion": "Should we ban social media for children?",
        "plan": [{"seat": "OG1", "side": "gov", "speech_type": "立论", "duration_sec": 420}],
    })

    # ---------------------------------------------------------- 导入手机录音
    up = post_file(base, "/api/turns/1/audio", audio, "phone")
    check("导入手机录音后转写成功", up.get("status") == "transcribed", str(up.get("error") or "")[:80])
    check("手机上传的响应不带全文（只有主持人视图有）", up.get("transcript") is None, str(up.get("transcript"))[:40])
    check("导入时长接近原文件", 8.0 <= float(up.get("duration_sec") or 0) <= 11.0, str(up.get("duration_sec")))
    full = get(base, "/api/current?view=host")["room"]["plan"][0]["transcript"] or ""
    check("导入的转写含 social media", "social media" in full.lower(), full[:100])

    snap = get(base, "/api/current?view=host")["room"]
    t = snap["plan"][0]
    check("手机录音成为主用 take", t["primary_take_id"] == up["take_id"],
          f'{t["primary_take_id"][:8]} vs {up["take_id"][:8]}')
    check("手机 take 来源是 phone", [k["source"] for k in t["takes"]] == ["phone"],
          str([k["source"] for k in t["takes"]]))

    # ---------------------------------------------------------- 裁掉开头
    trim = post_json(base, "/api/turns/1/trim", {
        "take_id": up["take_id"], "start_sec": 4.5,
    })
    tt = trim["plan"][0]
    check("裁切产生新 take（原 take 保留）", len(tt["takes"]) == 2, str([k["source"] for k in tt["takes"]]))
    check("裁切结果来源是 trim", "trim" in [k["source"] for k in tt["takes"]], str([k["source"] for k in tt["takes"]]))
    check("裁切后成为主用", tt["primary_take_id"] != up["take_id"], tt["primary_take_id"][:8])
    cut = tt["transcript"] or ""
    check("裁掉开头后不再有第一句", "banned for children under 16" not in cut.lower(), cut[:100])
    check("裁掉开头后保留后半句", "harmful effect on mental health" in cut.lower(), cut[:120])
    check("裁切时长变短", float(tt["takes"][-1]["duration_sec"] or 0) < 7.0,
          str(tt["takes"][-1]["duration_sec"]))
    check("原 take 仍然可用", [k["status"] for k in tt["takes"]][0] == "transcribed",
          str([(k["source"], k["status"]) for k in tt["takes"]]))

    # ---------------------------------------------------------- 裁掉结尾
    trim2 = post_json(base, "/api/turns/1/trim", {
        "take_id": up["take_id"], "start_sec": 0, "end_sec": 4.0,
    })
    t2 = trim2["plan"][0]
    head_only = t2["transcript"] or ""
    check("裁掉结尾后只剩开头", "banned for children under 16" in head_only.lower()
          and "harmful effect" not in head_only.lower(), head_only[:120])
    check("结尾裁切时长约 4 秒", 3.0 <= float(t2["takes"][-1]["duration_sec"] or 0) <= 4.5,
          str(t2["takes"][-1]["duration_sec"]))

    # ---------------------------------------------------------- 坏参数
    try:
        post_json(base, "/api/turns/1/trim", {"take_id": t2["primary_take_id"], "start_sec": 9, "end_sec": 3})
        check("结尾小于开头被拒绝", False, "没有报错")
    except urllib.error.HTTPError as exc:
        check("结尾小于开头被拒绝", exc.code == 400, f"HTTP {exc.code}")

    if FAILS:
        print("AUDIO FIX PROBE FAILED:", FAILS)
        raise SystemExit(1)
    print("AUDIO FIX PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

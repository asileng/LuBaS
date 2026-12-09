"""A3 真实 HTTP 探针：双路上传、落盘、外部 ASR、主用切换。

    python server/http_probe_a3.py --base http://127.0.0.1:8019 \
        --audio /path/to/english.mp3 --data-dir /path/to/audio

前置：服务已起，ASR_URL/ASR_TOKEN 指向外部 ASR。
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

FAILS: list[str] = []
BASE = ""
DATA_DIR: Path | None = None


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def call(method: str, path: str, body: dict | None = None, expect: int = 200) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            raw, code = res.read(), res.status
    except urllib.error.HTTPError as exc:
        raw, code = exc.read(), exc.code
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"detail": raw.decode("utf-8", "replace")}
    if code != expect:
        check(f"{method} {path} -> {expect}", False, f"got {code}: {parsed}")
    return code, parsed


def multipart_fields(fields: dict) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out: list[bytes] = []
    for name, spec in fields.items():
        if len(spec) == 3:
            filename, content, ctype = spec
            out.append((
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
                f"Content-Type: {ctype}\r\n\r\n"
            ).encode())
            out.append(content)
            out.append(b"\r\n")
        else:
            _, value = spec
            out.append((
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode())
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


def upload(path: str, audio: Path, source: str, take_id: str, timeout: int = 300) -> dict:
    body, ctype = multipart_fields({
        "file": (audio.name or "take.webm", audio.read_bytes(), "application/octet-stream"),
        "source": (None, source),
        "take_id": (None, take_id),
    })
    req = urllib.request.Request(BASE + path, data=body, method="POST",
                                 headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
            code = res.status
    except urllib.error.HTTPError as exc:
        raw, code = exc.read(), exc.code
    try:
        data = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        data = {"detail": raw.decode("utf-8", "replace")}
    if code != 200:
        check(f"POST {path} ({source})", False, f"HTTP {code}: {data}")
    return data


def current() -> dict:
    _, body = call("GET", "/api/current")
    return body.get("room") or {}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8019")
    parser.add_argument("--audio", required=True)
    parser.add_argument("--data-dir", default="")
    args = parser.parse_args()

    global BASE, DATA_DIR
    BASE = args.base.rstrip("/")
    DATA_DIR = Path(args.data_dir) if args.data_dir else None
    audio = Path(args.audio)
    check("测试音频存在", audio.exists() and audio.stat().st_size > 1000, str(audio))

    call("DELETE", "/api/current")

    motion = f"A3 probe {time.strftime('%H:%M:%S')}"
    plan = [
        {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 420},
        {"seat": "OO1", "side": "opp", "speech_type": "Leader of Opposition", "duration_sec": 420},
    ]
    _, room = call("POST", "/api/rooms", {"motion": motion, "plan": plan})
    check("开房 2 行", len(room.get("plan", [])) == 2, f"rows={len(room.get('plan', []))}")
    call("POST", "/api/roles/OG1/claim", {"device_id": "probe-a3-og1", "name": "OG1"})
    call("POST", "/api/roles/OO1/claim", {"device_id": "probe-a3-oo1", "name": "OO1"})
    call("POST", "/api/turns/1/start")
    turn = current()["plan"][0]
    check("第 1 段 recording", turn["status"] == "recording", turn["status"])
    # 真实流程：先点结束（服务端 → uploading），再上传两路
    call("POST", "/api/turns/1/stop")
    turn = current()["plan"][0]
    check("结束后 uploading", turn["status"] == "uploading", turn["status"])

    t0 = time.time()
    console = upload("/api/turns/1/audio", audio, "console", "console-1")
    print(f"  console ASR 用时 {time.time() - t0:.1f}s", flush=True)
    check("console 返回 transcript", bool(console.get("transcript")),
          str(console.get("error"))[:80])
    check("console 返回 audio_path", bool(console.get("audio_path")))

    t1 = time.time()
    phone = upload("/api/turns/1/audio", audio, "phone", "phone-1")
    print(f"  phone ASR 用时 {time.time() - t1:.1f}s", flush=True)
    check("phone 不返回 transcript（仅 host 可见）",
          phone.get("transcript") is None and phone.get("status") == "transcribed",
          str({k: phone.get(k) for k in ("status", "transcript", "error")}))

    room = current()
    turn = room["plan"][0]
    check("两路 take 都在", len(turn["takes"]) == 2, f"takes={len(turn['takes'])}")
    check("状态 ready", turn["status"] == "ready", turn["status"])
    check("默认主用 phone", turn["primary_take_id"] == "phone-1", turn["primary_take_id"])
    phone_take = next((t for t in turn["takes"] if t["take_id"] == "phone-1"), {})
    check("turn 主用 = phone take 文本（host 视图）",
          bool(turn["transcript"]) and turn["transcript"] == phone_take.get("transcript"))
    check("两个 transcript 都非空",
          all(t.get("transcript") for t in turn["takes"]),
          str([t.get("status") for t in turn["takes"]]))

    if DATA_DIR is not None:
        cons = list(DATA_DIR.rglob("*-console.*"))
        phon = list(DATA_DIR.rglob("*-phone.*"))
        check("落盘出现 -console. 文件", bool(cons), str(cons[-1] if cons else ""))
        check("落盘出现 -phone. 文件", bool(phon), str(phon[-1] if phon else ""))
        check("落盘文件非空", all(p.stat().st_size > 1000 for p in cons + phon),
              str([(p.name, p.stat().st_size) for p in cons + phon]))

    _, switched = call("POST", "/api/turns/1/primary", {"take_id": "console-1"})
    if not switched.get("plan"):
        check("主用切换返回房间状态", False, str(switched))
        return
    turn = switched["plan"][0]
    check("手动设 console 为主用", turn["primary_take_id"] == "console-1",
          turn["primary_take_id"])
    check("主用文本切到 console", turn["transcript"] == console.get("transcript"))
    check("primary_locked=True", turn.get("primary_locked") is True)

    call("POST", "/api/turns/2/start")
    call("POST", "/api/turns/2/stop")
    tiny = Path("/tmp/opencode/tiny.webm")
    tiny.write_bytes(b"x" * 120)
    short = upload("/api/turns/2/audio", tiny, "phone", "tiny-1")
    check("过短音频返回 error", bool(short.get("error")), str(short.get("error")))
    turn2 = current()["plan"][1]
    check("过短 take 状态 too_short",
          bool(turn2["takes"]) and turn2["takes"][0]["status"] == "too_short",
          str(turn2["takes"][0]["status"] if turn2["takes"] else None))
    if DATA_DIR is not None:
        check("过短音频文件仍落盘",
              bool(turn2["takes"]) and Path(turn2["takes"][0]["path"]).exists(),
              turn2["takes"][0]["path"] if turn2["takes"] else "")

    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}")
        raise SystemExit(1)
    print("\nA3 PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

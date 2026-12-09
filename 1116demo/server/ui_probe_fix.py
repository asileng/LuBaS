"""复盘页的音频修正入口探针：导入手机录音 + 裁掉开头重转（真实 ffmpeg + 真实 ASR）。

验证的是 /review 上的两个按钮真的能用，而不只是接口能用。

前置（本地临时端口，不碰 8011）：

    ROOM_STATE_FILE=/tmp/opencode/fixui-room.json \\
    AUDIO_ROOT=/tmp/opencode/fixui-audio \\
    ASR_URL=http://100.68.148.62:9100/transcribe ASR_TOKEN=... ASR_LANG=en \\
    .venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 18038

    .venv/bin/python server/ui_probe_fix.py --base http://127.0.0.1:18038 \\
        --console-audio /tmp/opencode/fake-mic.wav --phone-audio /tmp/opencode/fake-mic.m4a
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = os.environ.get(
    "CHROME_BIN", "/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome"
)
SHOTS = Path(__file__).resolve().parents[1] / "docs" / "logs"
FAILS: list[str] = []


def check(name: str, cond, extra: str = "") -> bool:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)
    return bool(cond)


def post_json(base: str, path: str, body: dict):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(),
                                headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def upload(base: str, path: str, audio: Path, source: str):
    boundary = uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{audio.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + audio.read_bytes() + (
        f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"source\"\r\n\r\n{source}\r\n"
        f"\r\n--{boundary}--\r\n"
    ).encode()
    req = urllib.request.Request(base + path, data=body, method="POST",
                                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())


def wait_room(base: str, pred, timeout: float = 240.0) -> dict:
    """等服务器状态收敛（ASR 可能比页面轮询慢）。"""
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = room(base)
        if pred(last):
            return last
        time.sleep(1.5)
    return last


def room(base: str) -> dict:
    with urllib.request.urlopen(base + "/api/current?view=host", timeout=30) as r:
        return json.loads(r.read())["room"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18038")
    ap.add_argument("--console-audio", required=True)
    ap.add_argument("--phone-audio", required=True)
    args = ap.parse_args()
    base = args.base.rstrip("/")

    post_json(base, "/api/rooms", {
        "motion": "Should we ban social media for children?",
        "plan": [{"seat": "OG1", "side": "gov", "speech_type": "立论", "duration_sec": 420},
                 {"seat": "OO1", "side": "opp", "speech_type": "立论", "duration_sec": 420}],
    })
    upload(base, "/api/turns/1/audio", Path(args.console_audio), "console")
    # 第 2 段保持“还没开始”，用来验证 idle 段也能导入
    room_now = room(base)
    check("预置：第 1 段有 1 条录音", len(room_now["plan"][0]["takes"]) == 1,
          str([k["source"] for k in room_now["plan"][0]["takes"]]))

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
        page.goto(base + "/review", wait_until="domcontentloaded")
        page.wait_for_selector(".rv-card", timeout=20000)

        card1 = page.locator("[data-turn-card='1']")
        check("第 1 段有「裁掉开头/结尾」按钮", card1.locator("[data-trim='1']").count() == 1,
              card1.inner_text()[:80].replace("\n", " "))
        check("第 1 段有「导入手机录音」按钮", card1.locator("[data-import='1']").count() == 1)
        check("说明里写了单麦会混上一段", "上一段" in card1.inner_text(), card1.inner_text()[-90:].replace("\n", " "))
        card2 = page.locator("[data-turn-card='2']")
        check("还没开始的段也能导入录音", card2.locator("[data-import='2']").count() == 1,
              card2.inner_text()[:60].replace("\n", " "))

        # ---- 导入手机录音到第 2 段（file input 藏在卡片里）
        page.locator("[data-turn-card='2'] input[data-file='2']").set_input_files(args.phone_audio)
        page.wait_for_function(
            "() => !document.querySelector(\"[data-turn-card='2']\").textContent.includes('这段还没开始')",
            timeout=180000,
        )
        snap = wait_room(base, lambda r: any(
            k["status"] == "transcribed" for k in r["plan"][1]["takes"]))
        t2 = next(t for t in snap["plan"] if t["id"] == 2)
        check("导入后第 2 段有 phone take", any(k["source"] == "phone" for k in t2["takes"]),
              str([k["source"] for k in t2["takes"]]))
        check("导入后第 2 段有转写", "social media" in (t2["transcript"] or "").lower(),
              (t2["transcript"] or "")[:90])
        check("导入的段不再显示「还没开始」", "这段还没开始" not in card2.inner_text(),
              card2.inner_text()[:60].replace("\n", " "))

        # ---- 裁掉开头：两个 prompt，第一个 4.5 秒，第二个留空
        answers = iter(["4.5", ""])
        page.on("dialog", lambda d: d.accept(next(answers, "")) if d.type == "prompt" else d.accept())
        card1.locator("[data-trim='1']").click()
        page.wait_for_function(
            "() => document.querySelectorAll(\"[data-turn-card='1'] .rv-takes .take\").length >= 2",
            timeout=180000,
        )
        snap = wait_room(base, lambda r: any(
            k["source"] == "trim" and k["status"] == "transcribed" for k in r["plan"][0]["takes"]))
        t1 = snap["plan"][0]
        page.wait_for_timeout(500)
        sources = [k["source"] for k in t1["takes"]]
        check("裁切后第 1 段多一条 trim 录音", sources.count("trim") == 1, str(sources))
        check("裁切结果自动设为主用",
              next(k for k in t1["takes"] if k["take_id"] == t1["primary_take_id"])["source"] == "trim",
              str(sources))
        check("裁切后全文从第二句开始", "harmful effect" in (t1["transcript"] or "").lower()
              and "banned for children under 16" not in (t1["transcript"] or "").lower(),
              (t1["transcript"] or "")[:100])

        page.screenshot(path=str(SHOTS / "2026-11-18-review-fix.png"))
        page.set_viewport_size({"width": 390, "height": 900})
        page.wait_for_timeout(400)
        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check("390px 不横向溢出", overflow <= 0, str(overflow))
        page.screenshot(path=str(SHOTS / "2026-11-18-review-fix-390.png"))

        check("无 JS 错误", not errs, "; ".join(errs[:3]))
        browser.close()

    if FAILS:
        print("AUDIO FIX UI PROBE FAILED:", FAILS)
        raise SystemExit(1)
    print("AUDIO FIX UI PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

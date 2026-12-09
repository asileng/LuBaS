"""单设备代录页（/rec）浏览器探针。

覆盖：开新场（4 席模板）→ 全部席位由主持人设备自动接管（观众侧 4/4 已进入，辩手不用点）
→ 直接开始第 1 段录音 → 停止 → 真实上传 + 真实 ASR 转写 → 轮次表/转写区出现文本
→ 下一段按钮 → 暂停/继续 → 换一场回到设置界面。

前置：需要一个真实英语语音的 wav 给 Chromium 当麦克风：

    ffmpeg -y -i <speech>.mp3 -ac 1 -ar 48000 -sample_fmt s16 /tmp/opencode/fake-mic.wav

启动（本地临时端口，不碰 8011）：

    ROOM_STATE_FILE=/tmp/opencode/rec-room.json \\
    AUDIO_ROOT=/tmp/opencode/rec-audio \\
    ASR_URL=http://100.68.148.62:9100/transcribe ASR_TOKEN=... ASR_LANG=en \\
    .venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 18028

    .venv/bin/python server/ui_probe_rec.py --base http://127.0.0.1:18028 \\
        --fake-mic /tmp/opencode/fake-mic.wav
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = os.environ.get(
    "CHROME_BIN",
    "/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome",
)
SHOTS = Path(__file__).resolve().parents[1] / "docs" / "logs"
FAILS: list[str] = []


def check(name: str, cond, extra: str = "") -> bool:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)
    return bool(cond)


def room(base: str, view: str = "host") -> dict:
    with urllib.request.urlopen(f"{base}/api/current?view={view}", timeout=15) as r:
        return json.loads(r.read())["room"]


def wait_turn(base: str, turn_id: int, timeout: float = 200.0) -> dict:
    """等服务器把这一段的上传/转写跑完（status 不再排队）。"""
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        turn = next((t for t in room(base)["plan"] if t["id"] == turn_id), {})
        last = turn
        takes = turn.get("takes") or []
        busy = any(k.get("status") in {"uploading", "transcribing"} for k in takes)
        if takes and not busy and turn.get("status") not in {"uploading", "transcribing"}:
            return turn
        time.sleep(2)
    return last


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:18028")
    ap.add_argument("--fake-mic", required=True)
    ap.add_argument("--stop-after", type=float, default=9.0, help="第 1 段录多久")
    args = ap.parse_args()
    base = args.base.rstrip("/")

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            headless=True,
            args=[
                "--no-sandbox",
                "--use-fake-ui-for-media-stream",
                "--use-fake-device-for-media-stream",
                f"--use-file-for-fake-audio-capture={args.fake_mic}",
            ],
        )
        ctx = browser.new_context(viewport={"width": 1440, "height": 1100})
        page = ctx.new_page()
        errs: list[str] = []
        page.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
        page.on("console", lambda m: errs.append(f"console.{m.type}: {m.text}") if m.type == "error" else None)
        page.on("dialog", lambda d: d.accept())

        page.goto(base + "/rec", wait_until="domcontentloaded")
        check("标题是 AMdebate", "AMdebate" in page.title(), page.title())

        page.fill("#motionInput", "Should we ban social media for children?")
        page.select_option("#templateSelect", "4")
        page.click("#openBtn")
        page.wait_for_selector("#matchBox:not(.hidden)", timeout=20000)

        rows = page.locator("#turns .turn-row").count()
        check("4 席模板开新场", rows == 4, str(rows))
        check("主按钮指向第 1 段", "开始第 1 段" in page.inner_text("#mainBtn"), page.inner_text("#mainBtn"))
        check("结束整场先禁用", page.is_disabled("#endBtn"), page.inner_text("#endBtn"))

        seats = room(base, "audience")["seats"]
        check("观众看到全部席位已进入（不用每人点）", bool(seats) and all(s["entered"] for s in seats), str(seats))

        page.click("#mainBtn")
        page.wait_for_function(
            "() => document.getElementById('stateText').textContent.includes('正在录 OG1')", timeout=20000
        )
        check("开始后进入录音状态", True, page.inner_text("#stateText"))
        check("录音中暂停按钮出现", page.is_visible("#pauseBtn"), page.inner_text("#pauseBtn"))

        time.sleep(args.stop_after)
        page.click("#mainBtn")  # 停止第 1 段
        page.wait_for_function(
            "() => document.getElementById('stateText').textContent.includes('下一位 OO1')", timeout=30000
        )
        check("停止后指向下一位", True, page.inner_text("#stateText"))
        page.wait_for_timeout(1400)  # 防手滑冷却：刚点完结束不立刻开下一段

        t1 = wait_turn(base, 1)
        takes = t1.get("takes") or []
        sizes = [Path(k["path"]).stat().st_size for k in takes if k.get("path") and Path(k["path"]).exists()]
        check("第 1 段有 console take", any(k.get("source") == "console" for k in takes), str([k.get("source") for k in takes]))
        check("录音不是过短", all(k.get("status") != "too_short" for k in takes), str([(k.get("status"), k.get("error")) for k in takes]))
        check("录音时长 ≥ 5 秒", all(float(k.get("duration_sec") or 0) >= 5 for k in takes), str([k.get("duration_sec") for k in takes]))
        check("音频文件 > 5000 bytes", all(s > 5000 for s in sizes) and bool(sizes), str(sizes))
        text = (t1.get("transcript") or "").strip()
        check("第 1 段有真实转写", len(text.split()) >= 5, text[:140])
        check("转写含 social media", "social media" in text.lower(), text[:140])

        page.wait_for_function(
            "() => document.getElementById('transcript').textContent.includes('social media')", timeout=30000
        )
        check("主持人页转写区出现文本", "social media" in page.inner_text("#transcript").lower(), page.inner_text("#transcript")[:140])
        check("下一段主按钮", "开始第 2 段" in page.inner_text("#mainBtn"), page.inner_text("#mainBtn"))
        check("轮次表显示已转写", "已转写" in page.inner_text("#turns"), page.inner_text("#turns").replace("\n", " ")[:160])

        page.screenshot(path=str(SHOTS / "2026-11-18-rec.png"))
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        overflow = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
        check("390px 不横向溢出", overflow <= 0, str(overflow))
        page.screenshot(path=str(SHOTS / "2026-11-18-rec-390.png"))

        page.set_viewport_size({"width": 1440, "height": 1100})
        page.click("#mainBtn")  # 开始第 2 段
        page.wait_for_function(
            "() => document.getElementById('stateText').textContent.includes('正在录 OO1')", timeout=20000
        )
        page.click("#pauseBtn")
        page.wait_for_function(
            "() => document.getElementById('stateText').textContent.includes('已暂停')", timeout=10000
        )
        check("暂停后状态冻结", True, page.inner_text("#stateText"))
        clock_a = page.inner_text("#clock")
        page.wait_for_timeout(2200)
        check("暂停期间计时不走", page.inner_text("#clock") == clock_a, f"{clock_a} -> {page.inner_text('#clock')}")
        page.click("#pauseBtn")
        page.wait_for_function(
            "() => document.getElementById('stateText').textContent.includes('正在录 OO1')", timeout=10000
        )
        check("继续后恢复录音", True, page.inner_text("#stateText"))
        page.click("#mainBtn")  # 停第 2 段
        page.wait_for_timeout(1500)

        # 别的设备开着计时、本页没有录音器：不能假装能上传
        req = urllib.request.Request(f"{base}/api/turns/3/start", data=b"{}",
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            r.read()
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("#matchBox:not(.hidden)", timeout=20000)
        page.wait_for_function(
            "() => document.getElementById('mainBtn').textContent.includes('在别处录')", timeout=20000
        )
        check("别的设备在录时按钮写明只停计时", "在别处录 · 停止计时" in page.inner_text("#mainBtn"), page.inner_text("#mainBtn"))
        check("别的设备在录时不显示暂停", not page.is_visible("#pauseBtn"), page.inner_text("#micState"))
        check("提示本页没有音频", "本页没有音频" in page.inner_text("#micState"), page.inner_text("#micState"))
        page.click("#mainBtn")  # confirm dialog 自动 accept
        page.wait_for_function(
            "() => document.getElementById('stateText').textContent.includes('下一位')", timeout=20000
        )
        t3 = next(t for t in room(base)["plan"] if t["id"] == 3)
        check("停止后没有凭空产生音频", not (t3.get("takes") or []), str([k.get("source") for k in t3.get("takes") or []]))
        deadline = time.time() + 30
        while time.time() < deadline and t3["status"] == "uploading":
            time.sleep(1)
            t3 = next(t for t in room(base)["plan"] if t["id"] == 3)
        check("没有音频的段不会永远挂着上传中", t3["status"] == "error", t3["status"])
        check("没有音频的段写明原因", "没有收到音频" in (t3.get("error") or ""), (t3.get("error") or "")[:80])

        page.click("#newBtn")  # 换一场
        page.wait_for_selector("#setupBox:not(.hidden)", timeout=20000)
        check("换一场回到设置界面", page.is_visible("#setupBox") and not page.is_visible("#matchBox"))

        check("无 JS 错误", not errs, "; ".join(errs[:3]))
        browser.close()

    if FAILS:
        print("REC PROBE FAILED:", FAILS)
        raise SystemExit(1)
    print("REC PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

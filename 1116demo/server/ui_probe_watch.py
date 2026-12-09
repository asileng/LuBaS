"""观众页（/watch）探针：人数、当前说话人、倒计时、转写折叠、暂停冻结、390px。

预置房间（在起 uvicorn 之前，用 server.rooms，不走 ASR）：

    ROOM_STATE_FILE=/tmp/opencode/watch-room.json \
    AUDIO_ROOT=/tmp/opencode/watch-audio \
    .venv/bin/python server/ui_probe_watch.py --seed-only

注意：rooms._ensure_loaded() 会把“上次进程遗留的 recording”改成 interrupted，
所以 --seed-only 只写入轮次表与转写；起服务后由浏览器探针调
POST /api/turns/1/start 开始 30 秒计时。

浏览器检查：

    CHROME_BIN=/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome \
    .venv/bin/python server/ui_probe_watch.py --base http://127.0.0.1:8019
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "logs"
CHROME = os.environ.get(
    "CHROME_BIN",
    "/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome",
)
FAILS: list[str] = []
BASE = ""
T1_TEXT = "观众也应该能跟上论证：第一，儿童注意力有限，平台按停留时长优化会放大成瘾。"
T3_TEXT = "第二，家长端的时长管理工具覆盖率太低，单靠家庭自律不足以抵消产品设计。"


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


# ---------------------------------------------------------------- 预置房间

def seed() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from server import rooms

    rooms.close_room()
    plan = [
        {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 30},
        {"seat": "OO1", "side": "opp", "speech_type": "Leader of Opposition", "duration_sec": 420},
        {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 240},
    ]
    room = rooms.open_room("This House would ban short-video feeds for minors.", plan)
    for turn_id, take_id, text in ((1, "t1-console", T1_TEXT), (3, "t3-console", T3_TEXT)):
        path = rooms.AUDIO_ROOT / "probe" / f"{take_id}.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"RIFF" + b"\0" * 2000)
        rooms.add_take(turn_id, take_id, "console", str(path), 8.0, "stored")
        rooms.set_take_result(turn_id, take_id, status="transcribed",
                              transcript=text, duration_sec=8.0)
    # 夹具：转写先于本轮录音完成，add_take 会把状态推到 ready；
    # 为了让第 1 段能被 start，手动退回 idle（只影响测试房间）。
    turn1 = rooms.current().plan[0]
    turn1.status = "idle"
    rooms.current().save()
    print(f"seeded room={room.motion!r} plan={len(plan)} turns, turn1 idle 30s + 2 transcripts", flush=True)


# ---------------------------------------------------------------- HTTP

def call(method: str, path: str, body: dict | None = None,
         expect: int = 200) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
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


def audience() -> dict:
    _, body = call("GET", "/api/current?view=audience")
    return body.get("room") or {}


# ---------------------------------------------------------------- 浏览器

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8019")
    parser.add_argument("--seed-only", action="store_true")
    args = parser.parse_args()

    if args.seed_only:
        seed()
        return

    global BASE
    BASE = args.base.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    # ---------------------------------------------------------- 接口形状 / 权限
    # 先让 OG1 进入，再开始计时（服务端要求席位已进入）
    call("POST", "/api/roles/OG1/claim", {"device_id": "probe-watch", "name": "小林"})
    cur = audience().get("current")
    if not cur or cur.get("status") != "recording":
        call("POST", "/api/turns/1/start", {})
    cur = audience().get("current")
    if not cur or cur.get("status") != "recording":
        print(f"FAIL  第 1 段没能开始计时：{cur}", flush=True)
        raise SystemExit(1)
    room = audience()
    cur = room.get("current")
    check("audience 有 active/next turn id",
          room.get("active_turn_id") == 1 and room.get("next_turn_id") == 2,
          f"active={room.get('active_turn_id')} next={room.get('next_turn_id')}")
    check("audience current 字段齐全",
          bool(cur) and set(cur) == {"turn_id", "seat", "speech_type", "status",
                                     "remaining_sec", "duration_sec", "paused"},
          str(sorted(cur or {})))
    check("audience next 只有席位/类型/id",
          set(room.get("next") or {}) == {"turn_id", "seat", "speech_type"},
          str(room.get("next")))
    check("audience 无姓名/occupants/plan",
          "occupants" not in room and "plan" not in room
          and all("name" not in s and "by" not in s for s in room.get("seats", [])))
    if cur:
        left1 = cur.get("remaining_sec")
        time.sleep(1.1)
        left2 = (audience().get("current") or {}).get("remaining_sec")
        check("服务端剩余时间在走",
              left1 is not None and left2 is not None and left2 < left1,
              f"{left1} -> {left2}")

    _, seat_view = call("GET", "/api/current?view=seat&seat=OG1&device_id=probe-watch")
    sp = seat_view["room"]["plan"][0]
    check("seat 视图仍然没有转写", "transcript" not in sp
          and all("transcript" not in t for t in sp.get("takes", [])))
    _, host_view = call("GET", "/api/current?view=host")
    check("host 视图仍然有转写", bool(host_view["room"]["plan"][0].get("transcript")))

    # ---------------------------------------------------------- 页面
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True,
                                    args=["--no-sandbox"])
        errors: list[str] = []
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        page.goto(BASE + "/watch", wait_until="domcontentloaded")
        page.wait_for_function(
            "() => /\\d+ \\/ \\d+ 已进入/.test(document.getElementById('count').textContent)",
            timeout=10000,
        )

        check("人数显示 1 / 2 已进入", page.inner_text("#count") == "1 / 2 已进入",
              page.inner_text("#count"))
        check("席位小卡 2 个", page.locator(".seat-chip").count() == 2,
              str(page.locator(".seat-chip").count()))
        check("OG1 标为已进入",
              "on" in (page.locator(".seat-chip", has_text="OG1").get_attribute("class") or ""))
        check("OO1 未进入",
              "on" not in (page.locator(".seat-chip", has_text="OO1").get_attribute("class") or ""))

        page.wait_for_function(
            "() => document.getElementById('nowSeat').textContent.trim() === 'OG1'",
            timeout=10000,
        )
        check("中央显示当前说话人 OG1", page.inner_text("#nowSeat") == "OG1")
        check("中央显示发言类型",
              "Prime Minister" in page.inner_text("#nowType"),
              page.inner_text("#nowType"))
        clock = page.inner_text("#bigClock")
        check("倒计时是 mm:ss", bool(__import__("re").fullmatch(r"\d{2}:\d{2}", clock)), clock)
        check("30 秒内倒计时变红",
              "danger" in (page.locator("#bigClock").get_attribute("class") or ""),
              page.locator("#bigClock").get_attribute("class") or "")

        def clock_sec(text: str) -> int:
            m, s = text.strip().split(":")
            return int(m) * 60 + int(s)

        c1 = clock_sec(clock)
        time.sleep(1.6)
        c2 = clock_sec(page.inner_text("#bigClock"))
        check("前端倒计时在本地递减", c2 < c1, f"{c1}s -> {c2}s")

        # 转写默认只显示最新一条（第 3 段），点开显示全部
        page.wait_for_selector(".tx-item", timeout=10000)
        body_text = page.inner_text("body")
        check("默认只显示 1 条转写", page.locator(".tx-item").count() == 1,
              str(page.locator(".tx-item").count()))
        check("默认显示最新一条（第 3 段）", T3_TEXT in body_text and T1_TEXT not in body_text)
        check("有显示全文按钮", page.inner_text("#toggleTx") == "显示全文",
              page.inner_text("#toggleTx"))

        page.click("#toggleTx")
        page.wait_for_function("() => document.querySelectorAll('.tx-item').length === 2",
                               timeout=5000)
        check("点显示全文后 2 条都在",
              T1_TEXT in page.inner_text("body") and T3_TEXT in page.inner_text("body"))
        check("按钮变为收起", page.inner_text("#toggleTx") == "收起",
              page.inner_text("#toggleTx"))

        page.click("#toggleTx")
        page.wait_for_function("() => document.querySelectorAll('.tx-item').length === 1",
                               timeout=5000)
        check("再点收起恢复 1 条", page.locator(".tx-item").count() == 1)
        check("观众页不显示姓名", "小林" not in page.inner_text("body"))
        check("观众页没有 POI", "POI" not in page.inner_text("body"))
        page.screenshot(path=str(SHOTS / "2026-11-18-watch-live.png"), full_page=True)

        # 暂停后冻结
        _, now_room = call("GET", "/api/current?view=audience")
        if not (now_room.get("current") or {}).get("paused"):
            call("POST", "/api/turns/1/pause", {})
        page.wait_for_function(
            "() => document.getElementById('bigClock').textContent.trim() === '已暂停'",
            timeout=8000,
        )
        check("暂停后中央显示已暂停", page.inner_text("#bigClock") == "已暂停")
        sub1 = page.inner_text("#clockSub")
        check("暂停提示剩余时间已冻结", "计时已冻结" in sub1, sub1)
        time.sleep(2.4)
        sub2 = page.inner_text("#clockSub")
        check("暂停 2.4 秒后剩余时间不变", sub1 == sub2, f"{sub1} -> {sub2}")

        # 390px 无横向溢出
        metrics = page.evaluate(
            "() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})"
        )
        check("390px 无横向溢出", metrics["sw"] <= metrics["cw"],
              f"scrollWidth={metrics['sw']} clientWidth={metrics['cw']}")
        check("观众页只有转写折叠一个按钮", page.locator("button").count() == 1,
              str(page.locator("button").count()))
        check("观众页无 JS 错误", not errors, "; ".join(errors[:3]))

        page.screenshot(path=str(SHOTS / "2026-11-18-watch.png"), full_page=True)
        browser.close()

    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}", flush=True)
        raise SystemExit(1)
    print("\nWATCH UI PROBE ALL CHECKS PASSED", flush=True)


if __name__ == "__main__":
    main()

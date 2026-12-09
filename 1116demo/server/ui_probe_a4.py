"""A4 浏览器探针：身份入口、主持人页、辩手页、观众页、接管、无转写泄露。

    python server/ui_probe_a4.py --base http://127.0.0.1:8019
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = os.environ.get(
    "CHROME_BIN",
    "/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome",
)
FAILS: list[str] = []
SHOTS = Path(__file__).resolve().parents[1] / "docs" / "logs"


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8019")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True,
                                    args=["--no-sandbox"])

        # 主持人页：开房 + 8 席模板
        host_errors: list[str] = []
        host = browser.new_page(viewport={"width": 1440, "height": 1000})
        host.on("pageerror", lambda exc: host_errors.append(f"pageerror: {exc}"))
        host.goto(base + "/host", wait_until="domcontentloaded")
        host.wait_for_selector("#openBox:not(.hidden)", timeout=10000)
        check("主持人页没有二维码", host.locator("#qrImg").count() == 0)
        check("主持人页没有口令门", host.locator("#gate").count() == 0)
        host.fill("#openMotion", "Should we ban social media for children?")
        host.click("#openBtn")
        host.wait_for_selector("#roomBox:not(.hidden)", timeout=10000)
        host.click("#templateBtn")
        host.click("#savePlanBtn")
        host.wait_for_function(
            "() => !document.getElementById('planHint').textContent.includes('未保存')",
            timeout=8000,
        )
        check("主持人页能改赛制/轮次表", host.locator("#planBody tr[data-idx]").count() == 8)

        # 入口页
        entry_errors: list[str] = []
        entry = browser.new_page(viewport={"width": 390, "height": 844})
        entry.on("pageerror", lambda exc: entry_errors.append(f"pageerror: {exc}"))
        entry.goto(base, wait_until="domcontentloaded")
        entry.wait_for_selector("#roleSelect", timeout=10000)
        entry.wait_for_function(
            "() => [...document.getElementById('roleSelect').options].some(o => o.value === 'seat:OG1')",
            timeout=10000,
        )
        values = entry.eval_on_selector_all("#roleSelect option", "els => els.map(e => e.value)")
        check("入口有主持人选项", "host" in values, str(values))
        check("入口有观众选项", "audience" in values, str(values))
        check("入口有席位选项", "seat:OG1" in values and "seat:OG8" not in values, str(values))
        entry.screenshot(path=str(SHOTS / "2026-11-18-A4-entry.png"))

        # 设备 A：入口选 OG1 进入辩手页
        entry.select_option("#roleSelect", "seat:OG1")
        entry.click("#enterBtn")
        a = entry
        a.wait_for_url("**/seat?seat=OG1", timeout=10000)
        a.wait_for_selector("#seatName", timeout=10000)
        check("辩手页显示自己的席位", a.inner_text("#seatName") == "OG1", a.inner_text("#seatName"))
        check("辩手页没有转写正文", a.locator("#transcript").count() == 0)
        check("辩手页只显示转写状态", "还没有录音" in a.inner_text("#takeState"),
              a.inner_text("#takeState"))

        a.reload(wait_until="domcontentloaded")
        a.wait_for_selector("#meBox:not(.hidden)", timeout=10000)
        check("刷新后仍是 OG1", a.inner_text("#seatName") == "OG1", a.inner_text("#seatName"))

        # 观众页
        watch_errors: list[str] = []
        watch = browser.new_page(viewport={"width": 390, "height": 844})
        watch.on("pageerror", lambda exc: watch_errors.append(f"pageerror: {exc}"))
        watch.goto(base + "/watch", wait_until="domcontentloaded")
        watch.wait_for_selector(".seat-chip", timeout=10000)
        check("观众页有 8 个席位卡", watch.locator(".seat-chip").count() == 8,
              str(watch.locator(".seat-chip").count()))
        chip = watch.locator(".seat-chip", has_text="OG1")
        check("观众页显示 OG1 已进入", "on" in (chip.get_attribute("class") or ""),
              chip.get_attribute("class") or "")
        check("观众页不显示姓名", "小林" not in watch.inner_text("body"))
        watch.screenshot(path=str(SHOTS / "2026-11-18-A4-watch.png"))

        # 设备 B：入口选 OG1 → 占用冲突 → 接管
        ctx_b = browser.new_context(viewport={"width": 390, "height": 844})
        b = ctx_b.new_page()
        b.on("dialog", lambda dialog: dialog.accept())
        b_errors: list[str] = []
        b.on("pageerror", lambda exc: b_errors.append(f"pageerror: {exc}"))
        b.goto(base, wait_until="domcontentloaded")
        b.wait_for_function(
            "() => [...document.getElementById('roleSelect').options].some(o => o.value === 'seat:OG1')",
            timeout=10000,
        )
        b.select_option("#roleSelect", "seat:OG1")
        b.click("#enterBtn")
        b.wait_for_url("**/seat?seat=OG1", timeout=10000)
        b.wait_for_selector("#seatName", timeout=10000)
        check("设备 B 接管后进入 OG1", b.inner_text("#seatName") == "OG1",
              b.inner_text("#seatName"))

        a.wait_for_selector("#blocked:not(.hidden)", timeout=10000)
        check("设备 A 被接管后看到阻断提示", True, a.inner_text("#blockedMsg"))
        a.screenshot(path=str(SHOTS / "2026-11-18-A4-seat-blocked.png"))

        # 主持人页仍能看自己的内容（此时还没有转写，只看结构）

        check("主持人页无 JS 错误", not host_errors, "; ".join(host_errors[:3]))
        check("入口/辩手页无 JS 错误", not entry_errors, "; ".join(entry_errors[:3]))
        check("观众页无 JS 错误", not watch_errors, "; ".join(watch_errors[:3]))
        check("设备 B 无 JS 错误", not b_errors, "; ".join(b_errors[:3]))

        host.screenshot(path=str(SHOTS / "2026-11-18-A4-host.png"))
        b.screenshot(path=str(SHOTS / "2026-11-18-A4-seat.png"))
        browser.close()

    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}")
        raise SystemExit(1)
    print("\nA4 UI PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

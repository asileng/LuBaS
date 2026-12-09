"""主持人页（/host）+ 复盘页（/static/review.html）浏览器探针。

覆盖：设置界面（8/4/PF 模板、席位/类型自由文本 + datalist 提示、时长任意秒数、
旧值保留、同席位多段、交叉勾选）→ 保存即开放 →
比赛界面中央大计时器 / 开始·暂停·继续·下一个 / 席位未进入只提示不禁用（容错）→
比赛中回设置页重设时长 / crossfire 控台录音 / 席位被释放也能开始 → 结束辩论跳 /b；
复盘页（全文 / B 线结构 / items / stale / 短转写 / 发布 / 保存结果 zip）。
探针自己用 POST /api/roles/{seat}/claim 让 OG1、OO1、OG2 进入；席位进入只影响提示，不阻止开始（容错）。

预置（必须在启动 uvicorn 之前，同一个 ROOM_STATE_FILE）：

    ROOM_STATE_FILE=/tmp/opencode/host-room.json \\
    AUDIO_ROOT=/tmp/opencode/host-audio \\
    .venv/bin/python server/ui_probe_host.py --seed-only

起服务（本地临时端口，不碰 8011；RESULTS_DIR 也指到临时目录，别写仓库）：

    ROOM_STATE_FILE=/tmp/opencode/host-room.json \\
    AUDIO_ROOT=/tmp/opencode/host-audio \\
    RESULTS_DIR=/tmp/opencode/host-results \\
    ASR_WARMUP=0 \\
    .venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 8019

跑探针：

    CHROME_BIN=/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome \\
    .venv/bin/python server/ui_probe_host.py --base http://127.0.0.1:8019

注意：探针会 DELETE /api/current 清掉预置房间，再通过界面开一个新房间；只能对
临时 ROOM_STATE_FILE 使用。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "logs"
CHROME = os.environ.get(
    "CHROME_BIN",
    "/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome",
)
FAILS: list[str] = []
BASE = ""
MOTION = "This House would ban short-video feeds for minors."

# 预置的复盘内容（形状按 rooms.set_analysis / B 线 structure）
T1_TEXT = (
    "First, children's attention is a scarce resource; feeds optimized for dwell time "
    "make it structurally harder for minors to stop."
)
SHORT_TEXT = "Too short to analyze."          # <20 词：B 线不做分析
T3_TEXT = (
    "Third, the platforms already rank by predicted watch time, so even a well-meaning "
    "default is quickly overwhelmed by optimization for engagement."
)
STRUCTURE = {
    "step1_argumentative_components": [
        {"id": 1, "role": "claim", "text": "注意力是稀缺资源"},
        {"id": 2, "role": "mechanism", "text": "按停留时长优化会放大使用"},
        {"id": 3, "role": "impact", "text": "未成年人更难停止"},
        {"id": 4, "role": "claim", "text": "家长工具覆盖率低"},
        {"id": 5, "role": "impact", "text": "家庭自律不足以抵消产品设计"},
    ],
    "step4_conclusion_identification": {
        "main_conclusion_text": "产品设计层面的默认设置需要监管，而非只靠家庭自律。",
        "main_conclusion_id": 5,
    },
    "step8_implicit_premises": [
        {"text": "监管可以改变默认设置"},
        {"text": "默认设置显著影响使用时长"},
    ],
    "roles": {
        "gaps": ["缺少对「监管可行性」的论证", "impact 没有量化到使用时长"],
    },
}
META = {
    "steps_ok": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11],
    "steps_failed": [12],
    "elapsed_sec": 42.5,
    "llm_calls": 12,
    "raw_text_sha256": hashlib.sha256(T1_TEXT.strip().encode("utf-8")).hexdigest()[:12],
}
META_STALE = dict(META, raw_text_sha256="000000000000")   # 与当前 transcript 不匹配

# 旧房间的赛制值（自由文本类型 + 不在下拉档位里的时长），用 HTTP 写进去，
# 验证前端只显示「现有」选项、不静默改值。
LEGACY_PLAN = [
    {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 120},
    {"seat": "OO1", "side": "opp", "speech_type": "Leader of Opposition", "duration_sec": 120},
    {"seat": "OG2", "side": "gov", "speech_type": "Deputy Prime Minister", "duration_sec": 55},
]
# 同一份计划换成新口径的类型（时长仍用 120/55 秒，好在探针里测暂停和 <=60 变红）
CANON_PLAN = [
    {"seat": "OG1", "side": "gov", "speech_type": "立论", "duration_sec": 120},
    {"seat": "OO1", "side": "opp", "speech_type": "立论", "duration_sec": 120},
    {"seat": "OG2", "side": "gov", "speech_type": "反驳", "duration_sec": 55},
]
ITEMS = [
    {
        "id": "i1",
        "kind": "gap",
        "quote": "about short-video feeds",
        "issue": "缺 impact：没有说明监管后使用时长会降多少",
        "fix": "补一句影响（使用时长 / 睡眠）",
    },
    {
        "id": "i2",
        "kind": "structure",
        "quote": "scarce resource",
        "issue": "机制和结论之间少一步",
        "fix": "加一句把机制接回结论",
    },
]


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def secs(text: str) -> int:
    m = re.fullmatch(r"(\d+):(\d+)", text.strip())
    if not m:
        return -1
    return int(m.group(1)) * 60 + int(m.group(2))


# ---------------------------------------------------------------- 预置房间

def seed() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from server import rooms

    rooms.close_room()
    plan = [
        {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 420},
        {"seat": "OO1", "side": "opp", "speech_type": "Leader of Opposition", "duration_sec": 420},
        {"seat": "OG2", "side": "gov", "speech_type": "Deputy Prime Minister", "duration_sec": 420},
    ]
    room = rooms.open_room(MOTION, plan)
    for seat in ("OG1", "OO1", "OG2"):
        rooms.claim_role(seat, "", "probe-seed-device")   # 现在没有席位进入不能开始
    for turn_id in (1, 2, 3):
        rooms.start_turn(turn_id)
        time.sleep(0.05)
        rooms.stop_turn(turn_id)

    for turn_id, take_id, text in (
        (1, "seed-t1", T1_TEXT),
        (2, "seed-t2", SHORT_TEXT),      # 太短：复盘页不该给「生成分析」
        (3, "seed-t3", T3_TEXT),         # 分析过但转写已变：stale
    ):
        path = rooms.AUDIO_ROOT / "probe" / f"{take_id}.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"RIFF" + b"\0" * 4000)
        rooms.add_take(turn_id, take_id, "console", str(path), 8.0, "stored")
        rooms.set_take_result(turn_id, take_id, status="transcribed",
                              transcript=text, duration_sec=8.0)

    rooms.set_analysis(1, STRUCTURE, ITEMS, META)
    rooms.review_item(1, "i1", "keep")          # 审阅过，等探针点「发布给本席」
    rooms.set_analysis(3, STRUCTURE, ITEMS, META_STALE)
    rooms.review_item(3, "i1", "keep")          # 已审阅但 stale：不该出现发布按钮
    print(f"seeded room={room.motion!r} plan={len(plan)} turns"
          f" (t1 reviewed, t2 short, t3 stale)", flush=True)


# ---------------------------------------------------------------- HTTP

def http_delete_current() -> None:
    req = urllib.request.Request(BASE + "/api/current", method="DELETE")
    with urllib.request.urlopen(req, timeout=10) as res:
        res.read()


def http_download(url: str) -> tuple[int, int]:
    try:
        with urllib.request.urlopen(BASE + url, timeout=20) as res:
            return res.status, len(res.read())
    except urllib.error.HTTPError as exc:
        return exc.code, 0


PROBE_DEVICE = "probe-host-device"


def _post_json(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read().decode() or "{}")


def http_claim(seat: str) -> None:
    _post_json(f"/api/roles/{seat}/claim", {"device_id": PROBE_DEVICE, "name": ""})


def http_release(seat: str) -> None:
    _post_json(f"/api/roles/{seat}/release", {"device_id": PROBE_DEVICE})


def http_put_plan(plan: list[dict]) -> dict:
    req = urllib.request.Request(
        BASE + "/api/plan", data=json.dumps({"plan": plan}).encode(), method="PUT",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read().decode() or "{}")


def http_patch_turn(turn_id: int, patch: dict) -> dict:
    req = urllib.request.Request(
        BASE + f"/api/turns/{turn_id}", data=json.dumps(patch).encode(), method="PATCH",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as res:
        return json.loads(res.read().decode() or "{}")


def http_current() -> dict:
    with urllib.request.urlopen(BASE + "/api/current", timeout=10) as res:
        return json.loads(res.read().decode() or "{}")


# ---------------------------------------------------------------- 浏览器

def run() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True,
                                    args=["--no-sandbox",
                                          "--use-fake-ui-for-media-stream",
                                          "--use-fake-device-for-media-stream"])
        errors: list[str] = []

        # ------------------------------------------------ 复盘页（预置内容）
        review = browser.new_page(viewport={"width": 1440, "height": 1100})
        review.on("pageerror", lambda exc: errors.append(f"review: {exc}"))
        review.on("dialog", lambda d: d.accept())
        review.goto(BASE + "/static/review.html", wait_until="domcontentloaded")
        review.wait_for_selector("[data-turn-card='1']", timeout=10000)
        rv_text = review.inner_text("body")
        check("复盘页列出 3 段", review.locator("[data-turn-card]").count() == 3,
              str(review.locator("[data-turn-card]").count()))
        check("复盘页顶部有总段数与发布数",
              "总段数 3" in review.inner_text("#rvStats") and "待发布" in review.inner_text("#rvStats"),
              review.inner_text("#rvStats").replace("\n", " "))
        check("复盘页显示英文全文", "scarce resource" in rv_text)
        check("复盘页显示 B 线结构摘要",
              "steps_ok" in rv_text and "11/12" in rv_text and "失败步骤：step12" in rv_text,
              rv_text[rv_text.find("steps_ok"):rv_text.find("steps_ok") + 90].replace("\n", " "))
        check("复盘页显示主结论", "默认设置需要监管" in rv_text)
        check("复盘页显示缺口", "监管可行性" in rv_text)
        check("复盘页显示 items 的 quote/issue/fix",
              "about short-video feeds" in rv_text and "缺 impact" in rv_text and "补一句影响" in rv_text)
        check("短发言（<20 词）不给生成分析按钮",
              "发言太短" in review.inner_text("[data-turn-card='2']")
              and review.locator("[data-turn-card='2'] [data-analyze]").count() == 0,
              review.inner_text("[data-turn-card='2']").replace("\n", " ")[-90:])
        check("转写已变的段提示「转写已变，请重新分析」",
              "转写已变，请重新分析" in review.inner_text("[data-turn-card='3']"))
        check("转写已变的段有重新分析入口",
              review.locator("[data-turn-card='3'] [data-analyze]").count() == 1)
        check("转写已变的段不给发布按钮",
              review.locator("[data-turn-card='3'] [data-publish]").count() == 0)
        check("转写已变的 B 线结构标注已过期",
              "已过期" in review.inner_text("[data-turn-card='3']"))
        check("复盘页有返回比赛 / 全员 B 图 / 评委链接",
              review.locator(".rv-back a[href='/host']").count() == 1
              and review.locator(".rv-back a[href='/b']").count() == 1
              and review.locator(".rv-back a[href='/judge']").count() == 1)
        review.screenshot(path=str(SHOTS / "2026-11-18-review.png"))
        review.locator("[data-turn-card='3']").scroll_into_view_if_needed()
        review.wait_for_timeout(200)
        review.screenshot(path=str(SHOTS / "2026-11-18-review-stale.png"))
        review.evaluate("window.scrollTo(0, 0)")

        # 审阅 → 发布（从旧 room.js 迁到复盘页的交互）
        check("已审阅的段出现发布按钮",
              review.locator("[data-turn-card='1'] [data-publish]").count() == 1)
        review.locator("[data-turn-card='1'] [data-review='keep']").nth(1).click()
        review.wait_for_function(
            "() => { const c = document.querySelector(\"[data-turn-card='1']\");"
            " const hs = [...c.querySelectorAll('.rv-item .hint')];"
            " return hs.length > 1 && hs[1].textContent.trim() === 'keep'; }",
            timeout=8000)
        review.wait_for_timeout(250)
        review.locator("[data-turn-card='1'] [data-publish]").click()
        review.wait_for_function(
            "() => document.querySelector(\"[data-turn-card='1']\").textContent.includes('已发布')",
            timeout=10000)
        check("点发布后本段变成已发布", True)
        pill = review.evaluate(
            "() => [...document.querySelectorAll('#rvStats span')].map(s => s.textContent.replace(/\\s+/g, ' ').trim())")
        check("顶部已发布计数变成 1", "已发布 1" in pill, str(pill))

        # 保存结果 → 下载 zip
        check("复盘页有保存结果按钮", review.locator("#saveResultBtn").count() == 1)
        review.click("#saveResultBtn")
        review.wait_for_selector("#saveOut .rv-dl", timeout=20000)
        dl = review.get_attribute("#saveOut .rv-dl", "href") or ""
        out_text = review.inner_text("#saveOut")
        check("保存结果显示保存 id 和下载 zip 链接",
              dl.startswith("/api/results/") and dl.endswith("/download") and "id" in out_text,
              f"{dl} | {out_text[:100]}")
        check("保存结果显示 b_status",
              any(k in out_text for k in ("ok", "skip", "error")), out_text[:120])
        status, size = http_download(dl)
        check("下载链接真的返回 zip", status == 200 and size > 1000, f"{status} / {size} bytes")

        m_review = browser.new_context(viewport={"width": 390, "height": 844})
        rv390 = m_review.new_page()
        rv390.on("pageerror", lambda exc: errors.append(f"review390: {exc}"))
        rv390.goto(BASE + "/static/review.html", wait_until="domcontentloaded")
        rv390.wait_for_selector("[data-turn-card='1']", timeout=10000)
        check("复盘页 390px 不横向溢出",
              bool(rv390.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")),
              str(rv390.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")))
        rv390.screenshot(path=str(SHOTS / "2026-11-18-review-390.png"))
        m_review.close()

        # ------------------------------------------------ 主持：清掉预置，开新房间
        host_ctx = browser.new_context(viewport={"width": 1440, "height": 1000},
                                       permissions=["microphone"])
        host = host_ctx.new_page()
        host_err = lambda exc: errors.append(f"host: {exc}")
        host.on("pageerror", host_err)
        host.on("dialog", lambda d: d.accept())
        host.goto(BASE + "/host", wait_until="domcontentloaded")
        host.wait_for_selector("#roomBox:not(.hidden)", timeout=10000)
        check("预置房间在主持人页是已开放", host.inner_text("#openBadge") == "已开放",
              host.inner_text("#openBadge"))
        check("比赛页也提示转写已变（最近一段 stale）",
              "转写已变" in host.inner_text("#turnStatus"),
              host.inner_text("#turnStatus").replace("\n", " "))

        http_delete_current()
        host.reload(wait_until="domcontentloaded")
        host.wait_for_selector("#openBox:not(.hidden)", timeout=10000)
        check("无房间时只有开房界面", host.locator("#matchBox.hidden").count() == 1)
        check("无房间时 badge 是未开放", host.inner_text("#openBadge") == "未开放")

        host.fill("#openMotion", MOTION)
        host.click("#openBtn")
        host.wait_for_selector("#planPanel", timeout=10000)
        check("开房后仍是设置界面（未开放）",
              host.locator("#matchBox.hidden").count() == 1 and host.inner_text("#openBadge") == "未开放")
        check("轮次表为空时没有开始按钮通道",
              host.locator("#planBody tr[data-idx]").count() == 0)
        seats0 = host.evaluate(
            "async () => ((await (await fetch('/api/current?view=audience')).json()).room || {}).seats || []")
        check("未开放时观众 / 辩手视图没有任何席位", seats0 == [], str(seats0))

        host.click("#templateBtn")
        host.click("#savePlanBtn")
        host.wait_for_selector("#matchBox:not(.hidden)", timeout=10000)
        check("保存 8 席模板后进入比赛界面", True)
        check("保存后 badge 变成已开放", host.inner_text("#openBadge") == "已开放",
              host.inner_text("#openBadge"))
        check("比赛中仍能删房间（换下一场）",
              host.locator("#closeBtn:not(.hidden)").count() == 1)
        seats1 = host.evaluate(
            "async () => ((await (await fetch('/api/current?view=audience')).json()).room || {}).seats || []")
        check("开放后观众 / 辩手视图有 8 个席位", len(seats1) == 8, str(seats1))
        check("保存后提示已开放", "已开放" in host.inner_text("#planHint"),
              host.inner_text("#planHint"))
        check("发言顺序列表是 8 行", host.locator("#orderList .h-order-row").count() == 8,
              str(host.locator("#orderList .h-order-row").count()))
        check("中央显示当前 / 下一位 OG1", host.inner_text("#nowSeat") == "OG1",
              host.inner_text("#nowSeat"))
        check("中央显示 speech_type（模板是「立论」）",
              "立论" in host.inner_text("#nowType"), host.inner_text("#nowType"))
        check("席位 / 类型 / 时长都是可改的输入框",
              host.locator("#planBody input[data-f='seat']").count() == 8
              and host.locator("#planBody input[data-f='speech_type']").count() == 8
              and host.locator("#planBody input[data-f='duration_sec']").count() == 8)
        check("时长是 number 输入框（不再固定下拉）",
              host.locator("#planBody input[data-f='duration_sec'][type='number'][min='1']").count() == 8
              and host.locator("#planBody select[data-f='duration_sec']").count() == 0)
        check("常用值只做 datalist 提示，不限制输入",
              host.locator("#seatChoices option[value='OG1']").count() == 1
              and host.locator("#speech_typeChoices option[value='立论']").count() == 1
              and host.locator("#durationChoices option[value='420']").count() == 1)
        check("每行都有「交叉」勾选框",
              host.locator("#planBody input[data-f='crossfire'][type='checkbox']").count() == 8)
        types8 = host.eval_on_selector_all(
            "#planBody input[data-f='speech_type']",
            "els => els.map(e => e.value)")
        check("8 席模板类型是 立论/反驳/extension/总结",
              types8 == ["立论", "立论", "反驳", "反驳", "extension", "extension", "extension", "总结"],
              str(types8))
        check("CG2 是 extension、CO2 是总结", types8[6] == "extension" and types8[7] == "总结",
              f"CG2={types8[6]} / CO2={types8[7]}")
        durs8 = host.eval_on_selector_all(
            "#planBody input[data-f='duration_sec']",
            "els => els.map(e => e.value)")
        check("8 席模板时长 420×4 + 240×4",
              durs8 == ["420", "420", "420", "420", "240", "240", "240", "240"], str(durs8))
        check("时长可填任意秒数（不是固定档位）",
              host.locator("#planBody tr[data-idx='0'] select[data-f='duration_sec']").count() == 0
              and host.locator("#durationChoices option").count() >= 8)
        clock_px = float(host.evaluate(
            "parseFloat(getComputedStyle(document.getElementById('bigTimer')).fontSize)"))
        check("中央计时器字号够大（>=110px）", clock_px >= 110, f"{clock_px}px")
        check("主按钮在席位没进入时仍可点（容错）",
              host.locator("#nextBtn:not([disabled])").count() == 1
              and "OG1" in host.inner_text("#nextBtn")
              and "未进入" in host.inner_text("#nextBtn"),
              host.inner_text("#nextBtn"))
        check("未开始时不能结束辩论",
              host.locator("#endDebateBtn[disabled]").count() == 1)
        check("未开始时提示还差几段", "还有 8 段没开始" in host.inner_text("#endHint"),
              host.inner_text("#endHint"))

        # ------------------------------------------------ 4 席模板
        host.click("#editBtn")
        host.wait_for_selector("#setupBox:not(.hidden)", timeout=8000)
        host.select_option("#templateSelect", "4")
        host.click("#templateBtn")
        check("4 席模板是 4 行", host.locator("#planBody tr[data-idx]").count() == 4,
              str(host.locator("#planBody tr[data-idx]").count()))
        check("应用模板后摘要行数同步", "4 段" in host.inner_text("#planSummary"),
              host.inner_text("#planSummary"))
        seats4 = host.eval_on_selector_all(
            "#planBody input[data-f='seat']", "els => els.map(e => e.value)")
        check("4 席模板席位是 OG1 OO1 OG2 OO2",
              seats4 == ["OG1", "OO1", "OG2", "OO2"], str(seats4))
        host.wait_for_function(
            "() => getComputedStyle(document.getElementById('toast')).opacity === '0'", timeout=6000)
        host.screenshot(path=str(SHOTS / "2026-11-18-host-setup.png"))
        host.click("#savePlanBtn")
        host.wait_for_selector("#matchBox:not(.hidden)", timeout=8000)
        check("4 席保存后比赛界面是 4 行",
              host.locator("#orderList .h-order-row").count() == 4,
              str(host.locator("#orderList .h-order-row").count()))
        check("4 席提示还有 4 段没开始", "还有 4 段没开始" in host.inner_text("#endHint"),
              host.inner_text("#endHint"))

        # ------------------------------------------------ 加一行占位 + 前端校验
        host.click("#editBtn")
        host.wait_for_selector("#setupBox:not(.hidden)", timeout=8000)
        host.click("#addRowBtn")
        seat_ph = host.locator("#planBody tr[data-idx='4'] input[data-f='seat']").input_value()
        type_ph = host.locator("#planBody tr[data-idx='4'] input[data-f='speech_type']").input_value()
        check("加一行是空占位", seat_ph == "" and type_ph == "",
              f"{seat_ph!r} / {type_ph!r}")
        host.locator("[data-del]").last.click()
        host.wait_for_timeout(120)
        check("删掉空行回到 4 行", host.locator("#planBody tr[data-idx]").count() == 4)
        # 同一席位可出现多次：把第 2 行也改成 OG1，保存应成功。
        host.fill("#planBody tr[data-idx='1'] input[data-f='seat']", "OG1")
        host.click("#savePlanBtn")
        host.wait_for_selector("#matchBox:not(.hidden)", timeout=8000)
        seats_after = host.eval_on_selector_all(
            "#orderList .h-order-seat", "els => els.map(e => e.textContent.trim())")
        check("同一席位可以重复出现（保存成功）",
              seats_after.count("OG1") == 2, str(seats_after))
        check("重复席位不再被前端拦住", "重复" not in host.inner_text("#planHint"),
              host.inner_text("#planHint"))

        # ------------------------------------------------ 旧值房间 + 3 段计时计划（HTTP）
        http_put_plan(LEGACY_PLAN)
        host.reload(wait_until="domcontentloaded")
        host.wait_for_selector("#matchBox:not(.hidden)", timeout=10000)
        legacy_type = host.eval_on_selector(
            "#planBody tr[data-idx='0'] input[data-f='speech_type']", "el => el.value")
        legacy_dur = host.eval_on_selector(
            "#planBody tr[data-idx='0'] input[data-f='duration_sec']", "el => el.value")
        check("旧 speech_type 原样保留", legacy_type == "Prime Minister", legacy_type)
        check("旧时长 120 原样保留（非固定档位也能显示）", legacy_dur == "120", str(legacy_dur))
        check("旧值房间仍可自由改文本",
              host.locator("#planBody input[data-f='seat'], #planBody input[data-f='speech_type']")
              .count() == 6)
        check("3 段计时计划已加载",
              host.locator("#orderList .h-order-row").count() == 3,
              str(host.locator("#orderList .h-order-row").count()))
        check("短计划提示还有 3 段没开始", "还有 3 段没开始" in host.inner_text("#endHint"),
              host.inner_text("#endHint"))

        # 用新口径类型再存一次（时长仍 120/55 秒，用来测计时/变红）
        http_put_plan(CANON_PLAN)
        host.reload(wait_until="domcontentloaded")
        host.wait_for_selector("#matchBox:not(.hidden)", timeout=10000)
        check("新口径类型（立论/反驳）已生效",
              "立论" in host.inner_text("#nowType"), host.inner_text("#nowType"))

        # ------------------------------------------------ 没进入的席位也能开始（容错）
        check("没进入席位时主按钮仍可点",
              host.locator("#nextBtn:not([disabled])").count() == 1,
              host.inner_text("#nextBtn"))
        check("没进入时按钮写明未进入但仍可开始",
              "OG1" in host.inner_text("#nextBtn")
              and "未进入" in host.inner_text("#nextBtn"),
              host.inner_text("#nextBtn"))
        check("没进入时中央提示仍可开始（不是门禁）",
              "OG1 还没进入" in host.inner_text("#seatGate")
              and "仍可开始" in host.inner_text("#seatGate"),
              host.inner_text("#seatGate"))
        check("已进入人数是 0 / 3", host.inner_text("#seatCount") == "0 / 3 已进入",
              host.inner_text("#seatCount"))
        check("席位卡 3 个且都没亮",
              host.locator("#seatChips .h-seat-chip").count() == 3
              and host.locator("#seatChips .h-seat-chip.on").count() == 0)
        check("缺哪些席位直接列席位号",
              "还没进入：OG1、OO1、OG2" in host.inner_text("#seatMissing"),
              host.inner_text("#seatMissing"))

        http_claim("OG1")
        host.wait_for_function(
            "() => document.getElementById('nextBtn').textContent.trim() === '开始第 1 段 · OG1'",
            timeout=6000)
        check("claim OG1 后主按钮变成开始第 1 段 · OG1", True, host.inner_text("#nextBtn"))
        check("claim OG1 后已进入人数是 1 / 3",
              host.inner_text("#seatCount") == "1 / 3 已进入", host.inner_text("#seatCount"))
        check("claim OG1 后席位卡亮 1 个",
              host.locator("#seatChips .h-seat-chip.on").count() == 1)

        # ------------------------------------------------ 计时 / 暂停 / 继续
        host.uncheck("#consoleRec")
        host.click("#nextBtn")
        host.wait_for_function(
            "() => document.getElementById('runBadge').textContent === '进行中'", timeout=8000)
        check("开始时中央是 OG1 计时中",
              host.inner_text("#nowSeat") == "OG1" and "立论" in host.inner_text("#nowType"))
        t1 = secs(host.inner_text("#bigTimer"))
        host.wait_for_timeout(1400)
        t2 = secs(host.inner_text("#bigTimer"))
        check("计时在走", t1 > 0 and t2 < t1, f"{t1}s → {t2}s")

        host.click("#pauseBtn")
        host.wait_for_function(
            "() => document.getElementById('bigTimer').textContent === '已暂停'", timeout=5000)
        rem1 = host.inner_text("#bigTimerLabel")
        host.wait_for_timeout(1400)
        rem2 = host.inner_text("#bigTimerLabel")
        check("暂停后大字显示已暂停", host.inner_text("#bigTimer") == "已暂停")
        check("暂停后剩余时间冻结", rem1 == rem2 and "剩余" in rem2, f"{rem1} / {rem2}")
        check("暂停中仍不能结束辩论",
              host.locator("#endDebateBtn[disabled]").count() == 1)
        check("暂停中提示还有 2 段没开始", "还有 2 段没开始" in host.inner_text("#endHint"),
              host.inner_text("#endHint"))

        host.click("#pauseBtn")
        host.wait_for_function(
            "() => /^\\d\\d:\\d\\d$/.test(document.getElementById('bigTimer').textContent)"
            " && document.getElementById('runBadge').textContent === '进行中'", timeout=5000)
        t3 = secs(host.inner_text("#bigTimer"))
        host.wait_for_timeout(1300)
        t4 = secs(host.inner_text("#bigTimer"))
        check("继续后计时重新走", t4 < t3, f"{t3}s → {t4}s")

        # ------------------------------------------------ 下一个：下一席没进入也照走（容错）
        check("下一席 OO1 没进入时主按钮仍可点",
              host.locator("#nextBtn:not([disabled])").count() == 1
              and "下一个" in host.inner_text("#nextBtn")
              and "未进入" in host.inner_text("#nextBtn"),
              host.inner_text("#nextBtn"))
        check("未进入提示指向 OO1 且写明容错",
              "OO1 还没进入" in host.inner_text("#seatGate")
              and "仍可开始" in host.inner_text("#seatGate"),
              host.inner_text("#seatGate"))

        http_claim("OO1")
        host.wait_for_function(
            "() => { const b = document.getElementById('nextBtn');"
            " return !b.disabled && b.textContent.trim() === '下一个'; }", timeout=6000)
        host.click("#nextBtn")
        host.wait_for_function(
            "() => document.getElementById('nowSeat').textContent === 'OO1'"
            " && document.getElementById('runBadge').textContent === '进行中'", timeout=8000)
        check("「下一个」结束第 1 段并开始第 2 段 OO1", host.inner_text("#nowSeat") == "OO1")
        check("上一段在顺序列表里标为已结束",
              "done" in (host.get_attribute("#orderList [data-turn='1']", "class") or ""),
              host.get_attribute("#orderList [data-turn='1']", "class") or "")
        check("当前段在顺序列表里高亮",
              "on" in (host.get_attribute("#orderList [data-turn='2']", "class") or ""))
        check("本段状态区只给状态不给全文",
              "#2 OO1" in host.inner_text("#turnStatus")
              and "scarce resource" not in host.inner_text("#turnStatus"),
              host.inner_text("#turnStatus").replace("\n", " "))
        check("没进入的 OG2 在顺序列表里写未进入",
              "未进入" in host.inner_text("#orderList [data-turn='3']"),
              host.inner_text("#orderList [data-turn='3']").replace("\n", " "))

        # ------------------------------------------------ 席位被释放也能开始（容错）
        http_release("OG2")   # OG2 从未进入；先进入再释放，验证服务端不再门禁
        http_claim("OG2")
        host.wait_for_function(
            "() => !document.getElementById('nextBtn').textContent.includes('未进入')",
            timeout=6000)
        http_release("OG2")
        host.wait_for_function(
            "() => document.getElementById('seatGate').textContent.includes('OG2 还没进入')",
            timeout=6000)
        host.click("#nextBtn")
        host.wait_for_function(
            "() => document.getElementById('runBadge').textContent === '进行中'"
            " && document.getElementById('nowSeat').textContent === 'OG2'", timeout=8000)
        check("席位被释放后仍能开始（容错）", host.inner_text("#nowSeat") == "OG2",
              host.inner_text("#nextBtn"))
        check("第 2 段已被「下一个」结束",
              "done" in (host.get_attribute("#orderList [data-turn='2']", "class") or ""),
              host.get_attribute("#orderList [data-turn='2']", "class") or "")
        check("剩余 <=60 秒计时器变红",
              "danger" in (host.get_attribute("#bigTimer", "class") or ""),
              host.get_attribute("#bigTimer", "class") or "")
        check("全部开始后可以结束辩论",
              host.locator("#endDebateBtn[disabled]").count() == 0)
        check("全部开始后提示可以结束",
              "全部 3 段都开始了" in host.inner_text("#endHint"), host.inner_text("#endHint"))
        host.wait_for_function(
            "() => getComputedStyle(document.getElementById('toast')).opacity === '0'", timeout=6000)
        host.screenshot(path=str(SHOTS / "2026-11-18-host-flow.png"))

        m_ctx = browser.new_context(viewport={"width": 390, "height": 844})
        m = m_ctx.new_page()
        m.on("pageerror", lambda exc: errors.append(f"host390: {exc}"))
        m.goto(BASE + "/host", wait_until="domcontentloaded")
        m.wait_for_selector("#matchBox:not(.hidden)", timeout=10000)
        check("比赛界面手机 390px 不横向溢出",
              bool(m.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 2")),
              str(m.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")))
        m_clock = float(m.evaluate(
            "parseFloat(getComputedStyle(document.getElementById('bigTimer')).fontSize)"))
        check("手机计时器字号 ~64px", 60 <= m_clock <= 70, f"{m_clock}px")
        m.screenshot(path=str(SHOTS / "2026-11-18-host-390.png"))
        m_ctx.close()

        # ------------------------------------------------ 结束辩论 → /b → 复盘
        check("主持人页与预置复盘页没有 JS 错误", not errors, "; ".join(errors[:3]))
        host.remove_listener("pageerror", host_err)

        host.click("#endDebateBtn")
        host.wait_for_url("**/b", timeout=10000)
        check("结束辩论跳到 /b（全员 B 图）", host.url.rstrip("/").endswith("/b"), host.url)

        rv_errors: list[str] = []
        host.on("pageerror", lambda exc: rv_errors.append(f"review: {exc}"))
        host.goto(BASE + "/static/review.html", wait_until="domcontentloaded")
        host.wait_for_selector("[data-turn-card='1']", timeout=10000)
        check("复盘页按轮次列出 3 段", host.locator("[data-turn-card]").count() == 3,
              str(host.locator("[data-turn-card]").count()))
        check("复盘页统计总段数 3", "总段数" in host.inner_text("#rvStats")
              and "3" in host.inner_text("#rvStats"), host.inner_text("#rvStats").replace("\n", " "))
        check("没转写的段在复盘页说明还没有文本",
              "还没有转写文本" in host.inner_text("[data-turn-card='1']"))
        check("复盘页可以回比赛", host.locator(".rv-back a[href='/host']").count() == 1)
        check("复盘页可以跳全员 B 图 / 评委",
              host.locator(".rv-back a[href='/b']").count() == 1
              and host.locator(".rv-back a[href='/judge']").count() == 1)

        host.click("#saveResultBtn")
        host.wait_for_selector("#saveOut .rv-dl", timeout=20000)
        dl2 = host.get_attribute("#saveOut .rv-dl", "href") or ""
        out2 = host.inner_text("#saveOut")
        check("赛后新房间也能保存结果", dl2.startswith("/api/results/") and "id" in out2,
              f"{dl2} | {out2[:100]}")
        check("没有 structure 时 b_status 说明跳过", "skip" in out2, out2[:120])
        status2, size2 = http_download(dl2)
        check("赛后下载链接返回 zip", status2 == 200 and size2 > 500,
              f"{status2} / {size2} bytes")
        check("赛后复盘页没有 JS 错误", not rv_errors, "; ".join(rv_errors[:3]))

        # ------------------------------------------------ 回比赛 → 删房间 → 再开一场
        host.click(".rv-back a[href='/host']")
        host.wait_for_selector("#roomBox:not(.hidden)", timeout=10000)
        host.click("#closeBtn")
        host.wait_for_selector("#openBox:not(.hidden)", timeout=10000)
        host.wait_for_timeout(400)
        check("删房间后回到未开放 / 设置界面",
              host.inner_text("#openBadge") == "未开放"
              and host.locator("#matchBox.hidden").count() == 1)
        check("没房间时不显示删除按钮",
              host.locator("#closeBtn.hidden").count() == 1)

        # ------------------------------------------------ PF / crossfire / 比赛中重设时长
        print("\n--- PF / crossfire / 比赛中重设时长 ---")
        pf_errors: list[str] = []
        host.on("pageerror", lambda exc: pf_errors.append(f"pf-host: {exc}"))
        host.goto(BASE + "/host", wait_until="domcontentloaded")
        host.wait_for_selector("#openBox:not(.hidden)", timeout=10000)
        host.fill("#openMotion", MOTION)
        host.click("#openBtn")
        host.wait_for_selector("#planPanel", timeout=10000)
        host.select_option("#templateSelect", "pf")
        host.click("#templateBtn")
        host.wait_for_function(
            "() => document.querySelectorAll('#planBody tr[data-idx]').length === 11",
            timeout=8000)
        check("PF 模板有 11 段", host.locator("#planBody tr[data-idx]").count() == 11)
        pf_seats = host.eval_on_selector_all(
            "#planBody input[data-f='seat']", "els => els.map(e => e.value)")
        check("PF 模板同一辩手多次发言",
              pf_seats.count("PRO1") == 2 and pf_seats.count("CON1") == 2
              and pf_seats.count("PRO2") == 2 and pf_seats.count("CON2") == 2,
              str(pf_seats))
        cross_seats = host.eval_on_selector_all(
            "#planBody tr.crossfire-row input[data-f='seat']",
            "els => els.map(e => e.value)")
        check("PF 模板 3 段 crossfire 自动勾上",
              len(cross_seats) == 3 and "×" in cross_seats[0], str(cross_seats))

        # 席位进入只影响提示：crossfire 不占席位，普通段没进入也能 start。
        pf_plan = [
            {"seat": "PRO1", "side": "gov", "speech_type": "立论", "duration_sec": 240},
            {"seat": "PRO1 × CON1", "side": "gov", "speech_type": "crossfire",
             "kind": "crossfire", "duration_sec": 180},
        ]
        r = http_put_plan(pf_plan)
        pf_ids = [t["id"] for t in r["plan"]]
        check("crossfire 段带 kind=crossfire", r["plan"][1].get("kind") == "crossfire",
              str(r["plan"][1]))
        check("普通段仍是 kind=speech", r["plan"][0].get("kind") == "speech",
              str(r["plan"][0]))
        r = _post_json(f"/api/turns/{pf_ids[0]}/start", {})
        check("PF 普通段没进入席位也能开始（容错）",
              any(t["id"] == pf_ids[0] and t["status"] == "recording" for t in r["plan"]),
              str([t for t in r["plan"] if t["id"] == pf_ids[0]]))
        _post_json(f"/api/turns/{pf_ids[0]}/stop", {})
        r = _post_json(f"/api/turns/{pf_ids[1]}/start", {})
        check("crossfire 无席位可直接开始",
              any(t["id"] == pf_ids[1] and t["status"] == "recording" for t in r["plan"]),
              str([t for t in r["plan"] if t["id"] == pf_ids[1]]))
        r = http_patch_turn(pf_ids[1], {"duration_sec": 150})
        check("比赛中可改 crossfire 时长", r["duration_sec"] == 150, str(r["duration_sec"]))
        check("改时长后剩余按现算", 148 <= r["remaining_sec"] <= 150,
              str(r["remaining_sec"]))
        try:
            http_patch_turn(pf_ids[1], {"seat": "OTHER"})
            check("已开始的段改席位被拒（不应）", False)
        except urllib.error.HTTPError as e:
            check("已开始的段不能改席位", e.code == 409, str(e.code))
        http_patch_turn(pf_ids[1], {"duration_sec": 180})
        http_delete_current()

        # UI 全流程：PF 模板 → 普通段占位走完 → crossfire 不进入也能开始 →
        # 即使没勾选也强制控台录音 → 比赛中回设置页改时长。
        host.goto(BASE + "/host", wait_until="domcontentloaded")
        host.wait_for_selector("#openBox:not(.hidden)", timeout=10000)
        host.fill("#openMotion", MOTION)
        host.click("#openBtn")
        host.wait_for_selector("#planPanel", timeout=10000)
        host.select_option("#templateSelect", "pf")
        host.click("#templateBtn")
        host.wait_for_function(
            "() => document.querySelectorAll('#planBody tr[data-idx]').length === 11",
            timeout=8000)
        host.click("#savePlanBtn")
        host.wait_for_selector("#matchBox:not(.hidden)", timeout=8000)
        check("比赛页 11 段", "11 段" in host.inner_text("#orderSummary"),
              host.inner_text("#orderSummary"))
        host.wait_for_function(
            "() => document.getElementById('seatCount').textContent.includes('/ 4 已进入')",
            timeout=6000)
        check("crossfire 行不占席位点名",
              "/ 4 已进入" in host.inner_text("#seatCount"),
              host.inner_text("#seatCount"))
        # 没进入 PRO1 也能直接开始第一段；再点「下一个」进入 crossfire。
        host.uncheck("#consoleRec")
        host.wait_for_function(
            "() => !document.getElementById('nextBtn').disabled", timeout=8000)
        host.click("#nextBtn")   # 没进入 PRO1 也直接开始第一段（容错）
        host.wait_for_function(
            "() => document.getElementById('nowSeat').textContent === 'PRO1'"
            " && document.getElementById('runBadge').textContent === '进行中'", timeout=8000)
        check("没进入 PRO1 也能开始普通段（容错）",
              host.inner_text("#nowSeat") == "PRO1", host.inner_text("#nowSeat"))
        # PF 模板顺序是 PRO1 立论 → CON1 立论 → crossfire；先把前两段走完。
        host.click("#nextBtn")
        host.wait_for_function(
            "() => document.getElementById('nowSeat').textContent === 'CON1'"
            " && document.getElementById('runBadge').textContent === '进行中'", timeout=8000)
        host.wait_for_function(
            "() => document.getElementById('seatGate').textContent.includes('交叉质询')",
            timeout=8000)
        check("下一段显示交叉质询且不需要席位",
              "交叉质询" in host.inner_text("#seatGate")
              and "不需要席位进入" in host.inner_text("#seatGate"),
              host.inner_text("#seatGate").replace("\n", " "))
        host.click("#nextBtn")   # 结束第一段，开始 crossfire
        host.wait_for_function(
            "() => document.getElementById('micState').textContent.includes('录音中')",
            timeout=10000)
        check("取消勾选仍强制控台录音（crossfire）",
              "录音中" in host.inner_text("#micState"), host.inner_text("#micState"))
        check("当前类型显示交叉质询",
              "交叉质询" in host.inner_text("#nowType"), host.inner_text("#nowType"))
        cur = http_current()["room"]
        check("当前段就是 crossfire",
              cur["plan"][2]["kind"] == "crossfire",
              str(cur["plan"][2].get("kind")))
        # 比赛中回设置页改时长：正在跑的 crossfire 段时长输入框仍可编辑。
        host.click("#editBtn")
        host.wait_for_selector("#setupBox:not(.hidden)")
        host.wait_for_function(
            "() => document.querySelectorAll('#planBody input[data-f=\"duration_sec\"]').length === 11",
            timeout=8000)
        check("比赛中设置页时长仍是输入框（未锁死）",
              host.locator("#planBody input[data-f='duration_sec']").count() == 11)
        host.fill("#planBody tr[data-idx='2'] input[data-f='duration_sec']", "150")
        host.click("#savePlanBtn")
        host.wait_for_timeout(500)
        check("比赛中重设时长提示成功",
              "已保存" in host.inner_text("#planHint"), host.inner_text("#planHint"))
        ch = http_current()["room"]
        cf = next((t for t in ch["plan"] if t.get("kind") == "crossfire"), None)
        check("界面重设的时长写回后端", bool(cf and cf["duration_sec"] == 150),
              str(cf and cf["duration_sec"]))
        rem = cf["remaining_sec"] if cf else None
        check("已开始段剩余随新时长现算（约 148–150 秒）",
              rem is not None and 145 <= rem <= 150, str(rem))
        host.click("#backToMatchBtn")
        host.wait_for_selector("#matchBox:not(.hidden)")
        host.click("#pauseBtn")
        host.wait_for_function(
            "() => document.getElementById('runBadge').textContent.includes('已暂停')",
            timeout=8000)
        host.click("#pauseBtn")
        host.wait_for_function(
            "() => document.getElementById('runBadge').textContent.includes('进行中')",
            timeout=8000)
        check("PF / crossfire 流程没有 JS 错误", not pf_errors, "; ".join(pf_errors[:3]))

        browser.close()


def main() -> None:
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8019")
    ap.add_argument("--seed-only", action="store_true",
                    help="只把预置房间写进 ROOM_STATE_FILE，然后退出（起服务前跑）")
    args = ap.parse_args()
    BASE = args.base.rstrip("/")

    if args.seed_only:
        seed()
        return

    run()
    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}")
        raise SystemExit(1)
    print("\nHOST / REVIEW UI PROBE ALL CHECKS PASSED")


if __name__ == "__main__":
    main()

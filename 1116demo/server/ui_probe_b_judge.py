"""全员 B 图页（/b）+ 评委打分（/judge）探针。

预置房间（起 uvicorn 之前，用 server.rooms，不走 ASR / 不走 LLM）：

    cd /home/lulu444/LuBP
    ROOM_STATE_FILE=/tmp/opencode/b-room.json \
    AUDIO_ROOT=/tmp/opencode/b-audio \
    JUDGE_FILE=/tmp/opencode/b-judge.json \
    RESULTS_DIR=/tmp/opencode/b-results \
    .venv/bin/python 1116demo/server/ui_probe_b_judge.py --seed-only

起服务（127.0.0.1:18023）：

    ROOM_STATE_FILE=... AUDIO_ROOT=... JUDGE_FILE=... RESULTS_DIR=... ASR_WARMUP=0 \
    .venv/bin/python -m uvicorn server.app:app --host 127.0.0.1 --port 18023

浏览器检查（JUDGE_FILE 要给探针，才能核对落盘内容）：

    CHROME_BIN=/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome \
    JUDGE_FILE=/tmp/opencode/b-judge.json \
    .venv/bin/python 1116demo/server/ui_probe_b_judge.py --base http://127.0.0.1:18023

检查范围：/b 200 + 多席 tab + 无姓名/无分数 + 390px 无横向溢出 + 下载按钮真的
得到 zip；/watch 与 /seat 的 B 入口；/judge 16 个 rubric 维度、保存与回读、
评分不进 /b。

夹具说明：`rooms.start_turn()` 要求席位已进入，所以 seed 先按席位 claim
（/seat 探针用同一台 device 的 device_id），再走真实的 start/stop 得到
phase=completed，不直接改 started_at。席位里混了 `LOB1`（非标准），并在分析后
改掉该席转写，用来验证 analysis_stale 提示不挡 /b。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]        # 1116demo/
DEMO = ROOT                                       # 1116demo/
SHOTS = DEMO / "docs" / "logs"
CHROME = os.environ.get(
    "CHROME_BIN",
    "/home/lulu444/.cache/ms-playwright/chromium-1223/chrome-linux64/chrome",
)
FAILS: list[str] = []
BASE = ""

MOTION = "This House would ban short-video feeds for minors."
JUDGE_NAME = "小林"
JUDGE_REASON = "第二段用数字说明了危害，但没给时间范围，所以 Problem Identification 给 6。"
JUDGE_DEVICE = "probe-b-owner"
SEAT_DEVICE = "probe-seat-device"       # /seat 探针用这台“设备”，与 OG1 的 claim 对齐
DEVICES = {"OG1": SEAT_DEVICE, "LOB1": JUDGE_DEVICE, "CO2": "probe-b-owner-2"}

# 与 judge-debate/src/data/mockData.ts 的 scoringRubric 一一对应（顺序也一致）
RUBRIC_NAMES = [
    "Key Definitions", "Problem Identification", "Burden Statement", "Claim Clarity",
    "Reasoning Coherence", "Impact Articulation", "Evidence Quantity", "Evidence Quality",
    "Evidence Integration", "Introduction", "Signposting", "Numbering", "Conclusion",
    "CREI Compliance", "Role Fulfilment", "Time Compliance",
]

PLAN = [
    ("OG1", "gov", "立论"),
    ("LOB1", "opp", "反驳"),      # 非标准席位：验证 B 单席图不依赖标准 OG/OO
    ("CO2", "gov", "总结"),       # 任意座位名都应能渲染；四象限本轮不做
]
STALE_SEAT = "LOB1"               # 转写在分析后又改过 → analysis_stale=true
STALE_OLD_TEXT = "旧版本：平台推荐会放大成瘾，但这一段后来被改了。"

TEXTS = {
    "OG1": "第一，平台按停留时长优化，会放大未成年人的成瘾风险。",
    "LOB1": "对方忽略了家长端的时长管理工具，覆盖率并没有那么低。",
    "CO2": "综上，短视频推荐对未成年人的睡眠影响是结构性的。",
}


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


# ---------------------------------------------------------------- 夹具

def _structure(seat: str, idx: int) -> dict:
    """B render 能吃的最小结构：position ← claim ← mechanism ← impact。"""
    return {
        "roles": {
            "position": {"id": 1},
            "claims": [{"id": 2, "claim_line": "C1", "stakeholder": "未成年人", "gap_note": ""}],
            "mechanisms": [{"id": 3, "claim_line": "C1"}],
            "impacts": [{"id": 4, "claim_line": "C1", "stakeholder": "家庭"}],
            "chains": [{"claim_line": "C1", "path": [2, 3, 4], "complete": True}],
            "gaps": [],
        },
        "step1_argumentative_components": [
            {"id": 1, "role": "position", "text": f"{seat} 的总论点"},
            {"id": 2, "role": "claim", "text": "平台优化目标与未成年人利益冲突"},
            {"id": 3, "role": "mechanism", "text": "推荐算法持续推送更刺激的内容"},
            {"id": 4, "role": "impact", "text": "未成年人睡眠时间下降"},
        ],
        "step2_merge_components": [],
        "step8_implicit_premises": [{"id": 5, "text": "睡眠不足会影响学习", "explicit": False}],
        "step10_argumentative_graph": {
            "nodes": [
                {"id": 1, "text": f"{seat} 认为应限制短视频推荐。", "type": "conclusion", "explicit": True},
                {"id": 2, "text": "平台按停留时长优化会放大成瘾。", "type": "claim", "explicit": True},
                {"id": 3, "text": "算法不断推送更刺激的内容。", "type": "mechanism", "explicit": True},
                {"id": 4, "text": "未成年人睡眠时间下降。", "type": "impact", "explicit": True},
            ],
            "edges": [
                {"from": 2, "to": 1, "relation": "support"},
                {"from": 3, "to": 2, "relation": "support"},
                {"from": 4, "to": 3, "relation": "support"},
            ],
        },
    }


def seed() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from server import rooms

    rooms.close_room()
    plan = [{"seat": s, "side": side, "speech_type": st, "duration_sec": 240}
            for s, side, st in PLAN]
    room = rooms.open_room(MOTION, plan)

    # start_turn 要求席位已进入：先用真实 claim 占位，再走 start/stop 让 phase=completed，
    # 不直接改 started_at，也不绕过 rooms 的约束。
    for seat, _, _ in PLAN:
        name = JUDGE_NAME if seat == STALE_SEAT else f"{seat} 测试同学"
        rooms.claim_role(seat, name, DEVICES[seat], takeover=True)
    for turn_id in [t.id for t in room.plan]:
        rooms.start_turn(turn_id)
        rooms.stop_turn(turn_id)

    room = rooms.current()
    for i, turn in enumerate(room.plan):
        turn.transcript = TEXTS.get(turn.seat, "")
        analyzed = STALE_OLD_TEXT if turn.seat == STALE_SEAT else turn.transcript
        rooms.set_analysis(
            turn.id, _structure(turn.seat, i), [],
            {"degraded": False, "llm_calls": 0, "elapsed_sec": 1.2,
             "steps_ok": [], "steps_failed": [], "errors": {},
             "raw_text_sha256": hashlib.sha256(
                 analyzed.strip().encode("utf-8")).hexdigest()[:12]},
        )
    room.save()
    print(
        f"seeded room={room.motion!r} plan={len(room.plan)} structure="
        f"{len([t for t in room.plan if t.structure])} seats={[t.seat for t in room.plan]} "
        f"phase={room.phase} entered={sorted(room.occupants)}",
        flush=True,
    )


# ---------------------------------------------------------------- HTTP

def call(method: str, path: str, body: dict | None = None,
         expect: int = 200) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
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


def fetch(path: str) -> tuple[int, bytes, str]:
    try:
        with urllib.request.urlopen(BASE + path, timeout=20) as res:
            return res.status, res.read(), res.headers.get("content-type", "")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers.get("content-type", "")


def no_overflow(page) -> tuple[bool, str]:
    m = page.evaluate(
        "() => ({sw: document.documentElement.scrollWidth,"
        " cw: document.documentElement.clientWidth})"
    )
    return m["sw"] <= m["cw"], f"scrollWidth={m['sw']} clientWidth={m['cw']}"


# ---------------------------------------------------------------- 主流程

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18023")
    parser.add_argument("--seed-only", action="store_true")
    args = parser.parse_args()

    if args.seed_only:
        seed()
        return

    global BASE
    BASE = args.base.rstrip("/")
    SHOTS.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    # ---------------------------------------------------------- 接口
    code, html, ctype = fetch("/b")
    raw = html.decode("utf-8", "replace")
    check("/b 200", code == 200, str(code))
    check("/b 是 HTML", "text/html" in ctype, ctype)
    check("/b 注入工具条", 'id="b-nav"' in raw and 'id="b-save"' in raw)
    check("/b 有评委入口", 'href="/judge"' in raw)
    check("/b 标题用辩题", MOTION in raw)
    check("/b 单文件含多份数据",
          raw.count('"speech_type": "') == 3, str(raw.count('"speech_type": "')))
    check("/b 源文件不含 rubric / 分数键",
          "Key Definitions" not in raw and '"scores"' not in raw and "rubric" not in raw.lower())
    check("/b 非标准席位也能出图",
          all(f'"speaker": "{seat}"' in raw for seat, _, _ in PLAN))
    check("/b 标出过期席位",
          f"{STALE_SEAT} 该席转写已变，B 结果可能过期" in raw)

    _, host = call("GET", "/api/current?view=host")
    stale_map = {t["seat"]: t.get("analysis_stale") for t in host["room"]["plan"]}
    check("host 视图 analysis_stale 正确",
          stale_map == {"OG1": False, "LOB1": True, "CO2": False}, str(stale_map))

    _, status = call("GET", "/api/b/status")
    check("/api/b/status ready + 3 席",
          status.get("ready") is True and status.get("speakers") == ["OG1", "LOB1", "CO2"],
          json.dumps(status, ensure_ascii=False))
    check("/api/b/status phase=completed", status.get("phase") == "completed", str(status.get("phase")))

    audit_code, audit, _ = fetch("/api/current?view=audience")
    audit_text = audit.decode("utf-8", "replace")
    check("audience 视图没有 structure / 分数",
          audit_code == 200 and "structure" not in audit_text and "scores" not in audit_text)

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, headless=True,
                                    args=["--no-sandbox"])
        errors: list[str] = []
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))
        # /seat 探针要和 OG1 的 claim 用同一台“设备”，否则会看到“席位已被占用”
        page.add_init_script(f"localStorage.setItem('debateDeviceId', '{SEAT_DEVICE}')")
        page.goto(BASE + "/b", wait_until="domcontentloaded")

        page.wait_for_function("() => document.querySelectorAll('#tabs .tab').length === 3",
                               timeout=15000)
        tabs = page.locator("#tabs .tab").all_inner_texts()
        check("/b 3 个席位 tab", len(tabs) == 3, str(tabs))
        check("/b tab 只有席位 + 类型",
              all(t.strip() in (f"{s} · {st}" for s, _, st in PLAN) for t in tabs), str(tabs))
        check("/b 显示图例", page.locator("#legend .legend").count() > 0,
              str(page.locator("#legend .legend").count()))
        check("/b 图上有节点", page.locator("#svg g g").count() > 0,
              str(page.locator("#svg g g").count()))

        body_text = page.inner_text("body")
        check("/b 没有姓名", JUDGE_NAME not in body_text)
        check("/b 没有评分维度", "Key Definitions" not in body_text
              and "Problem Identification" not in body_text)
        stale_texts = page.locator(".b-stale").all_inner_texts()
        check("/b 过期提示在页面上可见",
              len(stale_texts) == 1 and STALE_SEAT in stale_texts[0], str(stale_texts))
        check("/b 有下载按钮", page.locator("#b-save").count() == 1)
        check("/b 有评委打分链接", page.locator('#b-nav a[href="/judge"]').count() == 1)
        check("/b 有观众页链接", page.locator('#b-nav a[href="/watch"]').count() == 1)

        page.click("#tabs .tab >> nth=1")
        page.wait_for_timeout(200)
        check("/b 切 tab 后仍有节点", page.locator("#svg g g").count() > 0,
              str(page.locator("#svg g g").count()))
        page.click("#tabs .tab >> nth=0")

        page.screenshot(path=str(SHOTS / "2026-11-18-b.png"), full_page=True)

        # 下载按钮 → POST /api/results/save → zip
        page.click("#b-save")
        page.wait_for_selector("#b-save-out a", timeout=20000)
        href = page.get_attribute("#b-save-out a", "href")
        check("下载按钮给出 zip 链接", bool(re.match(r"^/api/results/[^/]+/download$", href or "")),
              str(href))
        zcode, zbytes, _ = fetch(href)
        check("zip 可下载", zcode == 200 and zbytes[:2] == b"PK",
              f"{zcode} {zbytes[:2]!r} {len(zbytes)}B")
        check("保存提示带 B 快照状态", "B 快照" in page.inner_text("#b-save-out"),
              page.inner_text("#b-save-out"))

        # 390px 无横向溢出
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(400)
        ok, detail = no_overflow(page)
        check("/b 390px 无横向溢出", ok, detail)
        check("/b 390px 工具条仍可见", page.locator("#b-save").is_visible())
        check("/b 390px 图默认框进一屏", bool(page.get_attribute("#svg", "viewBox")),
              str(page.get_attribute("#svg", "viewBox")))
        page.screenshot(path=str(SHOTS / "2026-11-18-b-390.png"), full_page=True)
        check("/b 无 JS 错误", not errors, "; ".join(errors[:3]))

        # ------------------------------------------------------ 观众 / 辩手入口
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(BASE + "/watch", wait_until="domcontentloaded")
        page.wait_for_selector("#bLink", state="visible", timeout=15000)
        check("/watch 出现 B 入口", page.get_attribute("#bLink", "href") == "/b")
        check("/watch 入口文字", "B 分析" in page.inner_text("#bLink"),
              page.inner_text("#bLink"))
        ok, detail = no_overflow(page)
        check("/watch 390px 仍无横向溢出", ok, detail)

        page.goto(BASE + "/seat?seat=OG1", wait_until="domcontentloaded")
        page.wait_for_selector("#bLinkWrap", state="visible", timeout=20000)
        check("/seat 出现 B 入口", page.get_attribute("#bLinkWrap a", "href") == "/b")
        check("/seat 没有“席位已被占用”提示", page.locator("#blocked").is_hidden())

        # ------------------------------------------------------ 评委页
        _, judge_state = call("GET", "/api/judge")
        rubric = judge_state.get("rubric") or {}
        names = [c.get("name") for c in rubric.get("criteria") or []]
        check("/api/judge 16 个维度", len(names) == 16, str(len(names)))
        check("rubric 维度与 reference 一致", names == RUBRIC_NAMES, str(names))
        check("rubric 分档来自 reference",
              all(c["levels"][0]["score"] == c["max_score"] for c in rubric["criteria"])
              and rubric["criteria"][13]["levels"][0]["score"] == 12)
        check("/api/judge 席位来自轮次表", judge_state.get("seats") == ["OG1", "LOB1", "CO2"],
              str(judge_state.get("seats")))
        check("/api/judge 不返回总分/胜负",
              not any(k in judge_state for k in ("total", "winner", "rank", "ranking")),
              str(sorted(judge_state)))
        check("/api/judge 初始没有评分", judge_state.get("entries") == {},
              str(judge_state.get("entries")))

        _, rub2 = call("GET", "/api/judge/rubric")
        check("/api/judge/rubric 独立可用", len(rub2.get("criteria") or []) == 16)

        page.set_viewport_size({"width": 1280, "height": 900})
        page.goto(BASE + "/judge", wait_until="domcontentloaded")
        page.wait_for_selector(".jcard", timeout=15000)
        check("/judge 列出 16 个维度卡", page.locator(".jcard").count() == 16,
              str(page.locator(".jcard").count()))
        check("/judge 列出全部席位", page.locator(".jseat").count() == 3,
              str(page.locator(".jseat").count()))

        page.click('.jlvl[data-criterion="Key Definitions"][data-score="6"]')
        page.click('.jlvl[data-criterion="Problem Identification"][data-score="6"]')
        page.fill("#jReason", JUDGE_REASON)
        check("/judge 已打分计数", "已打分 2 / 16" in page.inner_text("#jCount"),
              page.inner_text("#jCount"))
        page.click("#jSave")
        page.wait_for_function(
            "() => document.getElementById('jStatus').textContent.includes('已保存')",
            timeout=10000,
        )
        check("/judge 保存成功提示", "已保存" in page.inner_text("#jStatus"))
        check("/judge 保存后标记已保存", "已保存" in page.inner_text("#jSaved"),
              page.inner_text("#jSaved"))

        _, after = call("GET", "/api/judge")
        entry = (after.get("entries") or {}).get("OG1") or {}
        check("GET /api/judge 回读分数",
              entry.get("scores") == {"Key Definitions": 6, "Problem Identification": 6},
              json.dumps(entry, ensure_ascii=False))
        check("GET /api/judge 回读理由", entry.get("reason") == JUDGE_REASON,
              str(entry.get("reason")))
        check("回读仍无总分/胜负",
              not any(k in entry for k in ("total", "winner", "rank")), str(sorted(entry)))

        judge_file = os.environ.get("JUDGE_FILE", "")
        if judge_file:
            disk = json.loads(Path(judge_file).read_text(encoding="utf-8"))
            check("评分文件落盘", disk.get("entries", {}).get("OG1", {}).get("scores")
                  == {"Key Definitions": 6, "Problem Identification": 6}, judge_file)
            check("评分文件无 winner/total",
                  "winner" not in json.dumps(disk) and '"total"' not in json.dumps(disk))

        # 刷新后草稿仍在
        page.goto(BASE + "/judge", wait_until="domcontentloaded")
        page.wait_for_selector(".jcard", timeout=15000)
        check("/judge 刷新后选中 2 项",
              page.evaluate("() => document.querySelectorAll('.jlvl.sel').length") == 2)
        check("/judge 刷新后理由还在", page.input_value("#jReason") == JUDGE_REASON)
        check("/judge 不显示胜负", "winner" not in page.inner_text("body").lower()
              and "获胜" not in page.inner_text("body"))

        page.screenshot(path=str(SHOTS / "2026-11-18-judge.png"), full_page=False)

        page.set_viewport_size({"width": 390, "height": 900})
        page.wait_for_timeout(400)
        ok, detail = no_overflow(page)
        check("/judge 390px 无横向溢出", ok, detail)
        check("/judge 390px 单列维度卡",
              page.evaluate(
                  "() => {const g=document.getElementById('jGrid');"
                  "return getComputedStyle(g).gridTemplateColumns.split(' ').length === 1;}"
              ))
        page.screenshot(path=str(SHOTS / "2026-11-18-judge-390.png"), full_page=False)
        check("/judge 无 JS 错误", not errors, "; ".join(errors[:3]))

        # ---------------------------------------------------------- 评分不进 /b
        _, html2, _ = fetch("/b")
        raw2 = html2.decode("utf-8", "replace")
        check("/b 保存评分后仍无分数",
              "Key Definitions" not in raw2 and '"scores"' not in raw2
              and JUDGE_REASON not in raw2 and JUDGE_NAME not in raw2)

        # ---------------------------------------------------------- 评分接口校验（同一场）
        call("POST", "/api/judge/OG1",
             {"scores": {"Key Definitions": 5}, "reason": "x"}, expect=400)
        call("POST", "/api/judge/ZZ9",
             {"scores": {"Key Definitions": 6}, "reason": "x"}, expect=404)
        call("POST", "/api/judge/OG1", {"scores": {"No Such Criterion": 1}}, expect=400)

        # LOB1（非标准席位）也能单独保存（换席不串分）
        call("POST", "/api/judge/LOB1", {"scores": {"Conclusion": 3}, "reason": "结论缺行动号召"})
        _, two = call("GET", "/api/judge")
        check("两席评分互不覆盖",
              (two["entries"]["OG1"]["scores"].get("Key Definitions") == 6
               and two["entries"]["LOB1"]["scores"] == {"Conclusion": 3}),
              json.dumps(two["entries"], ensure_ascii=False))

        # ---------------------------------------------------------- 空房间：不 500 + 等待席位进入
        call("DELETE", "/api/current")
        call("POST", "/api/rooms", {
            "motion": "This House would make voting compulsory.",
            "plan": [
                {"seat": "OG1", "side": "gov", "speech_type": "立论", "duration_sec": 240},
                {"seat": "LOB1", "side": "opp", "speech_type": "反驳", "duration_sec": 240},
            ],
        })
        _, empty_status = call("GET", "/api/b/status")
        check("/api/b/status 无 structure 时 ready=false",
              empty_status.get("ready") is False and empty_status.get("speakers") == [],
              json.dumps(empty_status, ensure_ascii=False))
        code0, html0, _ = fetch("/b")
        empty_text = html0.decode("utf-8", "replace")
        check("/b 无 structure 仍 200", code0 == 200, str(code0))
        check("/b 空状态可读", "还没有 B 结果" in empty_text)
        check("/b 空状态也带评委入口", 'href="/judge"' in empty_text)

        _, mixed = call("GET", "/api/judge")
        check("换辩题后不串上一场评分",
              mixed.get("entries") == {} and mixed.get("motion_mismatch") is True,
              json.dumps({"entries": mixed.get("entries"),
                          "mismatch": mixed.get("motion_mismatch")}, ensure_ascii=False))

        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(BASE + "/watch", wait_until="domcontentloaded")
        page.wait_for_function(
            "() => document.getElementById('clockSub').textContent.includes('等待 OG1 进入')",
            timeout=15000,
        )
        check("/watch 下一段席位未进入时提示等待进入",
              "等待 OG1 进入" in page.inner_text("#clockSub"),
              page.inner_text("#clockSub"))

        browser.close()

    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}", flush=True)
        raise SystemExit(1)
    print("\nB / JUDGE PROBE ALL CHECKS PASSED", flush=True)


if __name__ == "__main__":
    main()

"""A1 + A2 真实 HTTP 探针（需要先启动服务；两个阶段之间由外部重启进程）。

    python server/http_probe_a12.py --base http://127.0.0.1:8019 --phase 1
    # 外部 kill + 重启服务
    python server/http_probe_a12.py --base http://127.0.0.1:8019 --phase 2

phase 1：开房 → 改第 3 行 360→120 → 未进入席位也直接开始（容错）→ 比赛中重设时长
        → 手动结束 → 开始第 1 段（2 秒）→ 等到点自动结束 → 开始第 2 段（留 recording 给重启用）
phase 2：重启后读回辩题/轮次表 → 第 2 段应为 interrupted
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request

FAILS: list[str] = []
BASE = ""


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
        with urllib.request.urlopen(req, timeout=15) as res:
            raw, code = res.read(), res.status
    except urllib.error.HTTPError as exc:
        raw, code = exc.read(), exc.code
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"detail": raw.decode("utf-8", "replace")}
    if code != expect:
        check(f"{method} {path} → {expect}", False, f"got {code}: {parsed}")
    return code, parsed


def current() -> dict:
    _, body = call("GET", "/api/current")
    return body.get("room") or {}


PLAN = [
    {"seat": "OG1", "side": "gov", "speech_type": "Prime Minister", "duration_sec": 2},
    {"seat": "OO1", "side": "opp", "speech_type": "Leader of Opposition", "duration_sec": 420},
    {"seat": "CG1", "side": "gov", "speech_type": "Member of Government", "duration_sec": 360},
    {"seat": "CO1", "side": "opp", "speech_type": "Member of Opposition", "duration_sec": 420},
]


def phase1() -> None:
    print("\n== phase 1：开房 / 编辑 / 计时 / 到点自动结束 ==")
    _, room = call("POST", "/api/rooms", {"motion": "Should we privatize prisons?", "plan": PLAN})
    check("开房返回 4 行", len(room.get("plan", [])) == 4, f"rows={len(room.get('plan', []))}")
    check("phase=ready", room.get("phase") == "ready", str(room.get("phase")))

    room = current()
    check("GET /api/current 看到辩题", room.get("motion") == "Should we privatize prisons?")

    _, t3 = call("PATCH", "/api/turns/3", {"duration_sec": 120})
    check("第 3 行时长改为 120", t3.get("duration_sec") == 120, str(t3.get("duration_sec")))

    # 席位进入只作展示提示，不再门禁：点错手滑也能直接开始。
    _, room = call("POST", "/api/turns/3/start", expect=200)
    check("未进入席位也能开始（容错）", True)
    t3 = next(t for t in room["plan"] if t["id"] == 3)
    check("开始第 3 段：remaining=120（显示 2:00）", t3["remaining_sec"] == 120.0,
          str(t3["remaining_sec"]))
    check("开始第 3 段：status=recording", t3["status"] == "recording")
    check("开始第 3 段：phase=running", room["phase"] == "running", room["phase"])

    # 管理员可以回设置页重设时间：已开始的段仍可改时长，剩余按新时长现算。
    _, t3 = call("PATCH", "/api/turns/3", {"duration_sec": 160}, expect=200)
    check("已开始的轮次仍能改时长（重设）", t3.get("duration_sec") == 160,
          str(t3.get("duration_sec")))
    check("重设后 remaining 按新时长现算", 158 <= (t3.get("remaining_sec") or 0) <= 160,
          str(t3.get("remaining_sec")))
    _, t3 = call("PATCH", "/api/turns/3", {"duration_sec": 120}, expect=200)
    check("重设回 120 秒", t3.get("duration_sec") == 120)
    code, _ = call("PATCH", "/api/turns/3", {"seat": "OG1"}, expect=409)
    check("已开始的轮次改席位仍被拒（409）", code == 409)
    code, _ = call("PUT", "/api/plan", {"plan": PLAN}, expect=409)
    check("已开始后整表替换被拒（409）", code == 409)

    time.sleep(2.2)
    room = current()
    t3 = next(t for t in room["plan"] if t["id"] == 3)
    check("2.2 秒后 remaining≈118", 117.0 <= (t3["remaining_sec"] or 0) <= 118.2,
          str(t3["remaining_sec"]))

    _, room = call("POST", "/api/turns/3/stop")
    t3 = next(t for t in room["plan"] if t["id"] == 3)
    check("手动结束 → uploading", t3["status"] == "uploading", t3["status"])

    call("POST", "/api/turns/1/start")
    print("  第 1 段时长 2 秒，等待服务端到点自动结束 …", flush=True)
    time.sleep(3.2)
    room = current()
    t1 = next(t for t in room["plan"] if t["id"] == 1)
    check("到点后自动结束：第 1 段 = uploading", t1["status"] == "uploading", t1["status"])
    check("到点后自动前进：next_turn_id = 2", room.get("next_turn_id") == 2,
          str(room.get("next_turn_id")))
    check("到点后没有仍在计时的轮次", room.get("active_turn_id") is None,
          str(room.get("active_turn_id")))

    call("POST", "/api/turns/2/start")
    room = current()
    check("重启前：第 2 段 recording", room["plan"][1]["status"] == "recording",
          room["plan"][1]["status"])
    print("  留下第 2 段 recording，等外部重启服务 …", flush=True)


def phase2() -> None:
    print("\n== phase 2：重启恢复 ==")
    room = current()
    check("重启后：辩题还在", room.get("motion") == "Should we privatize prisons?",
          str(room.get("motion")))
    check("重启后：轮次表 4 行还在", len(room.get("plan", [])) == 4,
          f"rows={len(room.get('plan', []))}")
    check("重启后：第 3 行仍是 120 秒",
          next((t["duration_sec"] for t in room["plan"] if t["id"] == 3), None) == 120)
    check("重启后：recording → interrupted", room["plan"][1]["status"] == "interrupted",
          room["plan"][1]["status"])
    check("重启后：phase=ready（还有未开始的行）", room.get("phase") == "ready",
          str(room.get("phase")))
    check("重启后：next_turn_id=4", room.get("next_turn_id") == 4,
          str(room.get("next_turn_id")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8019")
    parser.add_argument("--phase", type=int, choices=(1, 2), required=True)
    args = parser.parse_args()
    BASE = args.base.rstrip("/")
    (phase1 if args.phase == 1 else phase2)()
    if FAILS:
        print(f"\nFAILED {len(FAILS)}: {FAILS}")
        raise SystemExit(1)
    print(f"\nphase {args.phase} ALL CHECKS PASSED")

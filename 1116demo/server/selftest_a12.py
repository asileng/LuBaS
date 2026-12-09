"""A1 + A2 离线自测：轮次模型、落盘恢复、计时、编辑锁。

运行：
    .venv/bin/python 1116demo/server/selftest_a12.py

不启动 HTTP 服务；用假时钟推进时间，不 sleep。
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

TMPDIR = Path(tempfile.mkdtemp(prefix="a12-selftest-"))
os.environ["ROOM_STATE_FILE"] = str(TMPDIR / "current.json")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import rooms  # noqa: E402


class Clock:
    def __init__(self) -> None:
        self.t = 1_700_000_000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, sec: float) -> None:
        self.t += sec


clock = Clock()
rooms._now = clock
FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def snap() -> dict:
    return rooms.snapshot()


def reload_module() -> None:
    global rooms
    importlib.reload(rooms)
    rooms._now = clock


def plan(*specs: tuple[str, str, str, int]) -> list[dict]:
    return [
        {"seat": s, "side": side, "speech_type": st, "duration_sec": dur}
        for s, side, st, dur in specs
    ]


def err_code(fn, *args, **kwargs) -> int:
    try:
        fn(*args, **kwargs)
        return 0
    except rooms.RoomError as exc:
        return exc.status_code


# ---------------------------------------------------------------- 1. 轮次表
src = plan(*[(t["seat"], t["side"], t["speech_type"], t["duration_sec"])
             for t in rooms.SEAT_TEMPLATE])
room = rooms.open_room("Should we privatize prisons?", src)
for t in rooms.current().plan:
    rooms.claim_role(t.seat, "test", f"dev-{t.seat}")
state = snap()
check("开房：8 行原样保存", len(state["plan"]) == 8, f"rows={len(state['plan'])}")
check("开房：id 连续 1..8", [t["id"] for t in state["plan"]] == list(range(1, 9)))
check("开房：phase=ready", state["phase"] == "ready", state["phase"])
check("开房：next=1，无 active", state["next_turn_id"] == 1 and state["active_turn_id"] is None)
check("开房：side 显式保存", [t["side"] for t in state["plan"][:2]] == ["gov", "opp"])
check("开房：未开始的行 remaining=None", all(t["remaining_sec"] is None for t in state["plan"]))

# 编辑未开始的行：360 → 120（验收单里的第 3 行）
rooms.update_turn(3, {"duration_sec": 120})
check("改第 3 行时长 360→120", snap()["plan"][2]["duration_sec"] == 120)
check("无开始轮次时 phase 仍 ready", snap()["phase"] == "ready")
check("非法 side 被拒", err_code(rooms.update_turn, 3, {"side": "OG"}) == 400)
check("未知字段被拒", err_code(rooms.update_turn, 3, {"transcript": "x"}) == 400)

# ---------------------------------------------------------------- 2. 计时
rooms.start_turn(3)
clock.advance(0.0)
state = snap()
t3 = state["plan"][2]
check("开始第 3 段：remaining=120", t3["remaining_sec"] == 120.0, f"remaining={t3['remaining_sec']}")
check("开始第 3 段：status=recording", t3["status"] == "recording")
check("开始第 3 段：phase=running", state["phase"] == "running", state["phase"])
check("同时只能一段在录：开始第 1 段被拒", err_code(rooms.start_turn, 1) == 409)
check("已开始后不可整表替换", err_code(rooms.update_plan, src) == 409)
check("已开始的段不能改席位", err_code(rooms.update_turn, 3, {"seat": "XX1"}) == 409)
check("已开始的段不能改 kind", err_code(rooms.update_turn, 3, {"kind": "crossfire"}) == 409)

clock.advance(30)
check("30 秒后 remaining=90", snap()["plan"][2]["remaining_sec"] == 90.0,
      f"remaining={snap()['plan'][2]['remaining_sec']}")
# 比赛进行中回设置页重设时长：按已过时间现算剩余，不改 started_at / 状态。
rooms.update_turn(3, {"duration_sec": 150})
check("比赛中改时长：remaining 按新时长现算 120",
      snap()["plan"][2]["remaining_sec"] == 120.0,
      f"remaining={snap()['plan'][2]['remaining_sec']}")
check("比赛中改时长：状态仍是 recording", snap()["plan"][2]["status"] == "recording")
rooms.update_turn(3, {"duration_sec": 120})   # 改回去，后面继续按 120 秒验证
rooms.pause_turn(3)
check("暂停后 phase=paused", snap()["phase"] == "paused")
clock.advance(500)
check("暂停期间 remaining 不变（=90）", snap()["plan"][2]["remaining_sec"] == 90.0,
      f"remaining={snap()['plan'][2]['remaining_sec']}")
rooms.resume_turn(3)
clock.advance(10)
check("继续后 10 秒 remaining=80", snap()["plan"][2]["remaining_sec"] == 80.0,
      f"remaining={snap()['plan'][2]['remaining_sec']}")
rooms.stop_turn(3)
state = snap()
check("手动结束后 status=uploading", state["plan"][2]["status"] == "uploading")
check("手动结束后 phase=ready（还有未开始的行）", state["phase"] == "ready", state["phase"])
check("结束后 next 回到第 1 行", state["next_turn_id"] == 1, str(state["next_turn_id"]))

# ---------------------------------------------------------------- 3. 到点自动结束
rooms.close_room()
rooms.open_room("timeout test", plan(("OG1", "gov", "PM", 2), ("OO1", "opp", "LO", 5)))
for t in rooms.current().plan:
    rooms.claim_role(t.seat, "test", f"dev-{t.seat}")
rooms.start_turn(1)
clock.advance(1)
check("到点前 1 秒仍在计时", snap()["plan"][0]["status"] == "recording")
clock.advance(1.5)
stopped = rooms.tick()
state = snap()
check("到点：tick 返回被停的轮次", stopped == [1], str(stopped))
check("到点：status=uploading（未上传）", state["plan"][0]["status"] == "uploading")
check("到点：自动前进到 next=2", state["next_turn_id"] == 2, str(state["next_turn_id"]))
check("到点：没有 still-recording", state["active_turn_id"] is None)

# ---------------------------------------------------------------- 4. 重启恢复
rooms.close_room()
rooms.open_room("restart test", plan(("OG1", "gov", "PM", 420), ("OO1", "opp", "LO", 360)))
for t in rooms.current().plan:
    rooms.claim_role(t.seat, "test", f"dev-{t.seat}")
rooms.start_turn(2)
before = snap()
clock.advance(17)
reload_module()          # 模拟进程重启
after = snap()
check("重启：辩题还在", after["motion"] == "restart test", after["motion"])
check("重启：轮次表还在（席位/时长一致）",
      [(t["seat"], t["duration_sec"]) for t in after["plan"]]
      == [(t["seat"], t["duration_sec"]) for t in before["plan"]])
check("重启：recording → interrupted", after["plan"][1]["status"] == "interrupted",
      after["plan"][1]["status"])
check("重启：phase 回到 ready", after["phase"] == "ready", after["phase"])
check("重启：中断的轮次不能直接重新开始", err_code(rooms.start_turn, 2) == 409)
check("重启：未开始的第 1 段仍可开始", err_code(rooms.start_turn, 1) == 0)

# 文件层面：原子替换 + 没有残留 .tmp
raw = json.loads(rooms.ROOM_FILE.read_text(encoding="utf-8"))
check("落盘：文件是合法 JSON 且含 motion/plan", raw["motion"] == "restart test" and len(raw["plan"]) == 2)
check("落盘：无 .tmp 残留", not list(TMPDIR.glob("*.tmp")))
check("落盘：不写派生倒计时（remaining_sec/elapsed_sec）",
      "remaining_sec" not in raw["plan"][0] and "elapsed_sec" not in raw["plan"][0])

# ---------------------------------------------------------------- 5. 覆盖保护
check("已有轮次开始时，重复开房被拒", err_code(rooms.open_room, "another motion") == 409)
rooms.close_room()
check("删除后 GET 视为没有房间", rooms.snapshot() is None)

# 席位进入只提示、不门禁：主持人手滑点错也要能继续（容错）。
rooms.open_room("gate test", plan(("OG1", "gov", "PM", 30), ("OO1", "opp", "LO", 30)))
check("未进入的席位也能开始（容错）", err_code(rooms.start_turn, 1) == 0)
rooms.stop_turn(1)
rooms.claim_role("OG1", "gate", "dev-gate")
check("席位进入后下一段照样能开始", err_code(rooms.start_turn, 2) == 0)
rooms.stop_turn(2)
rooms.close_room()

# ---------------------------------------------------------------- 6. PF：同席位多段 + crossfire
pf_plan = plan(
    ("PRO1", "gov", "立论", 240),
    ("CON1", "opp", "立论", 240),
)
pf_plan.append({"seat": "PRO1 × CON1", "side": "gov",
                "speech_type": "crossfire", "duration_sec": 180, "kind": "crossfire"})
pf_plan.append({"seat": "PRO1", "side": "gov", "speech_type": "总结", "duration_sec": 120})
rooms.open_room("PF test", pf_plan)
state = snap()
check("PF：同一席位可以出现多次",
      [t["seat"] for t in state["plan"]].count("PRO1") == 2,
      str([t["seat"] for t in state["plan"]]))
check("PF：crossfire 行 kind=crossfire", state["plan"][2]["kind"] == "crossfire")
check("PF：crossfire 段没进入席位也能开始", err_code(rooms.start_turn, 3) == 0)
rooms.stop_turn(3)
check("PF：普通段没进入席位也能开始（容错）", err_code(rooms.start_turn, 1) == 0)
rooms.stop_turn(1)
rooms.claim_role("PRO1", "pf", "dev-pf")
check("PF：同一席位可以开始另一段", err_code(rooms.start_turn, 4) == 0)
rooms.stop_turn(4)
rooms.close_room()

print("-" * 56)
if FAILS:
    print(f"FAILED {len(FAILS)}: {FAILS}")
    raise SystemExit(1)
print("ALL CHECKS PASSED")

"""A6 离线自测：B 线结构入库、审阅（保留/修改/删除）、发布、seat 过滤（无 quote）。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="a6-selftest-"))
os.environ["ROOM_STATE_FILE"] = str(TMP / "current.json")
os.environ["EVENTS_FILE"] = str(TMP / "events.jsonl")
os.environ["AUDIO_ROOT"] = str(TMP / "audio")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import app as webapp  # noqa: E402
from server import rooms  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  | {extra}" if extra else ""), flush=True)
    if not cond:
        FAILS.append(name)


def err(fn, *args, **kwargs) -> int:
    try:
        fn(*args, **kwargs)
        return 0
    except rooms.RoomError as exc:
        return exc.status_code


PLAN = [
    {"seat": "OG1", "side": "gov", "speech_type": "立论", "duration_sec": 420},
    {"seat": "OO1", "side": "opp", "speech_type": "反驳", "duration_sec": 420},
]
rooms.open_room("A6 test", PLAN)
for t in rooms.current().plan:
    rooms.claim_role(t.seat, "test", f"dev-{t.seat}")
rooms.start_turn(1)
rooms.stop_turn(1)
rooms.add_take(1, "t1", "console", str(TMP / "t.webm"), 0.0, "stored")
rooms.set_take_result(1, "t1", status="transcribed",
                      transcript=("This is a test speech about prisons, justice, and rehabilitation. "
                      "We should consider the impact on prisoners and the cost to the public."), duration_sec=10)
rooms.start_analysis(1)
rooms.set_analysis(1, {"step1_argumentative_components": [{"id": 1, "text": "x"}],
                       "step8_implicit_premises": [], "roles": {"gaps": []}},
                   [
                       {"id": "g1", "kind": "gap", "quote": "about prisons",
                        "issue": "缺 impact", "fix": "补一句影响"},
                       {"id": "g2", "kind": "strength", "quote": "test speech",
                        "issue": "结构清楚", "fix": "保留"},
                       {"id": "g3", "kind": "gap", "quote": "prisons",
                        "issue": "废话", "fix": "删掉"},
                   ],
                   {"pipeline": "am12-v1", "steps_ok": list(range(1, 13)),
                    "steps_failed": [], "elapsed_sec": 34})
check("分析完成 ready", rooms.get_turn(1).status == "ready")
check("structure 已存", bool(rooms.get_turn(1).structure))
check("analysis_meta 已存", rooms.get_turn(1).analysis_meta.get("pipeline") == "am12-v1")
check("未审阅不能发布", err(rooms.publish_turn, 1) == 409)

rooms.review_item(1, "g1", "keep")
check("保留后 reviewed", rooms.get_turn(1).status == "reviewed")
rooms.review_item(1, "g2", "edit", fix="保留并加一句对比")
check("修改 fix", any(i["id"] == "g2" and i["fix"] == "保留并加一句对比"
                      for i in rooms.get_turn(1).items))
rooms.review_item(1, "g3", "delete")
check("删除条目", all(i["id"] != "g3" for i in rooms.get_turn(1).items))
rooms.publish_turn(1)
check("发布后 published", rooms.get_turn(1).status == "published")

snap = rooms.snapshot()
seat = webapp._seat_view(snap, "OG1", "dev")
host = snap["plan"][0]
check("seat 看到已发布条目", len(seat["plan"][0]["items"]) == 2,
      str(seat["plan"][0]["items"]))
check("seat 发布后拿到 structure", bool(seat["plan"][0]["structure"]))
check("未发布轮次 structure=None", seat["plan"][1]["structure"] is None)
check("seat 条目不含 quote", all("quote" not in x for x in seat["plan"][0]["items"]))
check("host 条目保留 quote", all("quote" in x for x in host["items"]))
check("seat 视图无 transcript", all("transcript" not in x for x in seat["plan"]))
check("别的席位看不到", all(i == [] for i in [
    x["items"] for x in webapp._seat_view(snap, "OO1", "dev2")["plan"] if x["seat"] == "OG1"
]))

events = [json.loads(x)["event"] for x in Path(os.environ["EVENTS_FILE"]).read_text(encoding="utf-8").splitlines()]
for name in ("analysis_ready", "item_review", "publish"):
    check(f"events 有 {name}", name in events, str(events))

if FAILS:
    print(f"\nFAILED {len(FAILS)}: {FAILS}")
    raise SystemExit(1)
print("\nA6 SELFTEST ALL CHECKS PASSED")

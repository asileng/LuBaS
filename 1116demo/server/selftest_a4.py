"""A4 离线自测：角色列表、占用、接管、释放、事件日志。

    .venv/bin/python 1116demo/server/selftest_a4.py
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="a4-selftest-"))
os.environ["ROOM_STATE_FILE"] = str(TMP / "current.json")
os.environ["EVENTS_FILE"] = str(TMP / "events.jsonl")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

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


def states(device_id: str = "") -> list[dict]:
    room = rooms.current()
    return rooms.role_states(room, device_id)


def find(role: str, device_id: str = "") -> dict:
    return next(r for r in states(device_id) if r["role"] == role)


rooms.open_room("A4 test", [
    {"seat": "OG1", "side": "gov", "speech_type": "PM", "duration_sec": 420},
    {"seat": "OO1", "side": "opp", "speech_type": "LO", "duration_sec": 420},
    {"seat": "LOB1", "side": "opp", "speech_type": "Lobby", "duration_sec": 180},
])

all_roles = [r["role"] for r in states()]
check("角色列表含 8 个标准席位", all(s in all_roles for s in rooms.STANDARD_SEATS), str(all_roles))
check("角色列表含 judge/audience", all_roles[-2:] == ["judge", "audience"], str(all_roles[-2:]))
check("自定义席位进入列表", "LOB1" in all_roles, str(all_roles))
check("OG1 在轮次表", find("OG1")["in_plan"] is True)
check("OG2 不在轮次表", find("OG2")["in_plan"] is False)
check("judge 不算席位", find("judge")["kind"] == "judge")
check("audience kind", find("audience")["kind"] == "audience")

rooms.claim_role("OG1", "小林", "dev-A")
check("dev-A 占 OG1", find("OG1", "dev-A")["mine"] is True)
check("别人看 OG1 已占用", find("OG1", "dev-B")["occupied"] is True)
check("占用者名字可见", find("OG1", "dev-B")["by"] == "小林", find("OG1", "dev-B")["by"])
check("重复占同一席位 409", err(rooms.claim_role, "OG1", "小张", "dev-B") == 409)

rooms.claim_role("OG1", "小张", "dev-B", takeover=True)
check("接管后 dev-B 持有", find("OG1", "dev-B")["mine"] is True)
check("接管后 dev-A 不再持有", find("OG1", "dev-A")["mine"] is False)
check("接管不改席位名", find("OG1")["by"] == "小张", find("OG1")["by"])
check("非持有者释放 409", err(rooms.release_role, "OG1", "dev-A") == 409)
rooms.release_role("OG1", "dev-B")
check("释放后空", find("OG1")["occupied"] is False)

check("不在轮次表的 OG2 不能占", err(rooms.claim_role, "og2", "x", "dev-A") == 409)
rooms.claim_role("lob1", "大厅", "dev-A")
check("自定义席位大小写归一", find("LOB1", "dev-A")["mine"] is True)

check("judge 可占", err(rooms.claim_role, "裁判", "张老师", "dev-A") == 0)
check("judge 已占用", find("judge", "dev-A")["mine"] is True)
check("judge 冲突 409", err(rooms.claim_role, "judge", "李老师", "dev-B") == 409)
check("audience 不互斥", err(rooms.claim_role, "观众", "", "dev-B") == 0)

# 事件日志
events = [json.loads(line) for line in Path(os.environ["EVENTS_FILE"]).read_text(encoding="utf-8").splitlines()]
kinds = [e["event"] for e in events]
check("events 有 role_claim", "role_claim" in kinds, str(kinds))
check("events 有 role_takeover", "role_takeover" in kinds, str(kinds))
check("events 有 role_release", "role_release" in kinds, str(kinds))

# 落盘恢复
before = find("judge")
reload = importlib.reload(rooms)
after = next(r for r in rooms.role_states(rooms.current(), "dev-A") if r["role"] == "judge")
check("重启后占用还在", after["mine"] is True and after["by"] == before["by"], str(after))

if FAILS:
    print(f"\nFAILED {len(FAILS)}: {FAILS}")
    raise SystemExit(1)
print("\nA4 SELFTEST ALL CHECKS PASSED")

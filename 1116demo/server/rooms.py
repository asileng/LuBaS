"""轮次制房间状态：内存 + 单文件 JSON 落盘。

一个部署只有一个"当前房间"，没有房间码。轮次表是唯一真源：
用户填多少行就是多少行，服务端不预设席位、不预设时长。
同一个席位可以出现多段；kind=crossfire 的段只计时 + 控台录音，
不要求席位进入，也不绑定单一发言人。

时间不落盘：remaining = duration_sec - (now - started_at) - paused_total，
每次请求现算。进程重启时，仍在 recording 的轮次改为 interrupted。

落盘：server/data/rooms/current.json（可用 ROOM_STATE_FILE 覆盖，测试用）。
写入走 tmp + os.replace，原子替换。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data" / "rooms"
DATA_DIR.mkdir(parents=True, exist_ok=True)
ROOM_FILE = Path(os.environ.get("ROOM_STATE_FILE") or (DATA_DIR / "current.json"))
# 房间档案：每次保存都同步写一份，主持人离开页面 / 切换房间后仍能回看原数据。
ARCHIVE_DIR = Path(os.environ.get("ROOM_ARCHIVE_DIR") or (DATA_DIR / "archive"))
ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
ROOM_ID_RE = re.compile(r"^[0-9A-F]{6}$")

SIDES = ("gov", "opp")
STANDARD_SEATS = ["OG1", "OG2", "OO1", "OO2", "CG1", "CG2", "CO1", "CO2"]
SPECIAL_ROLES = ("judge", "audience")
EVENTS_FILE = Path(os.environ.get("EVENTS_FILE") or (DATA_DIR.parent / "events.jsonl"))

# 仅作「一键填 8 行」的模板，用户可逐格改；不是服务端预设
SEAT_TEMPLATE = [
    {"seat": "OG1", "side": "gov", "speech_type": "立论", "duration_sec": 420},
    {"seat": "OO1", "side": "opp", "speech_type": "立论", "duration_sec": 420},
    {"seat": "OG2", "side": "gov", "speech_type": "反驳", "duration_sec": 420},
    {"seat": "OO2", "side": "opp", "speech_type": "反驳", "duration_sec": 420},
    {"seat": "CG1", "side": "gov", "speech_type": "extension", "duration_sec": 240},
    {"seat": "CO1", "side": "opp", "speech_type": "extension", "duration_sec": 240},
    {"seat": "CG2", "side": "gov", "speech_type": "extension", "duration_sec": 240},
    {"seat": "CO2", "side": "opp", "speech_type": "总结", "duration_sec": 240},
]

_LOCK = threading.RLock()
_CURRENT: Room | None = None
_LOADED = False


class RoomError(Exception):
    """带 HTTP 状态码的业务错误。"""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


UPLOAD_GRACE_SEC = float(os.environ.get("UPLOAD_GRACE_SEC", "45"))

# 免学生进入/注册：打开后学生直接点 /seat?seat=XX 就能录音，不调 claim、不判断席位占用。
# 新房间默认开；AM_NO_CHECKIN=0 可恢复「入口选身份 + 席位绑定」的旧行为。
NO_CHECKIN_DEFAULT = os.environ.get("AM_NO_CHECKIN", "1") == "1"


def _now() -> float:
    return time.time()


def _new_room_id() -> str:
    """6 位十六进制房间码；不撞档案文件。"""
    while True:
        rid = secrets.token_hex(3).upper()
        if not (ARCHIVE_DIR / f"{rid}.json").exists():
            return rid


# ---------------------------------------------------------------- 模型

@dataclass
class Take:
    take_id: str
    source: str                       # console | phone
    path: str = ""
    duration_sec: float = 0.0
    status: str = "pending"           # pending | stored | transcribing | transcribed | too_short | error
    transcript: str = ""
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "take_id": self.take_id,
            "source": self.source,
            "path": self.path,
            "duration_sec": self.duration_sec,
            "status": self.status,
            "transcript": self.transcript,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Take:
        return cls(
            take_id=str(d.get("take_id", "")),
            source=d.get("source", "console"),
            path=d.get("path", ""),
            duration_sec=float(d.get("duration_sec", 0) or 0),
            status=d.get("status", "pending"),
            transcript=d.get("transcript", ""),
            error=d.get("error", ""),
        )


@dataclass
class Occupant:
    role: str
    name: str
    device_id: str
    since: float = field(default_factory=_now)
    source: str = "student"           # student | host（主持人手动设的出席）

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "name": self.name,
            "device_id": self.device_id,
            "since": self.since,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Occupant:
        return cls(
            role=str(d.get("role", "")),
            name=str(d.get("name", "")),
            device_id=str(d.get("device_id", "")),
            since=float(d.get("since", _now()) or _now()),
            source="host" if d.get("source") == "host" else "student",
        )


@dataclass
class Turn:
    id: int
    seat: str
    side: str
    speech_type: str
    kind: str = "speech"             # speech | crossfire（交叉质询）
    duration_sec: int = 0
    status: str = "idle"
    started_at: float | None = None
    ended_at: float | None = None
    paused_at: float | None = None
    paused_total: float = 0.0
    takes: list[Take] = field(default_factory=list)
    transcript: str = ""
    structure: dict | None = None
    items: list | None = None
    analysis_meta: dict | None = None
    error: str = ""
    primary_take_id: str = ""        # 主用 take；默认 phone
    primary_locked: bool = False     # 用户手动「用备份」后不再自动改
    transcript_manual: bool = False  # 手工修订过的转写：take 不再覆盖全文

    def analysis_stale(self) -> bool:
        """当前 transcript 是否已不是 B 分析时的那份。"""
        if not self.structure or not self.analysis_meta:
            return False
        expected = (self.analysis_meta or {}).get("raw_text_sha256")
        if not expected:
            return False
        current = hashlib.sha256((self.transcript or "").strip().encode("utf-8")).hexdigest()[:12]
        return current != expected

    def take(self, take_id: str) -> Take | None:
        for t in self.takes:
            if t.take_id == take_id:
                return t
        return None

    # ------------------------------------------------ 计时（现算，不存）

    def remaining(self, now: float | None = None) -> float | None:
        """recording 时返回剩余秒数；其它状态返回 None。"""
        if self.status != "recording" or self.started_at is None:
            return None
        now = _now() if now is None else now
        end_ref = self.paused_at if self.paused_at is not None else now
        left = self.duration_sec - ((end_ref - self.started_at) - self.paused_total)
        return max(0.0, left)

    def elapsed(self, now: float | None = None) -> float | None:
        if self.started_at is None:
            return None
        # 老房间没有 ended_at：结束过的段用主用音频长度当“实际时长”
        if self.status != "recording" and self.ended_at is None:
            take = self.take(self.primary_take_id) if self.primary_take_id else None
            if take is None and self.takes:
                take = self.takes[-1]
            if take is not None and take.duration_sec > 0:
                return round(take.duration_sec, 1)
            return None
        now = _now() if now is None else now
        end_ref = self.paused_at
        if end_ref is None:
            end_ref = self.ended_at if self.ended_at is not None else now
        return max(0.0, (end_ref - self.started_at) - self.paused_total)

    def to_dict(self, now: float | None = None) -> dict:
        left = self.remaining(now)
        elapsed = self.elapsed(now)
        return {
            "id": self.id,
            "seat": self.seat,
            "side": self.side,
            "speech_type": self.speech_type,
            "kind": self.kind,
            "duration_sec": self.duration_sec,
            "status": self.status,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "paused_at": self.paused_at,
            "paused_total": round(self.paused_total, 3),
            "takes": [t.to_dict() for t in self.takes],
            "transcript": self.transcript,
            "structure": self.structure,
            "items": self.items,
            "analysis_meta": self.analysis_meta,
            "analysis_stale": self.analysis_stale(),
            "error": self.error,
            "primary_take_id": self.primary_take_id,
            "primary_locked": self.primary_locked,
            "transcript_manual": self.transcript_manual,
            # 派生字段，只读，不落盘
            "remaining_sec": None if left is None else round(left, 1),
            "elapsed_sec": None if elapsed is None else round(elapsed, 1),
        }

    def to_storage(self) -> dict:
        """落盘用：只写模型字段，不写 remaining/elapsed 这类派生值。"""
        return {
            "id": self.id,
            "seat": self.seat,
            "side": self.side,
            "speech_type": self.speech_type,
            "kind": self.kind,
            "duration_sec": self.duration_sec,
            "status": self.status,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "paused_at": self.paused_at,
            "paused_total": round(self.paused_total, 3),
            "takes": [t.to_dict() for t in self.takes],
            "transcript": self.transcript,
            "structure": self.structure,
            "items": self.items,
            "analysis_meta": self.analysis_meta,
            "error": self.error,
            "primary_take_id": self.primary_take_id,
            "primary_locked": self.primary_locked,
            "transcript_manual": self.transcript_manual,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Turn:
        return cls(
            id=int(d.get("id", 0)),
            seat=str(d.get("seat", "")),
            side=d.get("side", "gov"),
            speech_type=str(d.get("speech_type", "")),
            kind=_coerce_kind(d.get("kind"), d.get("speech_type", "")),
            duration_sec=int(d.get("duration_sec", 0) or 0),
            status=d.get("status", "idle"),
            started_at=d.get("started_at"),
            ended_at=d.get("ended_at"),
            paused_at=d.get("paused_at"),
            paused_total=float(d.get("paused_total", 0) or 0),
            takes=[Take.from_dict(x) for x in (d.get("takes") or [])],
            transcript=d.get("transcript", ""),
            structure=d.get("structure"),
            items=d.get("items"),
            analysis_meta=d.get("analysis_meta"),
            error=d.get("error", ""),
            primary_take_id=d.get("primary_take_id", ""),
            primary_locked=bool(d.get("primary_locked", False)),
            transcript_manual=bool(d.get("transcript_manual", False)),
        )


@dataclass
class Room:
    motion: str
    plan: list[Turn] = field(default_factory=list)
    phase: str = "configuring"         # configuring | ready | running | paused | completed
    created_at: float = field(default_factory=_now)
    occupants: dict[str, Occupant] = field(default_factory=dict)
    no_checkin: bool = field(default_factory=lambda: NO_CHECKIN_DEFAULT)
    id: str = ""                        # 6 位十六进制房间码；档案文件名
    name: str = ""                      # 备注名（可选，默认用辩题）
    detached: list[dict] = field(default_factory=list)  # 重排时移除的段：原文与 B 结果留档，不丢

    def active(self) -> Turn | None:
        for t in self.plan:
            if t.status == "recording":
                return t
        return None

    def next_turn(self) -> Turn | None:
        for t in self.plan:
            if t.status == "idle" and t.started_at is None:
                return t
        return None

    def to_dict(self, now: float | None = None) -> dict:
        now = _now() if now is None else now
        active = self.active()
        nxt = self.next_turn()
        return {
            "id": self.id,
            "name": self.name,
            "motion": self.motion,
            "plan": [t.to_dict(now) for t in self.plan],
            "phase": self.phase,
            "created_at": self.created_at,
            "detached": self.detached,
            "occupants": {role: o.to_dict() for role, o in self.occupants.items()},
            "no_checkin": self.no_checkin,
            "seats": [t.seat for t in self.plan],
            "active_turn_id": active.id if active else None,
            "next_turn_id": nxt.id if nxt else None,
            "server_now": round(now, 3),
        }

    def to_storage(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "motion": self.motion,
            "plan": [t.to_storage() for t in self.plan],
            "phase": self.phase,
            "created_at": self.created_at,
            "detached": self.detached,
            "occupants": {role: o.to_dict() for role, o in self.occupants.items()},
            "no_checkin": self.no_checkin,
        }

    @classmethod
    def from_dict(cls, d: dict) -> Room:
        return cls(
            id=str(d.get("id", "")),
            name=str(d.get("name", "")),
            motion=str(d.get("motion", "")),
            plan=[Turn.from_dict(x) for x in (d.get("plan") or [])],
            phase=d.get("phase", "configuring"),
            created_at=float(d.get("created_at", _now()) or _now()),
            detached=[dict(x) for x in (d.get("detached") or []) if isinstance(x, dict)],
            occupants={
                role: Occupant.from_dict(o)
                for role, o in (d.get("occupants") or {}).items()
            },
            no_checkin=bool(d.get("no_checkin", NO_CHECKIN_DEFAULT)),
        )

    def save(self) -> None:
        """调用方必须持有 _LOCK。当前状态 + 房间档案各写一份。"""
        if not self.id:
            self.id = _new_room_id()
        payload = json.dumps(self.to_storage(), ensure_ascii=False, indent=2)
        ROOM_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = ROOM_FILE.with_name(ROOM_FILE.name + ".tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, ROOM_FILE)
        # 档案是只读快照的另一份落盘；写失败不影响当前房间继续用。
        try:
            ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
            apath = ARCHIVE_DIR / f"{self.id}.json"
            atmp = apath.with_name(apath.name + ".tmp")
            atmp.write_text(payload, encoding="utf-8")
            os.replace(atmp, apath)
        except OSError as exc:  # noqa: BLE001
            print(f"[rooms] 档案写入失败 {self.id}: {exc}", flush=True)


# ---------------------------------------------------------------- 校验

CROSSFIRE_TYPES = ("crossfire", "交叉质询", "cross-fire")


def _coerce_kind(raw, speech_type: str = "") -> str:
    """kind 显式给定时优先；老房间没写 kind 就从 speech_type 推断。"""
    if raw is not None and str(raw).strip():
        kind = str(raw).strip().lower()
        if kind not in ("speech", "crossfire"):
            raise RoomError("kind 只能是 speech 或 crossfire")
        return kind
    return ("crossfire" if str(speech_type).strip().lower() in CROSSFIRE_TYPES
            else "speech")


def _int(raw, name: str, minimum: int = 0) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError) as exc:
        raise RoomError(f"{name} 必须是整数") from exc
    if val < minimum:
        raise RoomError(f"{name} 不能小于 {minimum}")
    return val


def _coerce_turn(raw: dict, idx: int) -> Turn:
    row = idx + 1
    if not isinstance(raw, dict):
        raise RoomError(f"第 {row} 行格式不对")
    seat = str(raw.get("seat", "")).strip()
    if not seat:
        raise RoomError(f"第 {row} 行：席位不能为空")
    side = str(raw.get("side", "")).strip().lower()
    if side not in SIDES:
        raise RoomError(f"第 {row} 行：side 只能是 gov 或 opp")
    speech_type = str(raw.get("speech_type", "")).strip()
    if not speech_type:
        raise RoomError(f"第 {row} 行：speech_type 不能为空")
    return Turn(
        id=row,
        seat=seat,
        side=side,
        speech_type=speech_type,
        kind=_coerce_kind(raw.get("kind"), speech_type),
        duration_sec=_int(raw.get("duration_sec"), f"第 {row} 行：duration_sec", 1),
    )


def _refresh_phase(room: Room) -> None:
    active = [t for t in room.plan if t.status == "recording"]
    if active:
        room.phase = "paused" if any(t.paused_at is not None for t in active) else "running"
    elif not room.plan:
        room.phase = "configuring"
    elif all(t.started_at is not None for t in room.plan):
        room.phase = "completed"
    else:
        room.phase = "ready"


def _any_started(room: Room) -> bool:
    return any(t.started_at is not None or t.status != "idle" for t in room.plan)


def _find(room: Room, turn_id: int) -> Turn:
    for t in room.plan:
        if t.id == turn_id:
            return t
    raise RoomError(f"没有第 {turn_id} 段", 404)


# ---------------------------------------------------------------- 加载 / 操作

def _ensure_loaded() -> None:
    global _CURRENT, _LOADED
    if _LOADED:
        return
    with _LOCK:
        if _LOADED:
            return
        if not ROOM_FILE.exists():
            _LOADED = True
            return
        try:
            data = json.loads(ROOM_FILE.read_text(encoding="utf-8"))
            room = Room.from_dict(data)
        except Exception as exc:  # noqa: BLE001
            raise RoomError(f"房间文件损坏：{ROOM_FILE}：{exc}", 500) from exc
        _LOADED = True

        recovered = []
        for t in room.plan:
            if t.status == "recording":
                t.status = "interrupted"
                t.paused_at = None
                recovered.append(t.id)
        need_save = not room.id          # 老房间补房间码并归档
        if need_save:
            room.id = _new_room_id()
        _refresh_phase(room)
        _CURRENT = room
        if recovered or need_save:
            room.save()
        print(f"[rooms] 恢复 {ROOM_FILE}｜phase={room.phase}｜recording→interrupted={recovered}", flush=True)


def load() -> Room | None:
    """启动时调用；recording → interrupted。"""
    _ensure_loaded()
    with _LOCK:
        return _CURRENT


def current() -> Room | None:
    _ensure_loaded()
    with _LOCK:
        return _CURRENT


def snapshot(device_id: str = "") -> dict | None:
    _ensure_loaded()
    with _LOCK:
        if _CURRENT is None:
            return None
        data = _CURRENT.to_dict()
        data["roles"] = role_states(_CURRENT, device_id)
        return data


def open_room(motion: str, plan: list[dict] | None = None, name: str = "") -> Room:
    """开新房间。旧房间先自动归档，不因"已有轮次开始"拒绝，数据不会丢。"""
    global _CURRENT
    motion = (motion or "").strip()
    if not motion:
        raise RoomError("辩题不能为空")
    new_plan = [_coerce_turn(x, i) for i, x in enumerate(plan or [])]

    _ensure_loaded()
    with _LOCK:
        if _CURRENT is not None:
            _CURRENT.save()              # 归档当前房间再换
        room = Room(motion=motion, plan=new_plan, name=(name or "").strip()[:60])
        room.id = _new_room_id()
        _refresh_phase(room)
        _CURRENT = room
        room.save()
        return room


def update_room(motion: str | None = None, no_checkin: bool | None = None,
                name: str | None = None) -> Room:
    """改辩题 / 备注名 / 免进入开关。都不再受'已开始'门禁限制。"""
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        if motion is not None:
            motion = motion.strip()
            if not motion:
                raise RoomError("辩题不能为空")
            room.motion = motion
        if name is not None:
            room.name = (name or "").strip()[:60]
        if no_checkin is not None:
            room.no_checkin = bool(no_checkin)
        _refresh_phase(room)
        room.save()
        return room


def update_plan(plan: list[dict]) -> Room:
    """重排轮次表；任何时候都能改，且已有数据不丢。

    每行可带 id（前端从现有轮次带来）：按 id 复用原 Turn，保留 takes / 转写 /
    structure / items / 计时状态；没带 id 的按行序匹配尚未使用的原 Turn；
    多出来的行新建。被移除的 Turn 存进 room.detached（原文与 B 结果都留档）。
    """
    rows = [dict(x) for x in (plan or []) if isinstance(x, dict)]
    if len(rows) != len(plan or []):
        raise RoomError("轮次表里有格式不对的行")
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        old_by_id = {t.id: t for t in room.plan}
        used: set[int] = set()
        next_id = max(old_by_id, default=0) + 1
        new_plan: list[Turn] = []

        for idx, raw in enumerate(rows):
            norm = _coerce_turn(raw, idx)
            src_id = raw.get("id")
            try:
                src_id = int(src_id) if src_id not in (None, "", 0) else None
            except (TypeError, ValueError):
                src_id = None
            src = old_by_id.get(src_id) if src_id is not None else None
            if src is None or src.id in used:
                candidates = [t for t in room.plan if t.id not in used]
                src = candidates[idx] if idx < len(candidates) else None
            if src is not None:
                # 只改排程字段；录音 / 转写 / 分析原样保留
                src.seat = norm.seat
                src.side = norm.side
                src.speech_type = norm.speech_type
                src.kind = norm.kind
                src.duration_sec = norm.duration_sec
                new_plan.append(src)
                used.add(src.id)
            else:
                norm.id = next_id
                next_id += 1
                new_plan.append(norm)

        # 被移除的段落进档案，不丢数据
        for gone in (t for t in room.plan if t.id not in used):
            doc = gone.to_storage()
            room.detached = [x for x in room.detached if x.get("id") != doc["id"]]
            room.detached.append(doc)

        room.plan = new_plan
        _refresh_phase(room)
        room.save()
        return room


def update_turn(turn_id: int, fields: dict) -> Turn:
    """改单个轮次。管理员可回到设置页重设：时长任何时候都能改（现算剩余）；
    已开始的段只放开时长与 speech_type，席位/side/kind 会改变归属/计时语义，一律 409。
    """
    allowed = {"seat", "side", "speech_type", "kind", "duration_sec"}
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        started = turn.started_at is not None or turn.status != "idle"
        if started and not set(fields) <= {"speech_type", "duration_sec"}:
            raise RoomError(f"第 {turn_id} 段已开始，只能改 speech_type / duration_sec", 409)
        unknown = set(fields) - allowed
        if unknown:
            raise RoomError(f"不支持改这些字段：{sorted(unknown)}")
        if "seat" in fields:
            seat = str(fields["seat"]).strip()
            if not seat:
                raise RoomError("席位不能为空")
            turn.seat = seat
        if "side" in fields:
            side = str(fields["side"]).strip().lower()
            if side not in SIDES:
                raise RoomError("side 只能是 gov 或 opp")
            turn.side = side
        if "speech_type" in fields:
            st = str(fields["speech_type"]).strip()
            if not st:
                raise RoomError("speech_type 不能为空")
            turn.speech_type = st
        if "kind" in fields:
            turn.kind = _coerce_kind(fields["kind"], turn.speech_type)
        if "duration_sec" in fields:
            turn.duration_sec = _int(fields["duration_sec"], "duration_sec", 1)
        _refresh_phase(room)
        room.save()
        return turn


def start_turn(turn_id: int) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        active = room.active()
        if active is not None and active.id != turn_id:
            # 主持人可随时切到任意段：自动结束当前计时段，不强制按顺序走。
            stop_turn(active.id, reason="switch")
        turn = _find(room, turn_id)
        if turn.status != "idle" or turn.started_at is not None:
            raise RoomError(f"第 {turn_id} 段状态是 {turn.status}，不能开始", 409)
        # 席位进入只作展示提示，不作硬门禁：主持人可能点错手滑，允许直接开始。
        # （交叉质询本来就不绑定单一发言人。）
        turn.started_at = _now()
        turn.paused_at = None
        turn.paused_total = 0.0
        turn.status = "recording"
        _refresh_phase(room)
        room.save()
        return turn


def stop_turn(turn_id: int, reason: str = "manual") -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        if turn.status != "recording":
            raise RoomError(f"第 {turn_id} 段没有在计时（状态 {turn.status}）", 409)
        if turn.paused_at is not None:
            turn.paused_total += _now() - turn.paused_at
            turn.paused_at = None
        turn.status = "uploading"
        turn.ended_at = _now()
        _refresh_turn_media(turn)
        _refresh_phase(room)
        room.save()
        print(f"[turns] 第 {turn.id} 段结束（{reason}）", flush=True)
        return turn


def pause_turn(turn_id: int) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        if turn.status != "recording":
            raise RoomError(f"第 {turn_id} 段没有在计时", 409)
        if turn.paused_at is not None:
            raise RoomError(f"第 {turn_id} 段已经暂停", 409)
        turn.paused_at = _now()
        _refresh_phase(room)
        room.save()
        return turn


def resume_turn(turn_id: int) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        if turn.status != "recording":
            raise RoomError(f"第 {turn_id} 段没有在计时", 409)
        if turn.paused_at is None:
            raise RoomError(f"第 {turn_id} 段没有暂停", 409)
        turn.paused_total += _now() - turn.paused_at
        turn.paused_at = None
        _refresh_phase(room)
        room.save()
        return turn


def tick(now: float | None = None) -> list[int]:
    """服务端计时巡检：到点的轮次自动结束；“上传中”过了宽限期收敛。"""
    _ensure_loaded()
    with _LOCK:
        room = _CURRENT
        if room is None:
            return []
        now = _now() if now is None else now
        changed: list[int] = []

        for turn in room.plan:
            if turn.status != "recording" or turn.paused_at is not None:
                continue
            left = turn.remaining(now)
            if left is not None and left <= 0:
                turn.status = "uploading"
                turn.ended_at = now
                changed.append(turn.id)
                print(f"[timer] 第 {turn.id} 段到点，服务端自动结束", flush=True)

        # 停了很久还是“上传中”：有转写就收敛成 ready，没有就收敛成 error。
        for turn in room.plan:
            if turn.status != "uploading":
                continue
            # 老房间没有 ended_at：用“开始时间 + 计划时长”当完成时刻兜底
            ref = turn.ended_at
            if ref is None and turn.started_at is not None:
                ref = turn.started_at + max(1, turn.duration_sec)
            if ref is None or now - ref <= UPLOAD_GRACE_SEC:
                continue
            turn.ended_at = ref
            if any(k.status in ("pending", "stored", "transcribing") for k in turn.takes):
                continue                      # ASR 还在跑，继续等
            _refresh_turn_media(turn)
            if turn.status == "uploading":
                turn.status = "error"
                turn.error = "这一段没有收到音频（麦克风没开或上传失败）"
            changed.append(turn.id)
            print(f"[timer] 第 {turn.id} 段过了上传宽限期，收敛为 {turn.status}", flush=True)

        if changed:
            _refresh_phase(room)
            room.save()
        return changed


def close_room() -> None:
    """退出当前房间：先归档，再清空活动位。数据仍可从房间档案找回。"""
    global _CURRENT, _LOADED
    with _LOCK:
        if _CURRENT is not None:
            _CURRENT.save()
        _CURRENT = None
        _LOADED = True
        if ROOM_FILE.exists():
            ROOM_FILE.unlink()




# ---------------------------------------------------------------- 角色 / 占用

def _append_event(event: str, **fields) -> None:
    """只追加，不改写；A6 的审阅事件也写这里。"""
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = {"ts": round(_now(), 3), "event": event, **fields}
    with EVENTS_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _normalize_role(room: Room, role: str) -> str:
    raw = (role or "").strip()
    low = raw.lower()
    if low in ("judge", "裁判", "teacher", "老师"):
        return "judge"
    if low in ("audience", "aud", "观众"):
        return "audience"
    for t in room.plan:
        if t.seat.upper() == raw.upper():
            return t.seat
    for seat in STANDARD_SEATS:
        if seat.upper() == raw.upper():
            return seat
    return raw.upper()


def _role_kind(role: str) -> str:
    if role == "judge":
        return "judge"
    if role == "audience":
        return "audience"
    return "seat"


def _in_plan(room: Room, role: str) -> bool:
    return any(t.seat == role for t in room.plan)


def role_list(room: Room) -> list[str]:
    seats: list[str] = []
    for t in room.plan:
        if t.seat not in seats:
            seats.append(t.seat)
    for seat in STANDARD_SEATS:
        if seat not in seats:
            seats.append(seat)
    return seats + list(SPECIAL_ROLES)


def role_states(room: Room, device_id: str = "") -> list[dict]:
    out = []
    for role in role_list(room):
        kind = _role_kind(role)
        occ = room.occupants.get(role)
        out.append({
            "role": role,
            "kind": kind,
            "in_plan": _in_plan(room, role) if kind == "seat" else True,
            "occupied": bool(occ),
            "by": occ.name if occ else "",
            "source": occ.source if occ else "",
            "mine": bool(occ and occ.source == "student" and device_id
                         and occ.device_id == device_id),
            "since": occ.since if occ else None,
        })
    return out


def claim_role(role: str, name: str, device_id: str, takeover: bool = False) -> list[dict]:
    device_id = (device_id or "").strip()
    if not device_id:
        raise RoomError("缺少 device_id")
    name = (name or "").strip()[:24]
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        role = _normalize_role(room, role)
        if role not in role_list(room):
            raise RoomError(f"没有 {role} 这个角色", 404)
        kind = _role_kind(role)
        if kind == "seat" and not _in_plan(room, role):
            raise RoomError(f"{role} 不在当前轮次表里", 409)
        if kind == "audience":
            return role_states(room, device_id)

        existing = room.occupants.get(role)
        if existing and existing.source == "host":
            # 主持人手动设的"出席"只是占位；真实学生注册可直接接管。
            room.occupants[role] = Occupant(role=role, name=name or existing.name,
                                            device_id=device_id, source="student")
            _append_event("role_claim", role=role, name=name or existing.name,
                          device_id=device_id, previous="host")
        elif existing and existing.device_id != device_id:
            if not takeover:
                raise RoomError(f"{role} 已被 {existing.name or '另一台设备'} 占用", 409)
            room.occupants[role] = Occupant(role=role, name=name or existing.name, device_id=device_id)
            _append_event("role_takeover", role=role, name=name or existing.name,
                          device_id=device_id, previous=existing.name)
        elif existing:
            if name:
                existing.name = name
        else:
            room.occupants[role] = Occupant(role=role, name=name or role, device_id=device_id)
            _append_event("role_claim", role=role, name=name or role, device_id=device_id)
        room.save()
        return role_states(room, device_id)


def release_role(role: str, device_id: str) -> list[dict]:
    device_id = (device_id or "").strip()
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        role = _normalize_role(room, role)
        if _role_kind(role) == "audience":
            return role_states(room, device_id)
        existing = room.occupants.get(role)
        if existing and existing.device_id != device_id:
            raise RoomError(f"{role} 不是这台设备占用的", 409)
        if existing:
            del room.occupants[role]
            _append_event("role_release", role=role, name=existing.name, device_id=device_id)
            room.save()
        return role_states(room, device_id)


def set_presence(role: str, present: bool, name: str = "") -> list[dict]:
    """主持人手动设某席位出席 / 离线。手动出席只是占位，学生仍可正常注册接管。"""
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        role = _normalize_role(room, role)
        if role not in role_list(room):
            raise RoomError(f"没有 {role} 这个角色", 404)
        old = room.occupants.get(role)
        if present:
            room.occupants[role] = Occupant(
                role=role, name=(name or (old.name if old else "") or role)[:24],
                device_id="", source="host",
            )
            _append_event("presence_on", role=role, by="host")
        else:
            if old and old.source == "student":
                raise RoomError(f"{role} 由学生设备占用，请让学生自己退出", 409)
            if old:
                del room.occupants[role]
                _append_event("presence_off", role=role, by="host")
        room.save()
        return role_states(room)


def set_all_presence(present: bool) -> list[dict]:
    """一键全体出席 / 全部离线；只动主持人占位，不碰学生真实注册。"""
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        seats = [t.seat for t in room.plan if t.kind != "crossfire"]
        if present:
            for seat in seats:
                if seat not in room.occupants:
                    room.occupants[seat] = Occupant(
                        role=seat, name=seat, device_id="", source="host")
            _append_event("presence_all_on", seats=seats)
        else:
            for seat in seats:
                occ = room.occupants.get(seat)
                if occ and occ.source == "host":
                    del room.occupants[seat]
            _append_event("presence_all_off", seats=seats)
        room.save()
        return role_states(room)


# ---------------------------------------------------------------- 房间档案

def _valid_id(room_id: str) -> str:
    rid = str(room_id or "").strip().upper()
    if not ROOM_ID_RE.fullmatch(rid):
        raise RoomError("房间码不合法", 400)
    return rid


def list_rooms() -> list[dict]:
    """列出所有归档房间（含当前房间）；按最近保存排序。"""
    _ensure_loaded()
    out: list[dict] = []
    for p in ARCHIVE_DIR.glob("*.json"):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001  坏档案跳过，不影响列表
            continue
        turns = data.get("plan") or []
        out.append({
            "id": data.get("id") or p.stem,
            "name": data.get("name", ""),
            "motion": data.get("motion", ""),
            "phase": data.get("phase", ""),
            "created_at": data.get("created_at"),
            "saved_at": p.stat().st_mtime,
            "turns": len(turns),
            "transcripts": sum(1 for t in turns if t.get("transcript")),
            "analyses": sum(1 for t in turns if t.get("structure")),
            "no_checkin": bool(data.get("no_checkin")),
        })
    return sorted(out, key=lambda x: x["saved_at"] or 0, reverse=True)


def get_room(room_id: str) -> dict | None:
    """只读归档房间全文（转写 / 结构 / items / 已移除段），不切换当前房间。"""
    rid = _valid_id(room_id)
    p = ARCHIVE_DIR / f"{rid}.json"
    if not p.is_file():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    room = Room.from_dict(data)
    out = room.to_dict()
    out["saved_at"] = p.stat().st_mtime
    out["id"] = room.id or rid
    return out


def switch_room(room_id: str) -> Room:
    """把归档房间载入为当前房间；原当前房间先归档，数据不丢。"""
    global _CURRENT
    rid = _valid_id(room_id)
    p = ARCHIVE_DIR / f"{rid}.json"
    if not p.is_file():
        raise RoomError("房间不存在", 404)
    _ensure_loaded()
    with _LOCK:
        if _CURRENT is not None:
            _CURRENT.save()
        data = json.loads(p.read_text(encoding="utf-8"))
        room = Room.from_dict(data)
        room.id = room.id or rid
        _CURRENT = room
        _LOADED = True
        room.save()
        return room


def delete_room(room_id: str) -> None:
    rid = _valid_id(room_id)
    with _LOCK:
        if _CURRENT is not None and _CURRENT.id == rid:
            raise RoomError("不能删除当前活动房间", 409)
        p = ARCHIVE_DIR / f"{rid}.json"
        if p.exists():
            p.unlink()


# ---------------------------------------------------------------- 分析 / 审阅

def start_analysis(turn_id: int) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        if not turn.transcript:
            raise RoomError("这一段还没有转写文本，不能分析", 409)
        if len(turn.transcript.split()) < 20:
            raise RoomError("发言太短（<20 词），B 线不做分析", 409)
        turn.status = "analyzing"
        turn.error = ""
        room.save()
        return turn


def set_analysis(turn_id: int, structure: dict | None, items: list | None,
                 meta: dict | None = None) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        normalized = []
        for i, raw in enumerate(items or []):
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            item["id"] = str(item.get("id") or f"i{i + 1}")
            item.setdefault("kind", "note")
            item.setdefault("review", "unreviewed")
            normalized.append(item)
        turn.structure = structure if isinstance(structure, dict) else None
        turn.items = normalized
        turn.analysis_meta = meta if isinstance(meta, dict) else None
        turn.status = "ready"
        turn.error = ""
        _append_event("analysis_ready", turn=turn.id, items=len(normalized))
        room.save()
        return turn


def set_analysis_error(turn_id: int, message: str) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        turn.status = "error"
        turn.error = message
        _append_event("analysis_error", turn=turn.id)
        room.save()
        return turn


def review_item(turn_id: int, item_id: str, action: str,
                issue: str | None = None, fix: str | None = None) -> Turn:
    action = (action or "").strip().lower()
    if action not in ("keep", "edit", "delete"):
        raise RoomError("action 只能是 keep / edit / delete")
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        items = turn.items or []
        item = next((x for x in items if str(x.get("id")) == item_id), None)
        if item is None:
            raise RoomError(f"没有条目 {item_id}", 404)
        if action == "delete":
            items.remove(item)
            _append_event("item_review", turn=turn.id, item=item_id, action="delete")
        elif action == "edit":
            if issue is not None:
                item["issue"] = issue
            if fix is not None:
                item["fix"] = fix
            item["review"] = "edit"
            _append_event("item_review", turn=turn.id, item=item_id, action="edit")
        else:
            item["review"] = "keep"
            _append_event("item_review", turn=turn.id, item=item_id, action="keep")
        turn.items = items
        turn.status = "reviewed"
        room.save()
        return turn


def publish_turn(turn_id: int) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        if turn.status not in ("ready", "reviewed", "published"):
            raise RoomError(f"这一段还不能发布（当前 {turn.status}）", 409)
        # 不再拦"转写已变 / 条目为空"：主持人自己决定何时发布，过期只在 UI 提示。
        turn.status = "published"
        _append_event("publish", turn=turn.id, items=len(turn.items or []))
        room.save()
        return turn


# ---------------------------------------------------------------- 音频 / take

AUDIO_ROOT = Path(os.environ.get("AUDIO_ROOT") or (DATA_DIR.parent / "audio"))
AUDIO_ROOT.mkdir(parents=True, exist_ok=True)
_ALLOWED_EXT = {".webm", ".mp4", ".m4a", ".mp3", ".ogg", ".wav", ".aac",
                ".opus", ".caf", ".amr", ".flac", ".3gp", ".mov"}


def _slug(text: str, limit: int = 32) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", str(text or "")).strip("_")
    return (s or "x")[:limit]


def audio_dir(room: Room) -> Path:
    day = time.strftime("%Y-%m-%d", time.localtime())
    rid = time.strftime("room-%Y%m%d-%H%M%S", time.localtime(room.created_at))
    return AUDIO_ROOT / day / rid


def audio_path(room: Room, turn: Turn, source: str, ext: str, take_id: str) -> Path:
    ext = (ext or "").lower()
    if ext not in _ALLOWED_EXT:
        ext = ".webm"
    d = audio_dir(room)
    d.mkdir(parents=True, exist_ok=True)
    base = f"t{turn.id}-{_slug(turn.seat)}-{_slug(source)}"
    path = d / f"{base}{ext}"
    if path.exists():
        path = d / f"{base}-{_slug(take_id, 8)}{ext}"
    n = 2
    while path.exists():
        path = d / f"{base}-{_slug(take_id, 8)}-{n}{ext}"
        n += 1
    return path


def get_turn(turn_id: int) -> Turn:
    _ensure_loaded()
    with _LOCK:
        return _find(_require_room(), turn_id)


def get_take(turn_id: int, take_id: str) -> Take:
    _ensure_loaded()
    with _LOCK:
        turn = _find(_require_room(), turn_id)
        take = turn.take(take_id)
        if take is None:
            raise RoomError(f"没有 take {take_id}", 404)
        return take


def set_transcript(turn_id: int, text: str, *, structure: dict | None = None,
                   analysis_meta: dict | None = None, items: list | None = None,
                   manual: bool = True) -> Turn:
    """手工写回转写（可同时挂上一份已有的 B 分析）。

    manual=True 时，之后的上传/重转不会再覆盖全文。
    """
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        turn.transcript = (text or "").strip()
        turn.transcript_manual = bool(manual and turn.transcript)
        if structure is not None:
            turn.structure = structure
            turn.analysis_meta = analysis_meta or {}
            turn.items = items or []
            if turn.status in ("idle", "error", "interrupted", "uploading"):
                turn.status = "ready"
        elif turn.transcript and turn.status in ("idle", "error", "interrupted", "uploading"):
            turn.status = "ready"
        _refresh_phase(room)
        room.save()
        return turn


def add_take(turn_id: int, take_id: str, source: str, path: str,
             duration_sec: float = 0.0, status: str = "stored") -> Take:
    if source not in ("console", "phone", "trim"):
        raise RoomError("source 只能是 console / phone / trim")
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        if turn.take(take_id) is not None:
            raise RoomError(f"take_id 重复：{take_id}", 409)
        take = Take(take_id=take_id, source=source, path=str(path),
                    duration_sec=float(duration_sec or 0), status=status)
        turn.takes.append(take)
        _refresh_turn_media(turn)
        room.save()
        return take


def set_take_result(turn_id: int, take_id: str, *, status: str,
                    transcript: str = "", duration_sec: float | None = None,
                    error: str = "") -> Take:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        take = turn.take(take_id)
        if take is None:
            raise RoomError(f"没有 take {take_id}", 404)
        take.status = status
        if transcript:
            take.transcript = transcript
        if duration_sec is not None:
            take.duration_sec = float(duration_sec)
        take.error = error or ""
        _refresh_turn_media(turn)
        room.save()
        return take


def set_primary_take(turn_id: int, take_id: str) -> Turn:
    _ensure_loaded()
    with _LOCK:
        room = _require_room()
        turn = _find(room, turn_id)
        take = turn.take(take_id)
        if take is None:
            raise RoomError(f"没有 take {take_id}", 404)
        if take.status != "transcribed" or not take.transcript:
            raise RoomError("这个 take 还没有转写文本，不能设为主用", 409)
        turn.primary_take_id = take.take_id
        turn.primary_locked = True
        turn.transcript = take.transcript
        room.save()
        return turn


def _refresh_turn_media(turn: Turn) -> None:
    """按 take 状态推导主用文本与 turn.status。"""
    done = [t for t in turn.takes if t.status == "transcribed" and t.transcript]
    pending = [t for t in turn.takes if t.status in ("pending", "stored", "transcribing")]

    if done and not turn.transcript_manual:
        ids = {t.take_id for t in done}
        if (not turn.primary_locked) or (turn.primary_take_id not in ids):
            phone = [t for t in done if t.source == "phone"]
            turn.primary_take_id = (phone[-1] if phone else done[-1]).take_id
        primary = turn.take(turn.primary_take_id)
        if primary is None or not primary.transcript:
            primary = done[-1]
            turn.primary_take_id = primary.take_id
        turn.transcript = primary.transcript

    # 录音还在进行时，上传/转写不抢计时状态；等 stop 时再收敛
    if turn.status == "recording":
        return

    if pending:
        turn.status = "transcribing"
    elif done:
        turn.status = "ready"
    elif turn.takes:
        turn.status = "error"


def _require_room() -> Room:
    if _CURRENT is None:
        raise RoomError("还没有开房间", 404)
    return _CURRENT

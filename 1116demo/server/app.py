"""交互服务器（A 线）：当前房间 / 轮次表 / 计时。

运行：
    python3 -m uvicorn server.app:app --host 127.0.0.1 --port 8011

交互层：身份入口、轮次与计时、双路录音上传、外部 ASR、B 线分析、审阅/发布。
契约见 ../ARCHITECTURE.md；轮次模型见 server/rooms.py。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import (
    FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]          # 1116demo/
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:                                                 # 模块方式
    from . import asr, b_public, judge, results, rooms
except ImportError:                                  # 脚本方式
    import asr  # type: ignore
    import b_public  # type: ignore
    import judge  # type: ignore
    import results  # type: ignore
    import rooms  # type: ignore

STATIC = Path(__file__).parent / "static"
TURN_TICK_SEC = float(os.environ.get("TURN_TICK_SEC", "0.25"))
MAX_UPLOAD = int(os.environ.get("MAX_UPLOAD_MB", "40")) * 1024 * 1024


# ---------------------------------------------------------------- 计时巡检

def _timer_loop(stop: threading.Event) -> None:
    last_error = ""
    while not stop.wait(TURN_TICK_SEC):
        try:
            rooms.tick()
            last_error = ""
        except rooms.RoomError as exc:
            # 房间文件损坏时不要每 0.25 秒刷一次日志
            if str(exc) != last_error:
                print(f"[timer] {exc}", flush=True)
                last_error = str(exc)
        except Exception:  # noqa: BLE001
            traceback.print_exc()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        room = rooms.load()
        if room:
            print(f"[rooms] 当前房间：{room.motion}｜{len(room.plan)} 段｜{room.phase}", flush=True)
        else:
            print("[rooms] 还没有当前房间", flush=True)
    except Exception as exc:  # noqa: BLE001
        # 文件损坏不阻塞启动；接口会返回 500，DELETE /api/current 可清掉
        print(f"[rooms] 恢复失败：{exc}", flush=True)

    stop = threading.Event()
    timer = threading.Thread(target=_timer_loop, args=(stop,), daemon=True, name="turn-timer")
    timer.start()

    if os.environ.get("ASR_WARMUP", "1") == "1":
        def warm():
            print(f"[asr] warmup {asr.warmup()}", flush=True)

        threading.Thread(target=warm, daemon=True, name="asr-warmup").start()

    try:
        yield
    finally:
        stop.set()
        timer.join(timeout=2)


app = FastAPI(title="AMdebate", docs_url="/api/docs", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def _no_store_html(request, call_next):
    """页面 HTML 不缓存：避免浏览器继续显示旧版入口页。静态资源仍可缓存。"""
    response = await call_next(request)
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.exception_handler(results.ResultError)
def _result_error(_request, exc: results.ResultError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)


@app.exception_handler(rooms.RoomError)
def _room_error(_request, exc: rooms.RoomError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)


@app.exception_handler(judge.JudgeError)
def _judge_error(_request, exc: judge.JudgeError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)


# ---------------------------------------------------------------- 请求模型

class OpenRoomReq(BaseModel):
    motion: str
    plan: list[dict] | None = None
    name: str = ""                      # 房间备注名（可选）


class RoomPatchReq(BaseModel):
    motion: str | None = None
    no_checkin: bool | None = None      # 免学生进入/注册开关
    name: str | None = None             # 房间备注名


class PresenceReq(BaseModel):
    present: bool
    name: str = ""


class AllPresenceReq(BaseModel):
    present: bool


class PlanReq(BaseModel):
    plan: list[dict]


class TakeReq(BaseModel):
    take_id: str
    provider: str | None = None      # 单次覆盖 ASR 路径：http / dashscope


class TranscriptReq(BaseModel):
    text: str
    structure: dict | None = None
    analysis_meta: dict | None = None
    items: list | None = None


class AnalyzeReq(BaseModel):
    text: str
    seat: str = ""
    side: str = "gov"
    speech_type: str = ""
    motion: str = ""


class TrimReq(BaseModel):
    take_id: str
    start_sec: float = 0.0
    end_sec: float | None = None


class ClaimReq(BaseModel):
    device_id: str
    name: str = ""
    takeover: bool = False


class ReleaseReq(BaseModel):
    device_id: str


class ItemReviewReq(BaseModel):
    action: str
    issue: str | None = None
    fix: str | None = None


class TurnPatchReq(BaseModel):
    seat: str | None = None
    side: str | None = None
    speech_type: str | None = None
    kind: str | None = None             # speech | crossfire
    duration_sec: int | None = None


# ---------------------------------------------------------------- 页面

@app.get("/")
def home_page():
    """首页：先介绍这是什么，再让用户选身份 / 入口。"""
    return FileResponse(STATIC / "home.html")


@app.get("/enter")
def entry_page():
    """身份入口：主持人/裁判、辩手、观众。没有二维码，没有口令。"""
    return FileResponse(STATIC / "entry.html")


@app.get("/host")
def host_page():
    return FileResponse(STATIC / "room.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return PlainTextResponse("", status_code=204)


@app.get("/seat")
def seat_page():
    """辩手页：只看自己的席位与麦克风状态。"""
    return FileResponse(STATIC / "seat.html")


@app.get("/rooms")
def rooms_page():
    """房间档案：列出所有归档房间，可回看转写 / 分析。"""
    return FileResponse(STATIC / "archive.html")


@app.get("/rooms/{room_id}")
def room_detail_page(room_id: str):
    return FileResponse(STATIC / "archive.html")


@app.get("/mic")
def mic_page():
    """试音：只在本机录/放，不上传、不转写。"""
    return FileResponse(STATIC / "mic.html")


@app.get("/watch")
def watch_page():
    """观众页：席位是否进入 + 当前说话人/倒计时 + 实时转写（不含姓名/分数）。"""
    return FileResponse(STATIC / "watch.html")


@app.get("/j")
def j_page():
    # 兼容旧链接：身份选择统一到 /enter
    return RedirectResponse("/enter", status_code=302)


@app.get("/join")
def join_page():
    return RedirectResponse("/enter", status_code=302)


# ---------------------------------------------------------------- API

@app.get("/health")
def health():
    try:
        from pipeline import llm

        pipe = {"ok": True, "llm": llm.health()}
    except Exception as exc:  # noqa: BLE001
        pipe = {"ok": False, "error": str(exc)}

    mem = {}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines()[:3]:
            key, val = line.split(":", 1)
            mem[key] = val.strip()
    except OSError:
        pass

    room = rooms.current()
    return {
        "ok": True,
        "asr": asr.health(),
        "pipeline": pipe,
        "mem": mem,
        "room": None if room is None else {
            "id": room.id,
            "name": room.name,
            "motion": room.motion,
            "phase": room.phase,
            "turns": len(room.plan),
        },
        "timer_tick_sec": TURN_TICK_SEC,
    }


def _seat_view(snap: dict, seat: str, device_id: str) -> dict:
    occ = (snap.get("occupants") or {}).get(seat)
    # 免进入模式：席位直链即录音，不做设备绑定、不判断席位被谁占用。
    no_checkin = bool(snap.get("no_checkin"))
    plan = []
    for t in snap["plan"]:
        entry = {
            "id": t["id"], "seat": t["seat"], "side": t["side"],
            "speech_type": t["speech_type"], "kind": t["kind"],
            "duration_sec": t["duration_sec"],
            "status": t["status"], "started_at": t["started_at"],
            "paused_at": t["paused_at"], "paused_total": t["paused_total"],
            "remaining_sec": t["remaining_sec"], "elapsed_sec": t["elapsed_sec"],
            "takes": [
                {"take_id": k["take_id"], "source": k["source"],
                 "status": k["status"], "duration_sec": k["duration_sec"],
                 "error": k["error"]}
                for k in t["takes"]
            ],
            "items": [],
        }
        # 发布后前端可拿该段 structure（B 图）；未发布不下发
        entry["structure"] = t.get("structure") if t["status"] == "published" else None
        # 只有已发布、且是本人的轮次，才给条目；quote（原句）不下发
        if t["status"] == "published" and t["seat"] == seat:
            entry["items"] = [
                {"id": i.get("id"), "kind": i.get("kind"),
                 "issue": i.get("issue"), "fix": i.get("fix")}
                for i in (t.get("items") or [])
            ]
        plan.append(entry)
    return {
        "motion": snap["motion"], "phase": snap["phase"], "plan": plan,
        "no_checkin": no_checkin,
        "active_turn_id": snap["active_turn_id"], "next_turn_id": snap["next_turn_id"],
        "server_now": snap["server_now"],
        "self": {
            "seat": seat,
            "in_plan": any(t["seat"] == seat for t in snap["plan"]),
            "occupied": bool(occ) or no_checkin,
            "mine": bool(occ and device_id and occ.get("device_id") == device_id) or no_checkin,
            "no_checkin": no_checkin,
        },
    }


def _audience_view(snap: dict) -> dict:
    occupants = snap.get("occupants") or {}
    seats: list[str] = []
    for t in snap["plan"]:
        # crossfire 段是双方同时发言，不占席位、也不需要有人进入
        if t.get("kind") == "crossfire":
            continue
        seat = t["seat"]
        if seat not in seats:
            seats.append(seat)
    transcripts = []
    for t in snap["plan"]:
        if t.get("transcript"):
            transcripts.append({
                "turn_id": t["id"], "seat": t["seat"],
                "speech_type": t["speech_type"], "kind": t["kind"],
                "text": t["transcript"],
            })

    # 当前 / 下一段：只给席位、发言类型与计时，不给姓名、take 路径或其它 plan 细节
    active_id = snap.get("active_turn_id")
    next_id = snap.get("next_turn_id")
    by_id = {t["id"]: t for t in snap["plan"]}

    current = None
    active = by_id.get(active_id)
    if active is not None:
        current = {
            "turn_id": active["id"], "seat": active["seat"],
            "speech_type": active["speech_type"], "kind": active["kind"],
            "status": active["status"],
            "remaining_sec": active.get("remaining_sec"),
            "duration_sec": active["duration_sec"],
            "paused": active.get("paused_at") is not None,
        }

    next_up = None
    nxt = by_id.get(next_id)
    if nxt is not None:
        next_up = {
            "turn_id": nxt["id"], "seat": nxt["seat"],
            "speech_type": nxt["speech_type"], "kind": nxt["kind"],
        }

    no_checkin = bool(snap.get("no_checkin"))
    return {
        "id": snap.get("id", ""), "name": snap.get("name", ""),
        "motion": snap["motion"], "phase": snap["phase"],
        "no_checkin": no_checkin,
        "seats": [{"seat": s, "entered": no_checkin or s in occupants} for s in seats],
        "transcripts": transcripts,
        "active_turn_id": active_id,
        "next_turn_id": next_id,
        "current": current,
        "next": next_up,
        "server_now": snap["server_now"],
    }


_ANALYSIS = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analyze")


def _run_analysis(turn_id: int) -> None:
    try:
        room = rooms.current()
        turn = rooms.get_turn(turn_id)
        if room is None:
            raise RuntimeError("当前房间不见了")
        try:
            from pipeline.am12 import analyze_speech as analyze_am12
        except ImportError:
            analyze_am12 = None
        if analyze_am12 is not None:
            result = analyze_am12(turn.transcript, turn.seat, turn.side,
                                  turn.speech_type, room.motion)
        else:
            from pipeline import analyze_speech

            params = getattr(analyze_speech, "__code__", None)
            names = params.co_varnames[: params.co_argcount] if params else ()
            if "side" in names:
                result = analyze_speech(turn.transcript, turn.seat, turn.side,
                                        turn.speech_type, room.motion)
            else:
                print("[analysis] 只有旧 3 参数 analyze_speech", flush=True)
                result = analyze_speech(turn.transcript, turn.seat, room.motion)
        if not isinstance(result, dict):
            raise RuntimeError("analyze_speech 返回不是 dict")
        if "scores" in result or (isinstance(result.get("feedback"), dict)
                                  and "scores" in result["feedback"]):
            print("[analysis] 检测到旧版 scores，已忽略", flush=True)
        structure = result.get("structure")
        items = result.get("items")
        if structure is None and items is None:
            raise RuntimeError("B 线暂未返回 structure/items（等 B 线接上）")
        meta = dict(result.get("meta") or {})
        # B 的 degraded 在顶层，不在 meta；不补这一行会把它丢掉
        meta["degraded"] = bool(result.get("degraded"))
        rooms.set_analysis(turn_id, structure, items, meta)
        print(f"[analysis] t{turn_id} 完成：items={len(items or [])}", flush=True)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        try:
            rooms.set_analysis_error(turn_id, f"分析失败：{exc}")
        except Exception:  # noqa: BLE001
            pass


@app.post("/api/results/save")
def save_result():
    """把当前房间的转写 + B 结果存成服务器快照，返回下载地址。"""
    room = rooms.current()
    if room is None:
        raise HTTPException(404, "还没有开房间")
    try:
        return results.save_snapshot(room)
    except results.ResultError:
        raise
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        raise HTTPException(500, f"保存结果失败：{exc}") from exc


@app.get("/api/results")
def list_results():
    return {"results": results.list_results()}


@app.get("/api/results/{result_id}/download")
def download_result(result_id: str):
    path = results.zip_result(result_id)
    return FileResponse(path, media_type="application/zip", filename=f"{result_id}.zip")


@app.get("/api/results/{result_id}/file/{name}")
def result_file(result_id: str, name: str):
    return FileResponse(results.file_path(result_id, name))


@app.get("/api/current")
def get_current(view: str = "host", seat: str = "", device_id: str = ""):
    snap = rooms.snapshot(device_id)
    if snap is None:
        return {"room": None}
    if view == "audience":
        return {"room": _audience_view(snap)}
    if view == "seat":
        seat = (seat or "").strip()
        if not seat:
            raise HTTPException(400, "seat 不能为空")
        return {"room": _seat_view(snap, seat, device_id)}
    return {"room": snap}


@app.post("/api/rooms")
def open_room(req: OpenRoomReq):
    room = rooms.open_room(req.motion, req.plan, req.name)
    return room.to_dict()


@app.get("/api/rooms")
def list_rooms():
    return {"rooms": rooms.list_rooms()}


@app.get("/api/rooms/{room_id}")
def get_archive_room(room_id: str):
    room = rooms.get_room(room_id)
    if room is None:
        raise HTTPException(404, "房间不存在")
    return {"room": room}


@app.post("/api/rooms/{room_id}/open")
def switch_room(room_id: str):
    return rooms.switch_room(room_id).to_dict()


@app.delete("/api/rooms/{room_id}")
def delete_archive_room(room_id: str):
    rooms.delete_room(room_id)
    return {"ok": True}


@app.post("/api/roles/{role}/presence")
def set_presence(role: str, req: PresenceReq):
    return {"ok": True, "roles": rooms.set_presence(role, req.present, req.name)}


@app.post("/api/current/present-all")
def set_all_presence(req: AllPresenceReq):
    return {"ok": True, "roles": rooms.set_all_presence(req.present)}


@app.post("/api/roles/{role}/claim")
def claim_role(role: str, req: ClaimReq):
    states = rooms.claim_role(role, req.name, req.device_id, req.takeover)
    return {"ok": True, "role": role, "roles": states}


@app.post("/api/roles/{role}/release")
def release_role(role: str, req: ReleaseReq):
    states = rooms.release_role(role, req.device_id)
    return {"ok": True, "roles": states}


@app.patch("/api/current")
def patch_room(req: RoomPatchReq):
    room = rooms.update_room(req.motion, req.no_checkin, req.name)
    return room.to_dict()


@app.delete("/api/current")
def delete_room():
    rooms.close_room()
    return {"ok": True}


@app.put("/api/plan")
def put_plan(req: PlanReq):
    room = rooms.update_plan(req.plan)
    return room.to_dict()


def _disk_pct() -> tuple[float, object]:
    usage = shutil.disk_usage(str(rooms.AUDIO_ROOT))
    return usage.used / usage.total, usage


@app.post("/api/turns/{turn_id}/audio")
def upload_turn_audio(turn_id: int, file: UploadFile = File(...),
                      source: str = Form(...), take_id: str = Form("")):
    """先落盘，再调外部 ASR。转写失败也保留音频。"""
    room = rooms.current()
    if room is None:
        raise HTTPException(404, "还没有开房间")
    turn = rooms.get_turn(turn_id)

    source = (source or "").strip().lower()
    if source not in ("console", "phone"):
        raise HTTPException(400, "source 只能是 console 或 phone")

    pct, usage = _disk_pct()
    if pct > 0.92:
        raise HTTPException(
            507,
            f"磁盘已用 {pct * 100:.0f}%（>{92}%），拒收音频；剩余 "
            f"{usage.free / 1024 / 1024 / 1024:.2f} GB",
        )
    if pct > 0.85:
        print(f"[audio] 磁盘 {pct * 100:.1f}% 超过 85% 告警线", flush=True)

    take_id = (take_id or "").strip() or uuid.uuid4().hex
    if turn.take(take_id) is not None:
        raise HTTPException(409, f"take_id 重复：{take_id}")

    suffix = Path(file.filename or "").suffix.lower()
    dst = rooms.audio_path(room, turn, source, suffix, take_id)
    size = 0
    with dst.open("wb") as fh:
        while True:
            chunk = file.file.read(1 << 20)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_UPLOAD:
                fh.close()
                dst.unlink(missing_ok=True)
                raise HTTPException(413, f"音频超过 {MAX_UPLOAD // 1024 // 1024}MB")
            fh.write(chunk)

    rooms.add_take(
        turn_id, take_id, source, str(dst), 0.0,
        "stored" if size >= 2000 else "too_short",
    )

    def failed(message: str) -> JSONResponse:
        rooms.set_take_result(turn_id, take_id, status="error", error=message)
        print(f"[asr] t{turn_id} {source} 失败：{message}", flush=True)
        return JSONResponse(status_code=200, content={
            "take_id": take_id, "source": source, "duration_sec": 0.0,
            "transcript": None, "audio_path": str(dst), "error": message,
            "status": "error",
        })

    if size < 2000:
        rooms.set_take_result(turn_id, take_id, status="too_short",
                              error=f"音频太小（{size} bytes）")
        return JSONResponse(status_code=200, content={
            "take_id": take_id, "source": source, "duration_sec": 0.0,
            "transcript": None, "audio_path": str(dst),
            "error": f"音频太小（{size} bytes）", "status": "too_short",
        })

    try:
        result = asr.transcribe_file(dst)
    except asr.AsrError as exc:
        return failed(str(exc))
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        return failed(f"ASR 异常：{exc}")

    rooms.set_take_result(
        turn_id, take_id, status="transcribed",
        transcript=result["text"], duration_sec=result["duration_sec"],
    )
    print(f"[asr] t{turn_id} {source} 转写 {result['duration_sec']}s 音频，"
          f"用时 {result['elapsed_sec']}s，{len(result['text'])} 字符", flush=True)
    return {
        "take_id": take_id,
        "source": source,
        "duration_sec": result["duration_sec"],
        # 辩手端不上文本；只有 host 的 /api/current?view=host 能看到全文
        "transcript": result["text"] if source == "console" else None,
        "audio_path": str(dst),
        "elapsed_sec": result["elapsed_sec"],
        "status": "transcribed",
    }


@app.post("/api/turns/{turn_id}/analyze")
def analyze_turn(turn_id: int):
    rooms.start_analysis(turn_id)
    _ANALYSIS.submit(_run_analysis, turn_id)
    return {"queued": True, "turn_id": turn_id}


@app.post("/api/turns/{turn_id}/items/{item_id}/review")
def review_item(turn_id: int, item_id: str, req: ItemReviewReq):
    rooms.review_item(turn_id, item_id, req.action, req.issue, req.fix)
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/publish")
def publish_turn(turn_id: int):
    rooms.publish_turn(turn_id)
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/retranscribe")
def retranscribe(turn_id: int, req: TakeReq):
    if req.provider and req.provider not in ("http", "dashscope"):
        raise HTTPException(400, "provider 只能是 http 或 dashscope")
    take = rooms.get_take(turn_id, req.take_id)
    path = Path(take.path)
    if not path.exists():
        raise HTTPException(404, "音频文件不存在，无法重转")
    rooms.set_take_result(turn_id, req.take_id, status="transcribing")
    try:
        result = asr.transcribe_file(path, provider=req.provider)
    except asr.AsrError as exc:
        rooms.set_take_result(turn_id, req.take_id, status="error", error=str(exc))
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        rooms.set_take_result(turn_id, req.take_id, status="error",
                              error=f"ASR 异常：{exc}")
        raise HTTPException(500, f"ASR 异常：{exc}") from exc
    rooms.set_take_result(turn_id, req.take_id, status="transcribed",
                          transcript=result["text"],
                          duration_sec=result["duration_sec"])
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/transcript")
def write_transcript(turn_id: int, req: TranscriptReq):
    """手工写回转写（可同时挂一份已有分析）。之后 take 不再覆盖全文。"""
    if not req.text.strip():
        raise HTTPException(400, "转写不能为空")
    rooms.set_transcript(turn_id, req.text, structure=req.structure,
                         analysis_meta=req.analysis_meta, items=req.items)
    return rooms.snapshot()


@app.post("/api/analyze")
def analyze_text(req: AnalyzeReq):
    """纯文本分析：不依赖房间状态，直接返回 B 线结构。

    房间只是其中一种调用方；同一个函数也可以给离线批处理/别的工具用。
    """
    text = (req.text or "").strip()
    if len(text.split()) < 20:
        raise HTTPException(400, "文本太短（<20 词），B 线不做分析")
    try:
        from pipeline.am12 import analyze_speech

        result = analyze_speech(text, req.seat or "SPEAKER", req.side or "gov",
                                req.speech_type or "speech", req.motion or "")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        raise HTTPException(500, f"B 线失败：{type(exc).__name__}: {exc}") from exc
    return {
        "structure": result.get("structure"),
        "items": result.get("items") or [],
        "degraded": bool(result.get("degraded")),
        "meta": result.get("meta") or {},
    }


@app.post("/api/turns/{turn_id}/trim")
def trim_take(turn_id: int, req: TrimReq):
    """裁掉开头/结尾后重新转写（单麦整场时修“上一段收尾落进下一段”）。

    原 take 保留不动；裁切结果是新 take（source=trim），转写成功后设为主用。
    """
    turn = rooms.get_turn(turn_id)
    src_take = rooms.get_take(turn_id, req.take_id)
    src = Path(src_take.path)
    if not src.exists():
        raise HTTPException(404, "原音频不存在，无法裁切")

    start = max(0.0, float(req.start_sec or 0.0))
    end = None if req.end_sec is None else float(req.end_sec)
    if end is not None and end <= start:
        raise HTTPException(400, "结尾必须大于开头")
    room = rooms.current()
    if room is None:
        raise HTTPException(404, "还没有开房间")

    new_take_id = uuid.uuid4().hex
    dst = rooms.audio_path(room, turn, "trim", ".webm", new_take_id)
    cmd = [asr.FFMPEG, "-y", "-v", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.2f}"]
    cmd += ["-i", str(src)]
    if end is not None:
        cmd += ["-t", f"{end - start:.2f}"]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "libopus", "-b:a", "32k", str(dst)]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=600)
    except subprocess.TimeoutExpired as exc:  # noqa: F841
        raise HTTPException(500, "裁切超时（ffmpeg）") from exc
    if proc.returncode != 0 or not dst.exists() or dst.stat().st_size < 1000:
        raise HTTPException(500, f"裁切失败：{proc.stderr.decode('utf-8', 'ignore')[:200]}")

    rooms.add_take(turn_id, new_take_id, "trim", str(dst), 0.0, "stored")
    print(f"[trim] t{turn_id} {req.take_id[:8]} → {new_take_id[:8]} "
          f"start={start:.1f}s end={end if end is not None else 'end'}", flush=True)

    try:
        result = asr.transcribe_file(dst)
    except asr.AsrError as exc:
        rooms.set_take_result(turn_id, new_take_id, status="error", error=str(exc))
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        rooms.set_take_result(turn_id, new_take_id, status="error", error=f"ASR 异常：{exc}")
        raise HTTPException(500, f"ASR 异常：{exc}") from exc

    rooms.set_take_result(turn_id, new_take_id, status="transcribed",
                          transcript=result["text"], duration_sec=result["duration_sec"])
    rooms.set_primary_take(turn_id, new_take_id)
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/primary")
def set_primary_take(turn_id: int, req: TakeReq):
    rooms.set_primary_take(turn_id, req.take_id)
    return rooms.snapshot()


@app.patch("/api/turns/{turn_id}")
def patch_turn(turn_id: int, req: TurnPatchReq):
    fields = req.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(400, "没有要改的字段")
    turn = rooms.update_turn(turn_id, fields)
    return turn.to_dict()


@app.post("/api/turns/{turn_id}/start")
def start_turn(turn_id: int):
    rooms.start_turn(turn_id)
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/stop")
def stop_turn(turn_id: int):
    rooms.stop_turn(turn_id)
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/pause")
def pause_turn(turn_id: int):
    rooms.pause_turn(turn_id)
    return rooms.snapshot()


@app.post("/api/turns/{turn_id}/resume")
def resume_turn(turn_id: int):
    rooms.resume_turn(turn_id)
    return rooms.snapshot()


# ---------------------------------------------------------------- 全员 B 图 / 评委打分
# 只追加路由与只读派生视图；不改现有 /api/results、audience / seat / host 的语义。

class JudgeSaveReq(BaseModel):
    scores: dict[str, int] = {}
    reason: str = ""
    comment: str = ""


@app.get("/am12/{turn_id}.html", response_class=HTMLResponse)
def am12_single(turn_id: str):
    """单席 B 图 HTML：手机可直接打开。"""
    room = rooms.current()
    if room is None:
        raise HTTPException(404, "还没有开房间")
    raw = turn_id[:-5] if turn_id.endswith(".html") else turn_id
    try:
        tid = int(raw)
    except ValueError as exc:
        raise HTTPException(404, "轮次 id 不合法") from exc
    turn = rooms.get_turn(tid)
    if not turn.structure:
        raise HTTPException(404, "这一段还没有 B 结构，先分析")
    meta = dict(turn.analysis_meta or {})
    degraded = bool(meta.get("degraded"))
    try:
        from pipeline.am12.render import render_result

        html = render_result({
            "speaker": turn.seat, "side": turn.side,
            "speech_type": turn.speech_type, "motion": room.motion,
            "structure": turn.structure, "items": turn.items or [],
            "degraded": degraded, "meta": meta,
        }, f"AMdebate · {turn.seat} · am12")
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        raise HTTPException(500, f"渲染 B 图失败：{exc}") from exc
    return HTMLResponse(html)


@app.get("/b", response_class=HTMLResponse)
def b_page():
    """所有人可看：当前房间所有带 structure 的轮次的 B 论证图。

    没有房间 / 还没有 structure / 渲染失败都给可读页面，不返回 500。
    """
    room = rooms.current()
    if room is None:
        return HTMLResponse(
            b_public.empty_html("", "还没有开房间，等主持人开房并分析。"),
            status_code=200,
        )
    return HTMLResponse(b_public.render_room(room), status_code=200)


@app.get("/api/b/status")
def b_status():
    """给观众页/辩手页的小入口用：有没有 B 结果、有几个席位、房间阶段。"""
    room = rooms.current()
    if room is None:
        return {"room": False, "ready": False, "speakers": [], "phase": None, "url": "/b"}
    seats = b_public.analyzed_seats(room)
    return {
        "room": True,
        "ready": bool(seats),
        "speakers": seats,
        "phase": room.phase,
        "url": "/b",
    }


@app.get("/rec")
def rec_page():
    """单设备：主持人代录，全部席位自动接管；不要求辩手点进入。"""
    return FileResponse(STATIC / "rec.html")


@app.get("/review")
def review_page():
    return FileResponse(STATIC / "review.html")


@app.get("/judge")
def judge_page():
    """评委/主持人打分页；不显示胜负，也不把分数送到观众页。"""
    return FileResponse(STATIC / "judge.html")


def _judge_seats() -> list[str]:
    room = rooms.current()
    if room is None:
        return []
    seats: list[str] = []
    for t in room.plan:
        if t.seat not in seats:
            seats.append(t.seat)
    return seats


@app.get("/api/judge")
def get_judge():
    room = rooms.current()
    return judge.state(motion=room.motion if room else "", seats=_judge_seats())


@app.get("/api/judge/rubric")
def get_judge_rubric():
    return judge.rubric_payload()


@app.post("/api/judge/{seat}")
def save_judge(seat: str, req: JudgeSaveReq):
    """保存某个席位的分数与理由；只落盘，不做汇总与胜负判断。"""
    room = rooms.current()
    if room is None:
        raise HTTPException(404, "还没有开房间")
    seats = _judge_seats()
    if seats and seat not in seats:
        raise HTTPException(404, f"席位 {seat} 不在当前轮次表")
    saved = judge.save_seat(seat, req.scores, req.reason, req.comment,
                            motion=room.motion)
    return {**saved, "note": "已保存；不计算总分与胜负。"}

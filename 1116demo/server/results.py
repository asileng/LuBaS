"""辩论结果快照：转写 + B 结果存服务器，并打包下载。

目录：server/data/results/<YYYYmmdd-HHMMSS>-<slug>/
  result.json      完整快照（轮次、take、structure、items、meta）
  transcript.json  {"topic": ..., "transcripts": [{"speaker","content"}]}
  b.json           每席的 structure / items / analysis_meta
  b.html           B 线渲染的论证图（有 structure 时；失败不阻塞保存）
  bundle.zip       以上文件的压缩包（下载端点也按需重建）

只读当前房间，不改房间状态；不依赖 pipeline 以外的东西（B 渲染失败会写 b_render_error.txt）。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
RESULTS_DIR = Path(os.environ.get("RESULTS_DIR") or (DATA_DIR / "results"))


class ResultError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _slug(text: str, limit: int = 32) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", str(text or "")).strip("-")
    return (s or "debate")[:limit]


def _turn_doc(t) -> dict:
    return {
        "id": t.id, "seat": t.seat, "side": t.side,
        "speech_type": t.speech_type, "kind": t.kind, "duration_sec": t.duration_sec,
        "status": t.status, "error": t.error,
        "started_at": t.started_at, "paused_total": t.paused_total,
        "primary_take_id": t.primary_take_id, "primary_locked": t.primary_locked,
        "transcript": t.transcript,
        "takes": [k.to_dict() for k in t.takes],
        "structure": t.structure, "items": t.items,
        "analysis_meta": t.analysis_meta, "analysis_stale": t.analysis_stale(),
    }


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def _render_b_html(room, turn_docs: list[dict], out: Path) -> str:
    """用 B 线自己的 render_results 生成论证图；与保存解耦，失败只记录。"""
    analyses = []
    for t in turn_docs:
        if not t.get("structure"):
            continue
        meta = t.get("analysis_meta") or {}
        analyses.append({
            "speaker": t["seat"], "side": t["side"],
            "speech_type": t["speech_type"], "kind": t["kind"], "motion": room.motion,
            "structure": t["structure"], "items": t.get("items") or [],
            "degraded": bool(meta.get("degraded")), "meta": meta,
        })
    if not analyses:
        return "skip: 没有 structure"
    try:
        from pipeline.am12.render import render_results
        html = render_results(analyses, title=f"AMdebate · {room.motion}")
        _write(out, html)
        return f"ok: {len(analyses)} 席"
    except Exception as exc:  # noqa: BLE001
        _write(out.with_name("b_render_error.txt"), f"{type(exc).__name__}: {exc}\n")
        return f"error: {exc}"


def save_snapshot(room) -> dict:
    """把当前房间存成一个不可变快照；返回 id、文件列表与下载 URL。"""
    now = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
    slug = _slug(room.motion)
    rid = f"{stamp}-{slug}"
    out_dir = RESULTS_DIR / rid
    n = 2
    while out_dir.exists():
        rid = f"{stamp}-{slug}-{n}"
        out_dir = RESULTS_DIR / rid
        n += 1
    out_dir.mkdir(parents=True, exist_ok=False)

    turns = [_turn_doc(t) for t in room.plan]
    transcripts = [
        {"speaker": t["seat"], "content": t["transcript"]}
        for t in turns if t.get("transcript")
    ]
    transcript_doc = {"topic": room.motion, "transcripts": transcripts}
    b_doc = {
        "motion": room.motion, "saved_at": round(now, 3),
        "turns": [
            {"turn_id": t["id"], "speaker": t["seat"], "side": t["side"],
             "speech_type": t["speech_type"], "transcript": t["transcript"],
             "structure": t["structure"], "items": t["items"],
             "meta": t["analysis_meta"], "stale": t.get("analysis_stale")}
            for t in turns if t.get("structure") or t.get("items")
        ],
        "missing": [t["seat"] for t in turns if not t.get("structure")],
    }
    result_doc = {
        "id": rid, "motion": room.motion, "phase": room.phase,
        "created_at": room.created_at, "saved_at": round(now, 3),
        "turns": turns,
        "transcript": transcript_doc,
        "b": b_doc,
    }

    _write(out_dir / "result.json", json.dumps(result_doc, ensure_ascii=False, indent=2))
    _write(out_dir / "transcript.json", json.dumps(transcript_doc, ensure_ascii=False, indent=2))
    _write(out_dir / "b.json", json.dumps(b_doc, ensure_ascii=False, indent=2))
    b_status = _render_b_html(room, turns, out_dir / "b.html")

    _write(out_dir / "README.md",
           f"# {room.motion}\n\n"
           f"- 保存时间：{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(now))}\n"
           f"- 轮次：{len(turns)}；有转写：{len(transcripts)}；B 结构：{b_status}\n"
           f"- `transcript.json`：`{{topic, transcripts:[{{speaker, content}}]}}`\n"
           f"- `b.json`：每席 `structure / items / analysis_meta`\n"
           f"- `b.html`：B 线渲染的论证图（如果生成成功）\n"
           f"- `result.json`：完整快照（含 take 元数据）\n")

    files = sorted(p.name for p in out_dir.iterdir() if p.is_file())
    zip_path = out_dir / "bundle.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in files:
            if name != "bundle.zip":
                zf.write(out_dir / name, arcname=f"{rid}/{name}")
    files = sorted(p.name for p in out_dir.iterdir() if p.is_file())

    return {
        "id": rid, "saved_at": round(now, 3), "motion": room.motion,
        "turns": len(turns), "transcripts": len(transcripts),
        "b_status": b_status, "files": files,
        "download_url": f"/api/results/{rid}/download",
    }


def list_results() -> list[dict]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for d in sorted(RESULTS_DIR.iterdir(), reverse=True):
        if not d.is_dir():
            continue
        meta_path = d / "result.json"
        motion = ""
        saved_at = d.stat().st_mtime
        turns = 0
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            motion = meta.get("motion", "")
            saved_at = meta.get("saved_at", saved_at)
            turns = len(meta.get("turns", []))
        except Exception:  # noqa: BLE001
            pass
        out.append({
            "id": d.name, "motion": motion, "saved_at": saved_at,
            "turns": turns, "download_url": f"/api/results/{d.name}/download",
        })
    return out[:50]


def _safe_dir(result_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", result_id or ""):
        raise ResultError("结果 id 不合法", 400)
    d = (RESULTS_DIR / result_id).resolve()
    root = RESULTS_DIR.resolve()
    if root not in d.parents or not d.is_dir():
        raise ResultError("结果不存在", 404)
    return d


def result_dir(result_id: str) -> Path:
    return _safe_dir(result_id)


def file_path(result_id: str, name: str) -> Path:
    d = _safe_dir(result_id)
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name or ""):
        raise ResultError("文件名不合法", 400)
    p = (d / name).resolve()
    if d not in p.parents or not p.is_file():
        raise ResultError("文件不存在", 404)
    return p


def zip_result(result_id: str) -> Path:
    d = _safe_dir(result_id)
    zip_path = d / "bundle.zip"
    if zip_path.exists() and zip_path.stat().st_mtime >= max(
        (p.stat().st_mtime for p in d.iterdir() if p.is_file() and p.name != "bundle.zip"),
        default=0,
    ):
        return zip_path
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in d.iterdir():
            if p.is_file() and p.name != "bundle.zip":
                zf.write(p, arcname=f"{d.name}/{p.name}")
    return zip_path

"""评委打分：复用 debate judge 的 ScoringRubric，只收集分数与理由。

reference（唯一来源）：
    kodwa  D:\\task\\coding\\judge-debate
    src/components/ScoringRubric.tsx   卡片与分档的渲染方式
    src/data/mockData.ts               assignmentData.scoringRubric（16 项、满分 100）

本模块只做三件事：
1. 原样给出 16 个维度与分档（不新增、不改分档）；
2. 按席位保存「每项分数 + 理由 + 可选总评」到 JUDGE_FILE；
3. 不计算总分、不排名、不判断胜负——结果仍由课堂讨论得出。

存储默认 server/data/judge.json，可用环境变量 JUDGE_FILE 覆盖。
"""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
JUDGE_FILE = Path(os.environ.get("JUDGE_FILE") or (DATA_DIR / "judge.json"))

RUBRIC_SOURCE = (
    "judge-debate/src/data/mockData.ts · assignmentData.scoringRubric"
    "（ScoringCriterion：name / maxScore / levels）"
)

# 逐项照抄 ScoringRubric，只加了中文标签便于课堂使用；分档分值一字未改。
CRITERIA: list[dict] = [
    {"name": "Key Definitions", "label_zh": "关键定义", "max_score": 6, "levels": [
        {"score": 6, "description": "all (4/4) key terms defined within the first 90 s."},
        {"score": 4, "description": "at least (3/4) key terms defined."},
        {"score": 2, "description": "at least (2/4) key terms defined."},
        {"score": 0, "description": "1/4 or no definitions"},
    ]},
    {"name": "Problem Identification", "label_zh": "问题识别", "max_score": 8, "levels": [
        {"score": 8, "description": "Harm verb + numeric scale + timeframe/actor present."},
        {"score": 6, "description": "Harm verb + numeric scale."},
        {"score": 4, "description": "Harm verb only."},
        {"score": 2, "description": "Generic negative statement."},
        {"score": 0, "description": "No problem statement."},
    ]},
    {"name": "Burden Statement", "label_zh": "论证责任", "max_score": 6, "levels": [
        {"score": 6, "description": "Sentence states debating side AND explicit success test."},
        {"score": 4, "description": "Mentions burden but missing side OR test."},
        {"score": 2, "description": "Vague burden reference."},
        {"score": 0, "description": "Absent."},
    ]},
    {"name": "Claim Clarity", "label_zh": "主张清晰度", "max_score": 8, "levels": [
        {"score": 8, "description": "3+ Clear claims made"},
        {"score": 6, "description": "2 Clear claims made"},
        {"score": 4, "description": "1 Clear claim made"},
        {"score": 2, "description": "n/a"},
        {"score": 0, "description": "No clear claims."},
    ]},
    {"name": "Reasoning Coherence", "label_zh": "推理连贯", "max_score": 8, "levels": [
        {"score": 8, "description": "Each argument has ≥2 causal links (because/therefore etc.)."},
        {"score": 6, "description": "Each argument has 1 causal link."},
        {"score": 4, "description": "Causal link present in ≥50% arguments."},
        {"score": 2, "description": "Few causal links, some fallacies."},
        {"score": 0, "description": "No reasoning."},
    ]},
    {"name": "Impact Articulation", "label_zh": "影响陈述", "max_score": 8, "levels": [
        {"score": 8, "description": "All 3 arguments end with explicit impact containing scale or probability."},
        {"score": 6, "description": "2 arguments end with explicit impacting containing scale or probability"},
        {"score": 4, "description": "1 arguments end with explicit impacting containing scale or probability"},
        {"score": 2, "description": "Impact sentences which are vague with no scale or probability"},
        {"score": 0, "description": "No impacts."},
    ]},
    {"name": "Evidence Quantity", "label_zh": "证据数量", "max_score": 4, "levels": [
        {"score": 4, "description": "5 evidence items total (ideal)."},
        {"score": 3, "description": "3 - 4 evidence items."},
        {"score": 2, "description": "2 evidence items."},
        {"score": 1, "description": "1 evidence item."},
        {"score": 0, "description": "0 evidence items."},
    ]},
    {"name": "Evidence Quality", "label_zh": "证据质量", "max_score": 4, "levels": [
        {"score": 4, "description": "≥ 4 items (≥80%) peer-reviewed/official."},
        {"score": 3, "description": "3 high-quality items."},
        {"score": 2, "description": "2 high-quality items."},
        {"score": 1, "description": "1 high-quality item."},
        {"score": 0, "description": "No credible sources."},
    ]},
    {"name": "Evidence Integration", "label_zh": "证据整合", "max_score": 4, "levels": [
        {"score": 4, "description": "Connector present with evidence in ≥ 4 items."},
        {"score": 3, "description": "Connector in 3 items."},
        {"score": 2, "description": "Connector in 2 items."},
        {"score": 1, "description": "Connector in 1 item."},
        {"score": 0, "description": "No evidence-claim linkage."},
    ]},
    {"name": "Introduction", "label_zh": "开场", "max_score": 4, "levels": [
        {"score": 4, "description": "Hook + Thesis + Roadmap within 45 words."},
        {"score": 3, "description": "Any two elements present."},
        {"score": 2, "description": "Only Thesis present."},
        {"score": 1, "description": "Hook only."},
        {"score": 0, "description": "No introduction."},
    ]},
    {"name": "Signposting", "label_zh": "路标", "max_score": 4, "levels": [
        {"score": 4, "description": "Transitions before every new major section."},
        {"score": 3, "description": "Transitions before ≥75% sections."},
        {"score": 2, "description": "Transitions before ≥50% sections."},
        {"score": 1, "description": "Few transitions (<50%)."},
        {"score": 0, "description": "None."},
    ]},
    {"name": "Numbering", "label_zh": "编号", "max_score": 4, "levels": [
        {"score": 4, "description": "Ordinal markers for each argument."},
        {"score": 3, "description": "Ordinals on ≥75% arguments."},
        {"score": 2, "description": "Ordinals on ≥50% arguments."},
        {"score": 1, "description": "Rare ordinals (<50%)."},
        {"score": 0, "description": "No ordinals."},
    ]},
    {"name": "Conclusion", "label_zh": "结论", "max_score": 4, "levels": [
        {"score": 4, "description": "≤3 sentences, restates each argument & call to action."},
        {"score": 3, "description": "Restates arguments but no CTA."},
        {"score": 2, "description": "Summary without argument restate."},
        {"score": 1, "description": "Generic ending."},
        {"score": 0, "description": "No conclusion."},
    ]},
    {"name": "CREI Compliance", "label_zh": "CREI 结构", "max_score": 12, "levels": [
        {"score": 12, "description": "3+ arguments follow CREI order in the exact sequence."},
        {"score": 9, "description": "2 arguments follow CREI order in the exact sequence."},
        {"score": 6, "description": "1 arguments follow CREI order in the exact sequence."},
        {"score": 3, "description": "1* arguments have CREI elements but not in sequence."},
        {"score": 0, "description": "No CREI structure."},
    ]},
    {"name": "Role Fulfilment", "label_zh": "角色完成", "max_score": 8, "levels": [
        {"score": 8, "description": "Presents 2-4 arguments: no rebuttal language."},
        {"score": 6, "description": "2-4 args: ≤1 brief rebuttal."},
        {"score": 4, "description": "1 argument."},
        {"score": 2, "description": ">4 arguments or multiple rebuttals."},
        {"score": 0, "description": "0 arguments."},
    ]},
    {"name": "Time Compliance", "label_zh": "时间控制", "max_score": 8, "levels": [
        {"score": 8, "description": "3:11-4:10."},
        {"score": 6, "description": "2:11-3:10."},
        {"score": 4, "description": "1:11-2:10."},
        {"score": 2, "description": "0:50-1:10."},
        {"score": 0, "description": "outside these bands."},
    ]},
]

CRITERIA_BY_NAME = {c["name"]: c for c in CRITERIA}
MAX_REASON = 4000

_LOCK = threading.Lock()


class JudgeError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def rubric_payload() -> dict:
    return {"source": RUBRIC_SOURCE, "criteria": CRITERIA}


# ---------------------------------------------------------------- 存储

def _read() -> dict:
    if not JUDGE_FILE.exists():
        return {}
    try:
        doc = json.loads(JUDGE_FILE.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise JudgeError(f"评分文件损坏：{JUDGE_FILE}：{exc}", 500) from exc
    return doc if isinstance(doc, dict) else {}


def _write(doc: dict) -> None:
    JUDGE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = JUDGE_FILE.with_name(JUDGE_FILE.name + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, JUDGE_FILE)


def _clean(text, limit: int = MAX_REASON) -> str:
    return str(text or "").strip()[:limit]


def _check_scores(scores) -> dict[str, int]:
    if scores is None:
        return {}
    if not isinstance(scores, dict):
        raise JudgeError("scores 必须是 {维度: 分数}")
    clean: dict[str, int] = {}
    for name, raw in scores.items():
        criterion = CRITERIA_BY_NAME.get(str(name))
        if criterion is None:
            raise JudgeError(f"未知评分维度：{name}")
        if isinstance(raw, bool) or not isinstance(raw, int):
            try:
                raw = int(raw)
            except (TypeError, ValueError) as exc:
                raise JudgeError(f"{name} 的分数必须是整数") from exc
        allowed = {lv["score"] for lv in criterion["levels"]}
        if raw not in allowed:
            raise JudgeError(
                f"{name} 只能取 {sorted(allowed, reverse=True)}，收到 {raw}"
            )
        clean[criterion["name"]] = raw
    return clean


def state(motion: str = "", seats: list[str] | None = None) -> dict:
    with _LOCK:
        doc = _read()
    raw_entries = doc.get("entries") or {}
    if not isinstance(raw_entries, dict):
        raw_entries = {}
    # 只回当前辩题的评分：换一场辩论不会把上一场的分数带进来。
    entries = {
        seat: entry for seat, entry in raw_entries.items()
        if isinstance(entry, dict) and motion and entry.get("motion") == motion
    }
    saved_motion = str(doc.get("motion") or "")
    return {
        "rubric": rubric_payload(),
        "seats": list(seats or []),
        "entries": entries,
        "motion": motion,
        "saved_motion": saved_motion,
        "motion_mismatch": bool(saved_motion and motion and saved_motion != motion),
        "updated_at": doc.get("updated_at"),
        "note": "只收集分数与理由；不计算总分、不排名、不判断胜负。",
    }


def save_seat(seat: str, scores: dict, reason: str = "", comment: str = "",
              motion: str = "") -> dict:
    seat = str(seat or "").strip()
    if not seat:
        raise JudgeError("席位不能为空")
    if len(seat) > 40:
        raise JudgeError("席位名太长")
    clean_scores = _check_scores(scores)
    reason = _clean(reason)
    comment = _clean(comment)
    if not clean_scores and not reason:
        raise JudgeError("至少给一项分数或写一段理由")

    now = time.time()
    with _LOCK:
        doc = _read()
        entries = doc.get("entries")
        if not isinstance(entries, dict):
            entries = {}
        entry = {
            "seat": seat,
            "scores": clean_scores,
            "reason": reason,
            "comment": comment,
            "motion": motion or "",
            "updated_at": round(now, 3),
        }
        entries[seat] = entry
        doc = {
            "rubric_source": RUBRIC_SOURCE,
            "motion": motion or doc.get("motion") or "",
            "updated_at": round(now, 3),
            "entries": entries,
        }
        _write(doc)
    return {"ok": True, "seat": seat, "entry": entry, "updated_at": doc["updated_at"]}

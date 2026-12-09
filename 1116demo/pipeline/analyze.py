"""分析管线编排：一段发言 → 结构化论证分析 + 中文反馈。

契约见 ../../ARCHITECTURE.md §2。

fast-v1 只跑 6 次 LLM：
    S1 抽组件 → S4 定主结论 → S5 找前提 → S8 隐式前提 → 角色标注 → 中文反馈
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from . import llm
from .am12 import prompts as am

PROMPT_DIR = Path(__file__).parent / "prompts"

STANCES = {
    "OG1": "支持（正方一辩·首相）",
    "OG2": "支持（正方二辩·副首相）",
    "OO1": "反对（反方一辩·反对党领袖）",
    "OO2": "反对（反方二辩·副领袖）",
    "CG1": "支持（下院正方一辩·政府议员）",
    "CG2": "支持（下院正方二辩·政府党鞭）",
    "CO1": "反对（下院反方一辩·反对党议员）",
    "CO2": "反对（下院反方二辩·反对党党鞭）",
    "OG": "支持",
    "OO": "反对",
    "CG": "支持（下院）",
    "CO": "反对（下院）",
    "JUDGE": "评委",
}

Progress = Callable[[str, str], None]


# ---------------------------------------------------------------- 工具

def _noop(step: str, msg: str) -> None:  # pragma: no cover
    pass


def _prompt(name: str, **values: Any) -> str:
    text = (PROMPT_DIR / name).read_text(encoding="utf-8")
    for key, val in values.items():
        if not isinstance(val, str):
            val = json.dumps(val, ensure_ascii=False, indent=2)
        text = text.replace("{" + key + "}", val)
    return text


def _as_list(obj: Any, *keys: str) -> list:
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for key in keys + (
            "components", "arguments", "items", "result", "data",
            "relations", "premises", "implicit_premises",
        ):
            val = obj.get(key)
            if isinstance(val, list):
                return val
        # DeepSeek 在 json_mode 下会自己挑键名（实测是 "arguments"），
        # 所以兜底：唯一一个 list 值就用它
        lists = [v for v in obj.values() if isinstance(v, list)]
        if len(lists) == 1:
            return lists[0]
        for val in obj.values():
            if isinstance(val, dict):
                inner = [v for v in val.values() if isinstance(v, list)]
                if len(inner) == 1:
                    return inner[0]
    return []


def _unwrap(obj: Any, *keys: str) -> dict:
    """LLM 有时会把结果包一层：{"feedback": {...}} / {"argument_roles": {...}}。"""
    if not isinstance(obj, dict):
        return {}
    for key in keys:
        if isinstance(obj.get(key), dict):
            return obj[key]
    return obj


def _as_dict(obj: Any, *keys: str) -> dict:
    return _unwrap(obj, *keys)



def _conclusion_id(obj: Any) -> int | None:
    d = _as_dict(obj, "main_conclusion", "conclusion")
    for key in ("main_conclusion_id", "conclusion_id", "target_id", "id"):
        val = d.get(key)
        if isinstance(val, (int, float)):
            return int(val)
        if isinstance(val, str) and val.strip().isdigit():
            return int(val)
    return None


def _strip_ids(comps: list) -> list:
    """只保留前端需要的字段，避免 token 浪费。"""
    out = []
    for c in comps:
        if not isinstance(c, dict):
            continue
        out.append({
            "id": c.get("id"),
            "text": (c.get("text") or "")[:400],
            "role": c.get("role", ""),
            "explicit": c.get("explicit", True),
        })
    return out


def _norm_relation(rel: Any) -> dict | None:
    if not isinstance(rel, dict):
        return None
    source = rel.get("source", rel.get("from", rel.get("premise_id", rel.get("id"))))
    target = rel.get("target", rel.get("to", rel.get("conclusion_id")))
    if source is None or target is None:
        return None
    return {
        "source": int(source) if str(source).isdigit() else source,
        "target": int(target) if str(target).isdigit() else target,
        "relation": rel.get("relation", "support"),
    }


# ---------------------------------------------------------------- 主流程

def analyze_speech(
    text: str,
    role: str,
    motion: str,
    *,
    progress: Progress | None = None,
    model: str | None = None,
) -> dict:
    text = (text or "").strip()
    role = (role or "SPEAKER").upper()
    if len(text.split()) < 20:
        raise ValueError("发言太短（<20 词），无法做论证分析")

    p = progress or _noop
    t0 = time.time()
    stance = STANCES.get(role, "未知持方")

    # S1 抽组件
    p("s1", "抽取论证组件…")
    s1 = llm.chat_json(
        am.step1_extract_components(text)
        + '\n\n输出必须是 JSON 对象，格式：{"arguments": [ ... ]}，不要直接输出数组。',
        model=model,
        max_tokens=2500,
    )
    components = _strip_ids(_as_list(s1))
    if not components:
        raise llm.LLMError("S1 未抽到任何论证组件")
    comps_json = json.dumps(components, ensure_ascii=False, indent=2)

    # S4 主结论
    p("s4", "识别主结论…")
    s4 = llm.chat_json(
        am.step4_identify_conclusion(comps_json)
        + '\n\n输出必须是 JSON 对象，格式：{"main_conclusion_id": <组件id>, "justification": "..."}。',
        model=model,
        max_tokens=800,
    )
    target = _conclusion_id(s4)
    if target is None:
        # 退化：拿第一个 major_claim，否则拿 id 最小的
        major = next((c for c in components if c.get("role") == "major_claim"), None)
        target = major["id"] if major else components[0]["id"]

    # S5 前提关系（递归 BFS 的第一层；fast 模式只展开一层）
    p("s5", "识别直接前提…")
    target_text = next((c["text"] for c in components if c["id"] == target), "")
    s5 = llm.chat_json(
        am.step5_identify_premises(comps_json, target, target_text)
        + '\n\n输出必须是 JSON 对象，格式：{"relations": [{"source": id, "target": id, "relation": "support"|"attack"}]}。',
        model=model,
        max_tokens=1500,
    )
    relations = [r for r in (_norm_relation(x) for x in _as_list(s5)) if r]
    relations_json = json.dumps(relations, ensure_ascii=False, indent=2)

    # S8 隐式前提
    p("s8", "寻找隐性假设…")
    s8 = llm.chat_json(
        am.step8_find_implicit_premises(text, target, target_text, relations_json)
        + '\n\n输出必须是 JSON 对象，格式：{"implicit_premises": [{"text": "...", "supports": id, "why_needed": "..."}]}。',
        model=model,
        max_tokens=1500,
    )
    implicit = _as_list(s8, "implicit_premises", "implicit")
    implicit_norm = []
    for item in implicit:
        if isinstance(item, str):
            implicit_norm.append({"text": item, "supports": target, "why_needed": ""})
        elif isinstance(item, dict):
            implicit_norm.append({
                "text": item.get("text") or item.get("premise") or "",
                "supports": item.get("supports") or item.get("premise_id") or target,
                "why_needed": item.get("why_needed") or item.get("justification") or "",
            })

    # 角色标注
    p("roles", "标注论点角色…")
    roles_raw = llm.chat_json(
        _prompt(
            "role_tagging.md",
            motion=motion,
            role=role,
            original_text=text,
            components_json=components,
            relations_json=relations,
            conclusion_json=s4,
        ),
        model=model,
        max_tokens=2600,
    )
    roles_raw = _unwrap(roles_raw, "argument_roles", "roles", "result")
    argument_roles = {
        "position": _as_dict(roles_raw.get("position", {})),
        "claim": _as_list(roles_raw.get("claims", [])),
        "mechanism": _as_list(roles_raw.get("mechanisms", [])),
        "impact": _as_list(roles_raw.get("impacts", [])),
        "chains": _as_list(roles_raw.get("chains", [])),
        "structural_notes": _as_list(roles_raw.get("structural_notes", [])),
    }

    # 中文反馈
    p("feedback", "生成个人反馈…")
    fb = llm.chat_json(
        _prompt(
            "feedback.md",
            motion=motion,
            role=role,
            stance=stance,
            transcript=text,
            analysis_json={
                "conclusion": s4,
                "relations": relations,
                "implicit_premises": implicit_norm,
                "argument_roles": argument_roles,
            },
        ),
        model=model,
        max_tokens=2000,
    )
    fb = _unwrap(fb, "feedback", "result")

    feedback = {
        "one_liner": fb.get("one_liner", ""),
        "stance_check": fb.get("stance_check", ""),
        "strengths": _as_list(fb.get("strengths", [])),
        "gaps": _as_list(fb.get("gaps", [])),
        "suggestions": _as_list(fb.get("suggestions", [])),
        "next_time": fb.get("next_time", ""),
    }

    elapsed = round(time.time() - t0, 1)
    p("done", f"完成（{elapsed}s）")

    return {
        "role": role,
        "stance": stance,
        "motion": motion,
        "stats": {
            "words": len(text.split()),
            "components": len(components),
            "relations": len(relations),
            "implicit": len(implicit_norm),
            "elapsed_sec": elapsed,
        },
        "components": components,
        "conclusion": s4,
        "relations": relations,
        "implicit_premises": implicit_norm,
        "argument_roles": argument_roles,
        "feedback": feedback,
        "raw_steps": {"s1": s1, "s4": s4, "s5": s5, "s8": s8, "roles": roles_raw},
        "meta": {"model": model or llm.DEFAULT_MODEL, "elapsed_sec": elapsed, "pipeline": "fast-v1"},
    }

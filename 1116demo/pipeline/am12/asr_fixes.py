"""明显的 ASR 转写错误修正。

原则：只改高置信度的、会直接误导论证分析的错误；不做润色，不改写观点。
每条修正在结果 meta.asr_corrections 里留痕（from / to / count）。

要加新规则，直接往 FIXES 里加；pattern 是正则，按顺序应用。
"""

from __future__ import annotations

import re
from typing import Any

FIXES: list[dict[str, str]] = [
    {
        "pattern": r"\bour Cuban history\b",
        "replace": "our human history",
        "note": "ASR 把 human 听成 Cuban",
    },
    {
        "pattern": r"\bMacavellian\b",
        "replace": "Machiavellian",
        "note": "拼写还原",
    },
    {
        "pattern": r"\bC\.G\.\b",
        "replace": "CG",
        "note": "席位缩写归一",
    },
]


def clean_text(text: str) -> tuple[str, list[dict[str, Any]]]:
    """返回 (修正后的文本, 修正记录)。没有命中就原样返回。"""
    cleaned = text or ""
    applied: list[dict[str, Any]] = []
    for rule in FIXES:
        pattern = re.compile(rule["pattern"], re.IGNORECASE)
        matches = len(pattern.findall(cleaned))
        if not matches:
            continue
        cleaned = pattern.sub(rule["replace"], cleaned)
        applied.append(
            {
                "from": rule["pattern"],
                "to": rule["replace"],
                "count": matches,
                "note": rule.get("note", ""),
            }
        )
    return cleaned, applied

"""am12 —— 12 步论证挖掘管线（B 线）。

对外只暴露：

    from pipeline.am12 import analyze_speech
    analyze_speech(text, role, side, speech_type, motion) -> dict

旧入口 `pipeline.analyze_speech`（fast-v1）保留给 A 线，不受这里影响。
"""

from .schema import STEP_KEYS, empty_result, is_acyclic, validate_result
from .runner import analyze_speech

__all__ = [
    "analyze_speech",
    "empty_result",
    "validate_result",
    "is_acyclic",
    "STEP_KEYS",
]

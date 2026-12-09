"""分析管线：文本 → 论证结构 → 个人反馈。

对服务器线只暴露一个函数：
    from pipeline import analyze_speech

两条入口并存：
    pipeline.analyze_speech        fast-v1（旧，A 线正在用）
    pipeline.am12.analyze_speech   am12（12 步，B 线新契约）
"""

from .analyze import analyze_speech, STANCES  # noqa: F401
from .am12 import analyze_speech as analyze_speech_am12  # noqa: F401

__all__ = ["analyze_speech", "analyze_speech_am12", "STANCES"]

"""Public façade for LTP-based discourse and transitivity analysis."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from .models import Utterance

AnalysisFunction = Callable[
    [list[dict[str, str]], list[str] | None], list[dict[str, Any]]
]


class LTPDiscourseAnalyzer:
    """Analyze utterances with the project's existing LTP pipeline.

    The heavy LTP dependency is imported lazily, so callers can import this
    package and use the graph feature without installing the NLP model stack.
    """

    def __init__(
        self,
        custom_words: Sequence[str] | None = None,
        analysis_function: AnalysisFunction | None = None,
    ) -> None:
        self.custom_words = list(custom_words or [])
        self._analysis_function = analysis_function

    def analyze(self, utterances: Sequence[Utterance]) -> list[dict[str, Any]]:
        """Return sentence-level LTP SDP and transitivity results."""
        if not utterances:
            return []
        if any(not utterance.text.strip() for utterance in utterances):
            raise ValueError("Utterance text must not be empty")

        payload = [
            {"speaker": utterance.speaker, "text": utterance.text}
            for utterance in utterances
        ]
        analyzer = self._analysis_function or self._load_default_analyzer()
        return analyzer(payload, self.custom_words or None)

    @staticmethod
    def _load_default_analyzer() -> AnalysisFunction:
        try:
            from unified_transitivity_pipeline import analyze_transitivity
        except ImportError as exc:
            raise RuntimeError(
                "LTP analysis dependencies are unavailable. "
                "Install backend/requirements.txt before running this feature."
            ) from exc
        return analyze_transitivity

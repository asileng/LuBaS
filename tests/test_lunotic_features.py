"""Tests for the stable two-feature façade."""

from __future__ import annotations

from typing import Any

import pytest

from lunotic_features.debate_graph import (  # pyright: ignore[reportMissingImports]
    InteractiveDebateGraphBuilder,
)
from lunotic_features.discourse import (  # pyright: ignore[reportMissingImports]
    LTPDiscourseAnalyzer,
)
from lunotic_features.models import Speech, Utterance


def test_ltp_facade_passes_normalized_payload() -> None:
    received: dict[str, Any] = {}

    def fake_analyzer(
        utterances: list[dict[str, str]], custom_words: list[str] | None
    ) -> list[dict[str, Any]]:
        received["utterances"] = utterances
        received["custom_words"] = custom_words
        return [{"process_types": ["material"]}]

    analyzer = LTPDiscourseAnalyzer(["LUNOTIC"], fake_analyzer)
    result = analyzer.analyze([Utterance("Affirmative", "支持该议题。")])

    assert result == [{"process_types": ["material"]}]
    assert received == {
        "utterances": [{"speaker": "Affirmative", "text": "支持该议题。"}],
        "custom_words": ["LUNOTIC"],
    }


def test_ltp_facade_rejects_empty_text() -> None:
    analyzer = LTPDiscourseAnalyzer(analysis_function=lambda *_: [])

    with pytest.raises(ValueError, match="must not be empty"):
        analyzer.analyze([Utterance("Speaker", "  ")])


def test_graph_builder_separates_support_and_attack() -> None:
    speeches = [
        Speech("S1", "Affirmative", "AI improves learning.", topic="AI in school"),
        Speech("S2", "Negative", "AI harms learning."),
    ]
    extraction = {
        "propositions": [
            {"id": "P1", "text": "AI improves learning"},
            {"id": "P2", "text": "AI does not improve learning"},
        ],
        "relations": [
            {"speech_id": "S1", "proposition_id": "P1"},
            {"speech_id": "S2", "proposition_id": "P2"},
        ],
        "opposite_pairs": [["P1", "P2"]],
    }

    payload = InteractiveDebateGraphBuilder().build(speeches, extraction).to_dict()

    assert payload["topic"] == "AI in school"
    assert {edge["type"] for edge in payload["edges"]} == {"support", "attack"}
    proposition = next(
        node for node in payload["nodes"] if node["type"] == "proposition"
    )
    assert proposition["id"] == "P1"
    assert proposition["merged_from"] == ["P2"]


def test_graph_builder_rejects_unknown_speech() -> None:
    extraction = {
        "propositions": [{"id": "P1", "text": "Claim"}],
        "relations": [{"speech_id": "missing", "proposition_id": "P1"}],
    }

    with pytest.raises(ValueError, match="Unknown speech ID"):
        InteractiveDebateGraphBuilder().build([], extraction)

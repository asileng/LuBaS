"""Builder for the interactive debate-clash graph feature."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .models import DebateGraph, GraphEdge, Proposition, Speech


class InteractiveDebateGraphBuilder:
    """Build a support/attack graph from speeches and extracted propositions.

    Proposition extraction remains a separate concern and may be supplied by
    an LLM, a rules engine, or manually authored JSON. This class owns only the
    deterministic graph-building boundary.
    """

    def build(
        self,
        speeches: Sequence[Speech],
        extraction: dict[str, Any],
        topic: str | None = None,
    ) -> DebateGraph:
        """Build a graph compatible with the existing argument-graph renderer."""
        speech_map = {speech.id: speech for speech in speeches}
        if len(speech_map) != len(speeches):
            raise ValueError("Speech IDs must be unique")

        propositions = self._proposition_map(extraction)
        relations = extraction.get("relations", [])
        opposite_map = self._opposite_map(extraction)
        graph = DebateGraph(
            topic=topic
            or next((speech.topic for speech in speeches if speech.topic), ""),
            speeches=speech_map,
        )
        canonical_ids: dict[str, str] = {}

        for relation in relations:
            speech_id = str(relation["speech_id"])
            proposition_id = str(relation["proposition_id"])
            if speech_id not in speech_map:
                raise ValueError(f"Unknown speech ID: {speech_id}")
            if proposition_id not in propositions:
                raise ValueError(f"Unknown proposition ID: {proposition_id}")

            target_id = canonical_ids.get(proposition_id)
            relation_type = "support"
            if target_id is None:
                opposite_id = opposite_map.get(proposition_id)
                target_id = canonical_ids.get(opposite_id) if opposite_id else None
                if target_id is not None:
                    relation_type = "attack"
                    graph.propositions[target_id].merged_from.append(proposition_id)
                    canonical_ids[proposition_id] = target_id
                else:
                    target_id = proposition_id
                    graph.propositions[target_id] = Proposition(
                        id=target_id,
                        text=propositions[target_id],
                        first_speaker=speech_map[speech_id].speaker,
                    )
                    canonical_ids[target_id] = target_id

            graph.add_edge(
                GraphEdge(
                    source=speech_id,
                    target=target_id,
                    relation=relation_type,
                )
            )

        return graph

    @staticmethod
    def _proposition_map(extraction: dict[str, Any]) -> dict[str, str]:
        propositions = extraction.get("propositions")
        if not isinstance(propositions, list):
            raise ValueError("extraction.propositions must be a list")
        return {
            str(item["id"]): str(item["text"])
            for item in propositions
            if "id" in item and "text" in item
        }

    @staticmethod
    def _opposite_map(extraction: dict[str, Any]) -> dict[str, str]:
        result: dict[str, str] = {}
        for pair in extraction.get("opposite_pairs", []):
            if isinstance(pair, list) and len(pair) == 2:
                left, right = str(pair[0]), str(pair[1])
                result[left] = right
                result[right] = left
        return result

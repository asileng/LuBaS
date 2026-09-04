"""Shared input and output models for LUNOTIC's two core features."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class Utterance:
    """A single speaker utterance submitted for discourse analysis."""

    speaker: str
    text: str
    utterance_id: str | None = None


@dataclass(frozen=True)
class Speech:
    """A time-ordered debate speech used to build an interaction graph."""

    id: str
    speaker: str
    content: str
    time: str = ""
    topic: str = ""


@dataclass
class Proposition:
    """A normalized proposition mentioned by one or more speeches."""

    id: str
    text: str
    first_speaker: str
    merged_from: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class GraphEdge:
    """A support or attack relation from a speech to a proposition."""

    source: str
    target: str
    relation: Literal["support", "attack"]


@dataclass
class DebateGraph:
    """Serializable debate-interaction graph."""

    topic: str
    speeches: dict[str, Speech] = field(default_factory=dict)
    propositions: dict[str, Proposition] = field(default_factory=dict)
    edges: list[GraphEdge] = field(default_factory=list)

    def add_edge(self, edge: GraphEdge) -> None:
        """Add an edge unless the same relation already exists."""
        if edge not in self.edges:
            self.edges.append(edge)

    def to_dict(self) -> dict[str, Any]:
        """Return the frontend-friendly node/edge representation."""
        nodes: list[dict[str, Any]] = [
            {
                "id": speech.id,
                "type": "speech",
                "speaker": speech.speaker,
                "time": speech.time,
                "content": speech.content,
            }
            for speech in self.speeches.values()
        ]
        nodes.extend(
            {
                "id": proposition.id,
                "type": "proposition",
                "text": proposition.text,
                "first_speaker": proposition.first_speaker,
                "merged_from": proposition.merged_from,
            }
            for proposition in self.propositions.values()
        )
        return {
            "topic": self.topic,
            "nodes": nodes,
            "edges": [
                {
                    "source": edge.source,
                    "target": edge.target,
                    "type": edge.relation,
                }
                for edge in self.edges
            ],
        }

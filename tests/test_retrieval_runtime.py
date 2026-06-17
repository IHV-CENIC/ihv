"""Regression tests for the MCP retrieval runtime."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ihv.retrieval_runtime import RetrievalRuntime, RetrievalRuntimeConfig


class FakeVector(list[float]):
    """Small vector object matching the embedder ``tolist`` contract."""

    def tolist(self) -> list[float]:
        """Return a plain vector list."""
        return list(self)


class FakeEmbedder:
    """Embed text into a stable dummy vector."""

    def embed(self, texts: list[str]) -> list[FakeVector]:
        """Return one dummy vector per input text."""
        return [FakeVector([1.0, 0.0]) for _ in texts]


@dataclass
class FakePoint:
    """Minimal Qdrant point shape consumed by retrieval search."""

    id: str
    payload: dict[str, Any]
    score: float


@dataclass
class FakeQueryResponse:
    """Minimal Qdrant query response shape consumed by retrieval search."""

    points: list[FakePoint]


class RecordingQdrant:
    """Record query calls and return a fixed response."""

    def __init__(self, response: FakeQueryResponse | None = None) -> None:
        self.response = response or FakeQueryResponse(points=[])
        self.query_calls: list[dict[str, Any]] = []

    def query_points(self, **kwargs: Any) -> FakeQueryResponse:
        """Record one vector search request."""
        self.query_calls.append(kwargs)
        return self.response


class FailingQdrant(RecordingQdrant):
    """Qdrant fake that fails every vector search request."""

    def query_points(self, **kwargs: Any) -> FakeQueryResponse:
        """Record the request before raising the configured failure."""
        self.query_calls.append(kwargs)
        raise RuntimeError("query failed")


def build_runtime(qdrant: RecordingQdrant) -> RetrievalRuntime:
    """Build a runtime that avoids BM25 side effects for focused vector tests."""
    return RetrievalRuntime(
        qdrant=qdrant,
        embedder=FakeEmbedder(),
        config=RetrievalRuntimeConfig(collection="test_chunks", hybrid_enabled=False),
    )


def test_search_uses_child_filter_without_unfiltered_retry() -> None:
    """Query Qdrant once with the configured child filter."""
    qdrant = RecordingQdrant(
        FakeQueryResponse(
            points=[
                FakePoint(
                    id="chunk-1",
                    payload={
                        "title": "Sensor Notes",
                        "source_path": "docs/sensors.md",
                        "text": "soil sensor notes",
                    },
                    score=0.8,
                )
            ]
        )
    )

    results = build_runtime(qdrant).search_results("soil", top_k=3)

    assert results == [{"id": "chunk-1", "title": "Sensor Notes", "url": "docs/sensors.md"}]
    assert len(qdrant.query_calls) == 1
    assert qdrant.query_calls[0]["collection_name"] == "test_chunks"
    assert qdrant.query_calls[0]["limit"] == 3
    assert qdrant.query_calls[0]["with_payload"] is True
    assert qdrant.query_calls[0]["query_filter"] is not None


def test_search_failure_returns_empty_results_without_unfiltered_retry() -> None:
    """A filtered query failure should not trigger a broader unfiltered search."""
    qdrant = FailingQdrant()

    assert build_runtime(qdrant).search_results("soil", top_k=3) == []
    assert len(qdrant.query_calls) == 1
    assert qdrant.query_calls[0]["query_filter"] is not None

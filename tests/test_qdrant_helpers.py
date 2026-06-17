"""Regression tests for shared Qdrant client/upsert request objects."""

from __future__ import annotations

from types import SimpleNamespace

from ihv import qdrant_helpers


class FakeVector:
    """Minimal vector object matching the embedder output contract."""

    def __init__(self, values: list[float]) -> None:
        self.values = values

    def tolist(self) -> list[float]:
        """Return vector values in the shape expected by Qdrant payloads."""
        return self.values


class FakeEmbedder:
    """Embedding fake that records each text batch."""

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[FakeVector]:
        """Return deterministic vectors for one requested text batch."""
        self.batches.append(texts)
        return [FakeVector([float(index), 1.0]) for index, _ in enumerate(texts, start=1)]


class FakeClient:
    """Qdrant client fake that records upsert calls."""

    def __init__(self) -> None:
        self.upserts: list[dict[str, object]] = []

    def upsert(self, *, collection_name: str, points: list[object]) -> None:
        """Record one Qdrant upsert call."""
        self.upserts.append(
            {
                "collection_name": collection_name,
                "points": points,
            }
        )


def test_qdrant_embedded_upsert_request_batches_and_deletes_doc_points(
    monkeypatch,
) -> None:
    """Embed and upsert chunk batches from one typed Qdrant request object."""
    client = FakeClient()
    embedder = FakeEmbedder()
    chunks = [
        SimpleNamespace(chunk_id="chunk-1", text="alpha"),
        SimpleNamespace(chunk_id="chunk-2", text="beta"),
    ]
    calls: dict[str, object] = {}

    def ensure_collection(client_arg, *, collection: str, vector_size: int) -> None:
        calls["ensure"] = (client_arg, collection, vector_size)

    def delete_doc_points(client_arg, *, collection: str, doc_id: str) -> None:
        calls["delete"] = (client_arg, collection, doc_id)

    monkeypatch.setattr(qdrant_helpers, "ensure_collection", ensure_collection)
    monkeypatch.setattr(qdrant_helpers, "delete_doc_points", delete_doc_points)

    state = qdrant_helpers.upsert_embedded_chunks(
        qdrant_helpers.QdrantEmbeddedUpsertRequest(
            client=client,
            collection="docs",
            chunks=chunks,
            embedder=embedder,
            batch_size=2,
            build_payload=lambda chunk: {"text": chunk.text},
            doc_id="doc-1",
        )
    )

    assert state == qdrant_helpers.QdrantUpsertState(
        collection_ready=True,
        vector_size=2,
    )
    assert embedder.batches == [["alpha", "beta"]]
    assert calls["ensure"] == (client, "docs", 2)
    assert calls["delete"] == (client, "docs", "doc-1")
    assert len(client.upserts) == 1
    assert client.upserts[0]["collection_name"] == "docs"
    points = client.upserts[0]["points"]
    assert [point.id for point in points] == ["chunk-1", "chunk-2"]
    assert [point.payload for point in points] == [{"text": "alpha"}, {"text": "beta"}]

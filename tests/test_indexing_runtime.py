"""Regression tests for shared MCP indexing runtime helpers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from ihv import (
    indexing_results,
    indexing_runtime,
    indexing_upsert,
    qdrant_embedded_upsert,
)


def test_unprocessed_result_builder_preserves_disposition_state() -> None:
    """Build exact skipped and failed results through one exported owner."""

    assert indexing_results.build_unprocessed_result(
        status="skipped",
        error="No content",
    ) == indexing_results.IndexingPathResult(
        status="skipped",
        doc_id=None,
        chunks=0,
        error="No content",
    )
    assert indexing_results.build_unprocessed_result(
        status="failed",
        error="Unreadable",
        doc_id="doc-1",
        extra_fields={"attempt": 2},
    ) == indexing_results.IndexingPathResult(
        status="failed",
        doc_id="doc-1",
        chunks=0,
        error="Unreadable",
        extra_fields={"attempt": 2},
    )
    assert indexing_results.__all__ == [
        "IndexingPathResult",
        "build_processed_result",
        "build_unprocessed_result",
    ]
    assert not hasattr(indexing_results, "build_skipped_result")
    assert not hasattr(indexing_results, "build_failed_result")


def test_indexing_run_request_drives_context_and_loop(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Run the shared indexing runtime from one typed request object."""
    calls: dict[str, object] = {}
    context = object()
    source_path = tmp_path / "source.md"

    def build_indexing_context(
        request: indexing_runtime.IndexingContextRequest,
    ) -> object:
        calls["context"] = request
        return context

    def run_indexing_loop(request: indexing_runtime.IndexingLoopRequest) -> dict[str, int]:
        calls["loop"] = request
        calls["result"] = request.process_path(
            source_path,
            "docs/source.md",
            "2026-06-17T00:00:00Z",
        )
        return {"processed": 1, "skipped": 0, "failed": 0}

    def process_path(
        process_context: indexing_runtime.IndexingRunContext,
        path: Path,
        source: str,
        mtime_iso: str,
    ) -> indexing_results.IndexingPathResult:
        calls["process"] = (process_context, path, source, mtime_iso)
        return indexing_results.IndexingPathResult(
            status="processed",
            doc_id="doc-1",
            chunks=1,
        )

    monkeypatch.setattr(indexing_runtime, "build_indexing_context", build_indexing_context)
    monkeypatch.setattr(indexing_runtime, "run_indexing_loop", run_indexing_loop)

    result = indexing_runtime.run_indexer(
        indexing_runtime.IndexingRunRequest(
            state_path=tmp_path / "state.json",
            current_config={"schema": 1},
            qdrant_url="http://qdrant",
            collection="docs",
            embedding_model="bge",
            recreate_collection=True,
            paths=[source_path],
            force_reindex=True,
            max_files=3,
            process_path=process_path,
        )
    )

    assert result == {
        "processed": 1,
        "skipped": 0,
        "failed": 0,
        "state_path": str(tmp_path / "state.json"),
        "collection": "docs",
    }
    context_call = calls["context"]
    assert context_call == indexing_runtime.IndexingContextRequest(
        state_path=tmp_path / "state.json",
        current_config={"schema": 1},
        qdrant_url="http://qdrant",
        collection="docs",
        embedding_model="bge",
        recreate_collection=True,
    )

    loop_call = calls["loop"]
    assert isinstance(loop_call, indexing_runtime.IndexingLoopRequest)
    assert loop_call.context is context
    assert list(loop_call.paths) == [source_path]
    assert loop_call.force_reindex is True
    assert loop_call.max_files == 3
    assert calls["process"] == (
        context,
        source_path,
        "docs/source.md",
        "2026-06-17T00:00:00Z",
    )
    assert calls["result"] == indexing_results.IndexingPathResult(
        status="processed",
        doc_id="doc-1",
        chunks=1,
    )


def test_processed_chunk_upsert_request_builds_result_and_upserts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Upsert processed chunks from one typed runtime request object."""
    context = indexing_runtime.IndexingRunContext(
        state_path=tmp_path / "state.json",
        state={},
        docs={},
        config_changed=False,
        embedder=object(),
        embedding_batch_size=8,
        client=object(),
    )
    chunk = SimpleNamespace(doc_id="doc-1", text="index me")
    upsert_state = qdrant_embedded_upsert.QdrantUpsertState()
    calls: dict[str, object] = {}

    def build_payload(payload_chunk) -> dict[str, object]:
        calls["payload_chunk"] = payload_chunk
        return {"doc_id": payload_chunk.doc_id}

    def upsert_embedded_chunks(
        request: qdrant_embedded_upsert.QdrantEmbeddedUpsertRequest,
    ):
        calls["upsert"] = {
            "client": request.client,
            "collection": request.collection,
            "chunks": list(request.chunks),
            "embedder": request.embedder,
            "batch_size": request.batch_size,
            "build_payload": request.build_payload,
            "doc_id": request.doc_id,
            "state": request.state,
            "payload": request.build_payload(chunk),
        }
        return qdrant_embedded_upsert.QdrantUpsertState(
            collection_ready=True,
            vector_size=2,
        )

    monkeypatch.setattr(
        qdrant_embedded_upsert,
        "upsert_embedded_chunks",
        upsert_embedded_chunks,
    )

    result, next_state = indexing_upsert.upsert_processed_chunks(
        indexing_upsert.ProcessedChunkUpsertRequest(
            context=context,
            collection="docs",
            chunks=[chunk],
            build_payload=build_payload,
            extra_fields={"phase": "test"},
            upsert_state=upsert_state,
        )
    )

    assert result == indexing_results.IndexingPathResult(
        status="processed",
        doc_id="doc-1",
        chunks=1,
        extra_fields={"phase": "test"},
    )
    assert next_state == qdrant_embedded_upsert.QdrantUpsertState(
        collection_ready=True,
        vector_size=2,
    )
    assert calls["payload_chunk"] is chunk
    assert calls["upsert"] == {
        "client": context.client,
        "collection": "docs",
        "chunks": [chunk],
        "embedder": context.embedder,
        "batch_size": 8,
        "build_payload": build_payload,
        "doc_id": "doc-1",
        "state": upsert_state,
        "payload": {"doc_id": "doc-1"},
    }

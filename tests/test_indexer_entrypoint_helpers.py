"""Regression tests for shared typed indexer entrypoint helpers."""

from __future__ import annotations

from pathlib import Path

from ihv import indexing_results, indexing_runtime
from ihv.indexer_entrypoint_helpers import (
    TypedIndexerEntrypointRequest,
    run_typed_indexer_entrypoint,
)


def test_typed_indexer_entrypoint_request_drives_discovery_and_runtime(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Pass the shared typed-indexer settings through one request object."""
    source_path = tmp_path / "source.md"
    calls: dict[str, object] = {}

    def discover_paths(root: Path, *, extensions: list[str]) -> list[Path]:
        calls["discover"] = (root, extensions)
        return [source_path]

    def process_path(
        context: indexing_runtime.IndexingRunContext,
        path: Path,
        source: str,
        mtime_iso: str,
    ) -> indexing_results.IndexingPathResult:
        calls["process"] = (context, path, source, mtime_iso)
        return indexing_results.IndexingPathResult(
            status="processed",
            doc_id="doc-1",
            chunks=1,
        )

    def fake_run_indexer(request: indexing_runtime.IndexingRunRequest) -> dict[str, object]:
        calls["run"] = request
        return {"processed": 1, "skipped": 0, "failed": 0}

    monkeypatch.setattr(indexing_runtime, "run_indexer", fake_run_indexer)

    result = run_typed_indexer_entrypoint(
        TypedIndexerEntrypointRequest(
            root_dir=tmp_path,
            extensions=(".md",),
            default_extensions=(".txt",),
            state_path=tmp_path / "state.json",
            qdrant_url="http://qdrant",
            collection="docs",
            embedding_model="bge",
            recreate_collection=True,
            force_reindex=True,
            max_files=3,
            chunk_schema_version=7,
            extra_config_fields={"mode": "test"},
            discover_paths=discover_paths,
            process_path=process_path,
        )
    )

    assert result == {"processed": 1, "skipped": 0, "failed": 0}
    assert calls["discover"] == (tmp_path, [".md"])
    run_call = calls["run"]
    assert isinstance(run_call, indexing_runtime.IndexingRunRequest)
    assert run_call.state_path == tmp_path / "state.json"
    assert run_call.current_config == {
        "chunk_schema_version": 7,
        "embedding_model": "bge",
        "extensions": [".md"],
        "mode": "test",
    }
    assert run_call.qdrant_url == "http://qdrant"
    assert run_call.collection == "docs"
    assert run_call.embedding_model == "bge"
    assert run_call.recreate_collection is True
    assert list(run_call.paths) == [source_path]
    assert run_call.force_reindex is True
    assert run_call.max_files == 3
    assert run_call.process_path is process_path

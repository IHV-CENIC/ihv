"""Regression tests for shared typed indexer entrypoint helpers."""

from __future__ import annotations

from dataclasses import fields
from inspect import signature
from pathlib import Path

from ihv import (
    code_indexer,
    image_indexer,
    indexing_results,
    indexing_runtime,
    paper_indexer,
    video_indexer,
)
from ihv.indexer_entrypoint_helpers import (
    IndexerRunSettings,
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
            run=IndexerRunSettings(
                root_dir=tmp_path,
                state_path=tmp_path / "state.json",
                qdrant_url="http://qdrant",
                collection="docs",
                embedding_model="bge",
                extensions=(".md",),
                max_files=3,
                force_reindex=True,
                recreate_collection=True,
            ),
            default_extensions=(".txt",),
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


def test_artifact_indexers_accept_one_typed_configuration_object() -> None:
    """Protect the consolidated request boundary from long parameter lists returning."""

    assert list(signature(code_indexer.index_code_files).parameters) == ["settings"]
    for indexer in (
        image_indexer.index_images,
        paper_indexer.index_papers,
        video_indexer.index_videos,
    ):
        assert list(signature(indexer).parameters) == ["request"]

    assert [field.name for field in fields(TypedIndexerEntrypointRequest)] == [
        "run",
        "default_extensions",
        "chunk_schema_version",
        "process_path",
        "extra_config_fields",
        "include_extensions_in_config",
        "discover_paths",
    ]


def test_artifact_requests_preserve_shared_run_and_specific_config(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Keep each artifact's persisted config attached to one shared run object."""

    captured: list[TypedIndexerEntrypointRequest] = []

    def capture_request(request: TypedIndexerEntrypointRequest) -> dict[str, object]:
        captured.append(request)
        return {"collection": request.run.collection}

    for module in (code_indexer, image_indexer, paper_indexer, video_indexer):
        monkeypatch.setattr(module, "run_typed_indexer_entrypoint", capture_request)

    run = IndexerRunSettings(
        root_dir=tmp_path,
        state_path=tmp_path / "state.json",
        qdrant_url="http://qdrant",
        collection="artifacts",
        embedding_model="bge",
    )
    assert code_indexer.index_code_files(run) == {"collection": "artifacts"}
    assert image_indexer.index_images(
        image_indexer.ImageIndexRequest(run=run, use_ocr=False, use_caption=True)
    ) == {"collection": "artifacts"}
    assert paper_indexer.index_papers(
        paper_indexer.PaperIndexRequest(
            run=run,
            target_tokens=900,
            overlap_tokens=150,
            parent_target_tokens=1800,
            parent_overlap_tokens=75,
        )
    ) == {"collection": "artifacts"}
    assert video_indexer.index_videos(
        video_indexer.VideoIndexRequest(
            run=run,
            target_tokens=300,
            overlap_tokens=50,
            use_asr=False,
            use_caption=True,
        )
    ) == {"collection": "artifacts"}

    assert all(request.run is run for request in captured)
    assert [
        (
            request.chunk_schema_version,
            request.include_extensions_in_config,
            request.extra_config_fields,
        )
        for request in captured
    ] == [
        (3, True, None),
        (4, True, {"use_ocr": False, "use_caption": True}),
        (
            2,
            False,
            {
                "target_tokens": 900,
                "overlap_tokens": 150,
                "parent_target_tokens": 1800,
                "parent_overlap_tokens": 75,
            },
        ),
        (
            1,
            True,
            {
                "target_tokens": 300,
                "overlap_tokens": 50,
                "use_asr": False,
                "whisper_model": "base",
                "keyframe_mode": "keyframes",
                "keyframe_interval": None,
                "max_keyframes": None,
                "use_ocr": True,
                "use_caption": True,
            },
        ),
    ]

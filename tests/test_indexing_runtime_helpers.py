"""Focused tests for shared indexing runtime helpers."""

from __future__ import annotations

import json
import tempfile
import types
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import cast
from unittest.mock import sentinel

from tests.test_ihv_module_loaders import load_indexing_runtime_source_module


class IndexingRuntimeHelperTests(unittest.TestCase):
    """Exercise the shared indexing runtime orchestration helpers."""

    def test_build_processed_result_and_upsert_processed_chunks_share_path_flow(self) -> None:
        upsert_calls: list[dict[str, object]] = []

        def fake_upsert_embedded_chunks(**kwargs):
            upsert_calls.append(kwargs)
            return sentinel.next_state

        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_result_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                QdrantUpsertState=object,
                upsert_embedded_chunks=fake_upsert_embedded_chunks,
            ),
        )

        context = runtime.IndexingRunContext(
            state_path=Path("state.json"),
            state={"version": 1, "docs": {}},
            docs={},
            config_changed=False,
            embedder=sentinel.embedder,
            embedding_batch_size=3,
            client=sentinel.client,
        )
        chunks = [
            types.SimpleNamespace(doc_id="chunk-doc", text="alpha"),
            types.SimpleNamespace(doc_id="chunk-doc", text="beta"),
        ]

        override = runtime.build_processed_result(
            chunks=[],
            doc_id="override-doc",
            extra_fields={"parent_chunks": 1},
        )
        result, next_state = runtime.upsert_processed_chunks(
            context,
            collection="docs",
            chunks=chunks,
            build_payload=lambda chunk: {"text": chunk.text},
            doc_id="override-doc",
            extra_fields={"kind": "paper"},
            upsert_state=sentinel.previous_state,
        )
        empty_result, empty_state = runtime.upsert_processed_chunks(
            context,
            collection="docs",
            chunks=[],
            build_payload=lambda _chunk: {},
            doc_id="override-doc",
            extra_fields={"kind": "paper"},
            upsert_state=sentinel.next_state,
        )

        self.assertEqual(
            override,
            runtime.IndexingPathResult(
                status="processed",
                doc_id="override-doc",
                chunks=0,
                extra_fields={"parent_chunks": 1},
            ),
        )
        self.assertEqual(
            result,
            runtime.IndexingPathResult(
                status="processed",
                doc_id="override-doc",
                chunks=2,
                extra_fields={"kind": "paper"},
            ),
        )
        self.assertIs(next_state, sentinel.next_state)
        self.assertEqual(len(upsert_calls), 1)
        self.assertEqual(upsert_calls[0]["client"], sentinel.client)
        self.assertEqual(upsert_calls[0]["collection"], "docs")
        self.assertEqual(upsert_calls[0]["chunks"], chunks)
        self.assertEqual(upsert_calls[0]["embedder"], sentinel.embedder)
        self.assertEqual(upsert_calls[0]["batch_size"], 3)
        self.assertEqual(upsert_calls[0]["doc_id"], "override-doc")
        self.assertEqual(upsert_calls[0]["state"], sentinel.previous_state)
        build_payload = cast(
            Callable[[object], dict[str, object]],
            upsert_calls[0]["build_payload"],
        )
        self.assertEqual(
            build_payload(chunks[0]),
            {"text": "alpha"},
        )
        self.assertEqual(
            empty_result,
            runtime.IndexingPathResult(
                status="processed",
                doc_id="override-doc",
                chunks=0,
                extra_fields={"kind": "paper"},
            ),
        )
        self.assertIs(empty_state, sentinel.next_state)

    def test_build_skipped_result_normalizes_empty_chunk_failures(self) -> None:
        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_skipped_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(),
        )

        self.assertEqual(
            runtime.build_skipped_result(error="No text extracted"),
            runtime.IndexingPathResult(
                status="skipped",
                doc_id=None,
                chunks=0,
                error="No text extracted",
            ),
        )
        self.assertEqual(
            runtime.build_skipped_result(
                error="No transcript or keyframe text extracted",
                doc_id="video-doc",
                extra_fields={"kind": "video"},
            ),
            runtime.IndexingPathResult(
                status="skipped",
                doc_id="video-doc",
                chunks=0,
                error="No transcript or keyframe text extracted",
                extra_fields={"kind": "video"},
            ),
        )

    def test_build_index_config_normalizes_extensions_and_extra_fields(self) -> None:
        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_config_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url: qdrant_url,
                recreate_collection_if_requested=(
                    lambda _client, *, collection, recreate_collection: (
                        collection,
                        recreate_collection,
                    )
                ),
            ),
        )

        config = runtime.build_index_config(
            chunk_schema_version=4,
            embedding_model="test-model",
            extensions=[".png", ".jpg"],
            extra_fields={"use_ocr": True, "target_tokens": 256},
        )

        self.assertEqual(
            config,
            {
                "chunk_schema_version": 4,
                "embedding_model": "test-model",
                "extensions": [".png", ".jpg"],
                "use_ocr": True,
                "target_tokens": 256,
            },
        )

    def test_make_index_config_builder_covers_extension_and_non_extension_entrypoints(
        self,
    ) -> None:
        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_config_builder_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url: qdrant_url,
                recreate_collection_if_requested=(
                    lambda _client, *, collection, recreate_collection: (
                        collection,
                        recreate_collection,
                    )
                ),
            ),
        )

        image_builder = runtime.make_index_config_builder(
            chunk_schema_version=4,
            embedding_model="image-model",
            extra_fields={"use_ocr": True},
        )
        paper_builder = runtime.make_index_config_builder(
            chunk_schema_version=2,
            embedding_model="paper-model",
            extra_fields={"target_tokens": 200},
            include_extensions=False,
        )

        self.assertEqual(
            image_builder([".png", ".jpg"]),
            {
                "chunk_schema_version": 4,
                "embedding_model": "image-model",
                "extensions": [".png", ".jpg"],
                "use_ocr": True,
            },
        )
        self.assertEqual(
            paper_builder([".pdf"]),
            {
                "chunk_schema_version": 2,
                "embedding_model": "paper-model",
                "target_tokens": 200,
            },
        )

    def test_load_state_filters_sidecars_and_save_state_writes_newline(self) -> None:
        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_state_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url: qdrant_url,
                recreate_collection_if_requested=(
                    lambda _client, *, collection, recreate_collection: (
                        collection,
                        recreate_collection,
                    )
                ),
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            state_path = temp_root / "state.json"
            hidden_path = temp_root / "._hidden.pdf"
            visible_path = temp_root / "visible.pdf"
            state_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "generated_at": "2026-03-13T00:00:00+00:00",
                        "docs": {
                            hidden_path.as_posix(): {"mtime": "bad"},
                            visible_path.as_posix(): {"mtime": "good"},
                        },
                    }
                ),
                encoding="utf-8",
            )

            state = runtime.load_state(state_path)
            missing = runtime.load_state(temp_root / "missing.json")
            runtime.save_state(state_path, state)
            saved_text = state_path.read_text(encoding="utf-8")
            saved_state = json.loads(saved_text)

        self.assertNotIn(hidden_path.as_posix(), state["docs"])
        self.assertIn(visible_path.as_posix(), state["docs"])
        self.assertEqual(missing["version"], 1)
        self.assertEqual(missing["docs"], {})
        self.assertTrue(saved_text.endswith("\n"))
        self.assertIn("generated_at", saved_state)
        self.assertEqual(saved_state["docs"][visible_path.as_posix()]["mtime"], "good")

    def test_build_indexing_context_uses_shared_embeddings_and_qdrant_helpers(self) -> None:
        runtime_config = types.SimpleNamespace(batch_size=7)
        embedding_calls: list[dict[str, object]] = []
        qdrant_calls: list[tuple[object, ...]] = []

        def fake_create_text_embedder(**kwargs):
            embedding_calls.append(kwargs)
            return sentinel.embedder

        def fake_build_qdrant_client(*, qdrant_url: str):
            qdrant_calls.append(("build", qdrant_url))
            return sentinel.client

        def fake_recreate_collection_if_requested(
            client: object,
            *,
            collection: str,
            recreate_collection: bool,
        ) -> None:
            qdrant_calls.append(("recreate", client, collection, recreate_collection))

        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_context_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: runtime_config,
                create_text_embedder=fake_create_text_embedder,
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=fake_build_qdrant_client,
                recreate_collection_if_requested=fake_recreate_collection_if_requested,
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "generated_at": "2026-03-13T00:00:00+00:00",
                        "docs": [],
                        "index_config": {"old": True},
                    }
                ),
                encoding="utf-8",
            )
            current_config = {"chunk_schema_version": 4, "embedding_model": "test-model"}

            context = runtime.build_indexing_context(
                state_path=state_path,
                current_config=current_config,
                qdrant_url="http://qdrant",
                collection="docs",
                embedding_model="test-model",
                recreate_collection=True,
            )
            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        self.assertTrue(context.config_changed)
        self.assertEqual(context.docs, {})
        self.assertEqual(context.embedding_batch_size, 7)
        self.assertIs(context.embedder, sentinel.embedder)
        self.assertIs(context.client, sentinel.client)
        self.assertEqual(saved_state["index_config"], current_config)
        self.assertEqual(
            embedding_calls,
            [
                {
                    "model_name": "test-model",
                    "runtime_config": runtime_config,
                    "retry_invalid_protobuf": True,
                }
            ],
        )
        self.assertEqual(
            qdrant_calls,
            [
                ("build", "http://qdrant"),
                ("recreate", sentinel.client, "docs", True),
            ],
        )

    def test_should_skip_and_persist_doc_state_follow_shared_rules(self) -> None:
        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_skip_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url: qdrant_url,
                recreate_collection_if_requested=(
                    lambda _client, *, collection, recreate_collection: (
                        collection,
                        recreate_collection,
                    )
                ),
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = Path(temp_dir) / "state.json"
            docs = {
                "doc.pdf": {
                    "mtime": "mtime-1",
                    "error": None,
                }
            }
            context = runtime.IndexingRunContext(
                state_path=state_path,
                state={"version": 1, "docs": docs},
                docs=docs,
                config_changed=False,
                embedder=sentinel.embedder,
                embedding_batch_size=3,
                client=sentinel.client,
            )

            self.assertTrue(
                runtime.should_skip_indexing_path(
                    context,
                    source_path="doc.pdf",
                    mtime_iso="mtime-1",
                    force_reindex=False,
                )
            )
            self.assertFalse(
                runtime.should_skip_indexing_path(
                    context,
                    source_path="doc.pdf",
                    mtime_iso="mtime-1",
                    force_reindex=True,
                )
            )

            context.config_changed = True
            self.assertFalse(
                runtime.should_skip_indexing_path(
                    context,
                    source_path="doc.pdf",
                    mtime_iso="mtime-1",
                    force_reindex=False,
                )
            )
            context.config_changed = False
            context.docs["doc.pdf"]["error"] = "old error"
            self.assertFalse(
                runtime.should_skip_indexing_path(
                    context,
                    source_path="doc.pdf",
                    mtime_iso="mtime-1",
                    force_reindex=False,
                )
            )

            runtime.persist_doc_state(
                context,
                source_path="doc.pdf",
                mtime_iso="mtime-2",
                doc_id="doc-1",
                chunks=3,
                error="no text extracted",
                extra_fields={"kind": "image"},
            )
            saved_state = json.loads(state_path.read_text(encoding="utf-8"))
            saved_doc = saved_state["docs"]["doc.pdf"]

        self.assertEqual(saved_doc["mtime"], "mtime-2")
        self.assertEqual(saved_doc["doc_id"], "doc-1")
        self.assertEqual(saved_doc["chunks"], 3)
        self.assertEqual(saved_doc["kind"], "image")
        self.assertEqual(saved_doc["error"], "no text extracted")

    def test_run_indexing_loop_tracks_processed_skipped_and_failed_paths(self) -> None:
        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_loop_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: types.SimpleNamespace(batch_size=1),
                create_text_embedder=lambda **_kwargs: object(),
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url: qdrant_url,
                recreate_collection_if_requested=(
                    lambda _client, *, collection, recreate_collection: (
                        collection,
                        recreate_collection,
                    )
                ),
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            state_path = temp_root / "state.json"
            skip_path = temp_root / "skip.txt"
            processed_path = temp_root / "processed.txt"
            skipped_path = temp_root / "skipped.txt"
            failed_path = temp_root / "failed.txt"
            for path in [skip_path, processed_path, skipped_path, failed_path]:
                path.write_text(path.stem, encoding="utf-8")

            docs = {
                skip_path.as_posix(): {
                    "mtime": runtime.iso_utc_from_mtime(skip_path.stat().st_mtime),
                    "error": None,
                }
            }
            context = runtime.IndexingRunContext(
                state_path=state_path,
                state={"version": 1, "docs": docs},
                docs=docs,
                config_changed=False,
                embedder=sentinel.embedder,
                embedding_batch_size=3,
                client=sentinel.client,
            )
            seen_paths: list[str] = []

            def process_path(path: Path, source_path: str, mtime_iso: str):
                seen_paths.append(path.name)
                del source_path, mtime_iso
                if path == processed_path:
                    return runtime.IndexingPathResult(
                        status="processed",
                        doc_id="doc-processed",
                        chunks=2,
                    )
                if path == skipped_path:
                    return runtime.IndexingPathResult(
                        status="skipped",
                        doc_id=None,
                        chunks=0,
                        error="No text extracted",
                    )
                raise RuntimeError("boom")

            counts = runtime.run_indexing_loop(
                context,
                paths=[skip_path, processed_path, skipped_path, failed_path],
                force_reindex=False,
                max_files=None,
                process_path=process_path,
            )
            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        self.assertEqual(counts, {"processed": 1, "skipped": 2, "failed": 1})
        self.assertEqual(
            seen_paths,
            [processed_path.name, skipped_path.name, failed_path.name],
        )
        self.assertEqual(
            saved_state["docs"][processed_path.as_posix()]["doc_id"],
            "doc-processed",
        )
        self.assertEqual(saved_state["docs"][processed_path.as_posix()]["chunks"], 2)
        self.assertEqual(
            saved_state["docs"][skipped_path.as_posix()]["error"],
            "No text extracted",
        )
        self.assertTrue(
            saved_state["docs"][failed_path.as_posix()]["error"].startswith(
                "RuntimeError: boom"
            )
        )

    def test_run_indexer_builds_context_and_returns_shared_summary(self) -> None:
        runtime_config = types.SimpleNamespace(batch_size=5)

        runtime = load_indexing_runtime_source_module(
            "test_indexing_runtime_entrypoint_module",
            embeddings_module=types.SimpleNamespace(
                load_embedding_runtime_config=lambda: runtime_config,
                create_text_embedder=lambda **_kwargs: sentinel.embedder,
            ),
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url: {
                    "qdrant_url": qdrant_url,
                },
                recreate_collection_if_requested=(
                    lambda _client, *, collection, recreate_collection: (
                        collection,
                        recreate_collection,
                    )
                ),
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            source_path = temp_root / "doc.txt"
            source_path.write_text("hello", encoding="utf-8")
            state_path = temp_root / "state.json"
            seen: list[tuple[object, object, str]] = []

            def process_path(context, path: Path, source_name: str, mtime_iso: str):
                seen.append((context.embedder, context.client, path.name))
                del source_name, mtime_iso
                return runtime.IndexingPathResult(
                    status="processed",
                    doc_id="doc-1",
                    chunks=1,
                )

            result = runtime.run_indexer(
                state_path=state_path,
                current_config={"chunk_schema_version": 1},
                qdrant_url="http://qdrant",
                collection="docs",
                embedding_model="test-model",
                recreate_collection=False,
                paths=[source_path],
                force_reindex=False,
                max_files=None,
                process_path=process_path,
            )
            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        self.assertEqual(
            result,
            {
                "processed": 1,
                "skipped": 0,
                "failed": 0,
                "state_path": str(state_path),
                "collection": "docs",
            },
        )
        self.assertEqual(
            seen,
            [(sentinel.embedder, {"qdrant_url": "http://qdrant"}, "doc.txt")],
        )
        self.assertEqual(saved_state["docs"][source_path.as_posix()]["doc_id"], "doc-1")


if __name__ == "__main__":
    unittest.main()

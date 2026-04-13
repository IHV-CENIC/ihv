"""Coverage-focused tests for moved ihv code-indexer helpers."""

from __future__ import annotations

import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from tests.test_ihv_module_loaders import (
    load_embeddings_source_module,
    load_indexing_runtime_source_module,
    load_qdrant_helpers_with_recording_client,
)
from tests.test_ihv_test_doubles import make_fake_text_embedding_class
from tests.test_moved_module_coverage_test_support import INDEXER_PATH, load_module


class MovedIhvIndexerCoverageTests(unittest.TestCase):
    """Cover the split indexer modules and shared runtime helpers."""

    def test_indexer_helpers_and_index_code_files_cover_state_and_qdrant_paths(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda _text, index: [float(index), float(index) + 1.0],
        )

        embeddings_module = load_embeddings_source_module(
            "test_indexer_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )
        qdrant_helpers, FakeClient = load_qdrant_helpers_with_recording_client(
            "test_indexer_qdrant_helpers_module",
            missing_on_get=True,
        )
        indexing_runtime = load_indexing_runtime_source_module(
            "test_indexer_indexing_runtime_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=qdrant_helpers,
        )
        indexer = load_module(
            "test_indexer_module",
            INDEXER_PATH,
            stub_modules={
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": qdrant_helpers,
            },
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_root = root / "repo"
            package_dir = repo_root / "pkg"
            package_dir.mkdir(parents=True)
            source_path = package_dir / "sample.py"
            source_path.write_text(
                "class Demo:\n"
                "    def method(self):\n"
                "        return 1\n\n"
                "def helper():\n"
                "    return 2\n",
                encoding="utf-8",
            )
            state_path = root / "state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "generated_at": "2026-03-13T00:00:00+00:00",
                        "docs": {
                            ". _ignored.py": {"mtime": "bad"},
                            source_path.as_posix(): {"mtime": "stale", "error": "old"},
                        },
                    }
                ).replace('". _ignored.py"', '"._ignored.py"'),
                encoding="utf-8",
            )

            filtered_state = indexer.indexing_runtime.load_state(state_path)
            config = indexing_runtime.build_index_config(
                chunk_schema_version=2,
                embedding_model="test-model",
                extra_fields={
                    "target_tokens": 200,
                    "overlap_tokens": 25,
                    "parent_target_tokens": 400,
                    "parent_overlap_tokens": 50,
                },
            )
            indexer.indexing_runtime.save_state(state_path, filtered_state)

            with patch.dict(
                os.environ,
                {
                    "EMBEDDING_THREADS": "3",
                    "EMBEDDING_CUDA": "1",
                    "EMBEDDING_DEVICE_IDS": "1",
                    "EMBEDDING_BATCH_SIZE": "1",
                    "QDRANT_API_KEY": "top-secret",
                },
                clear=False,
            ):
                result = indexer.index_code_files(
                    repo_root=repo_root,
                    qdrant_url="http://qdrant",
                    collection="code",
                    embedding_model="test-model",
                    state_path=state_path,
                    recreate_collection=True,
                )

            saved_text = state_path.read_text(encoding="utf-8")

        client = FakeClient.instances[0]
        self.assertNotIn("._ignored.py", filtered_state["docs"])
        self.assertEqual(config["target_tokens"], 200)
        self.assertTrue(saved_text.endswith("\n"))
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(client.kwargs["api_key"], "top-secret")
        self.assertEqual(client.deleted_collections, ["code"])
        self.assertEqual(client.created[0][0], "code")
        self.assertEqual(client.created[0][1].size, 2)
        self.assertEqual(client.deleted_selectors[0].must[0].key, "doc_id")
        self.assertTrue(client.deleted_selectors[0].must[0].match.value)
        self.assertGreaterEqual(len(client.upserts), 1)

    def test_index_code_files_covers_retry_skip_and_error_paths(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda _text, index: [float(index), float(index) + 2.0],
            fail_on_init_call=1,
            init_exception_factory=lambda: RuntimeError("InvalidProtobuf cache"),
        )

        embeddings_module = load_embeddings_source_module(
            "test_indexer_code_edges_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )
        qdrant_helpers, FakeClient = load_qdrant_helpers_with_recording_client(
            "test_indexer_code_edges_qdrant_helpers_module",
            missing_on_get=True,
        )
        indexing_runtime = load_indexing_runtime_source_module(
            "test_indexer_code_edges_indexing_runtime_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=qdrant_helpers,
        )
        indexer = load_module(
            "test_indexer_code_edges_module",
            INDEXER_PATH,
            stub_modules={
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": qdrant_helpers,
            },
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache_root = root / "fastembed"
            optimized = cache_root / "model_optimized.onnx"
            cache_root.mkdir(parents=True)
            optimized.write_text("bad", encoding="utf-8")

            repo_root = root / "repo"
            repo_root.mkdir()
            skip_file = repo_root / "skip.py"
            skip_file.write_text("print('skip')\n", encoding="utf-8")
            unsupported = repo_root / "notes.txt"
            unsupported.write_text("text\n", encoding="utf-8")
            empty = repo_root / "empty.py"
            empty.write_text("pass\n", encoding="utf-8")
            boom = repo_root / "boom.py"
            boom.write_text("raise\n", encoding="utf-8")
            good = repo_root / "good.py"
            good.write_text("def demo():\n    return 1\n", encoding="utf-8")
            state_path = root / "state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "generated_at": "2026-03-13T00:00:00+00:00",
                        "index_config": {
                            "chunk_schema_version": 3,
                            "embedding_model": "code-model",
                            "extensions": [".py", ".txt"],
                        },
                        "docs": {
                            skip_file.as_posix(): {
                                "mtime": indexing_runtime.iso_utc_from_mtime(
                                    skip_file.stat().st_mtime
                                ),
                                "doc_id": "doc-skip",
                                "chunks": 1,
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )

            def fake_extract_code_metadata(path_obj: Path, *, repo_root: Path):
                del repo_root
                if path_obj == unsupported:
                    return types.SimpleNamespace(language="text", repo_path="notes.txt")
                return types.SimpleNamespace(language="python", repo_path=path_obj.name)

            def fake_extract_python_symbols(path_obj: Path, *, repo_root: Path):
                del repo_root
                if path_obj == boom:
                    raise RuntimeError("bad symbol parse")
                if path_obj == empty:
                    return []
                return [
                    types.SimpleNamespace(
                        source_path=path_obj.as_posix(),
                        language="python",
                        module="pkg.good",
                        symbol_name="demo",
                        symbol_type="function",
                        line_start=1,
                        line_end=2,
                        text="def demo():\n    return 1\n",
                    )
                ]

            def fake_chunk_code_symbols(
                symbol_records: list[Any],
                *,
                last_modified: str,
                chunk_id_kind: str,
            ):
                del chunk_id_kind
                if not symbol_records:
                    return []
                symbol = symbol_records[0]
                return [
                    indexer.ChunkRecord(
                        chunk_id="chunk-good",
                        doc_id="doc-good",
                        chunk_index=0,
                        source_path=symbol.source_path,
                        title=f"{symbol.module}.{symbol.symbol_name}",
                        authors=None,
                        year=None,
                        language="python",
                        page_start=symbol.line_start,
                        page_end=symbol.line_end,
                        last_modified=last_modified,
                        text=symbol.text,
                    )
                ]

            with (
                patch.dict(
                    os.environ,
                    {
                        "FASTEMBED_CACHE_PATH": str(cache_root),
                        "EMBEDDING_BATCH_SIZE": "1",
                        "QDRANT_API_KEY": "code-secret",
                    },
                    clear=False,
                ),
                patch.object(
                    indexer,
                    "iter_files_by_extensions",
                    return_value=[skip_file, unsupported, empty, boom, good],
                ),
                patch.object(
                    indexer,
                    "extract_code_metadata",
                    side_effect=fake_extract_code_metadata,
                ),
                patch.object(
                    indexer,
                    "extract_python_symbols",
                    side_effect=fake_extract_python_symbols,
                ),
                patch.object(
                    indexer,
                    "chunk_code_symbols",
                    side_effect=fake_chunk_code_symbols,
                ),
            ):
                result = indexer.index_code_files(
                    repo_root=repo_root,
                    qdrant_url="http://qdrant",
                    collection="code",
                    embedding_model="code-model",
                    state_path=state_path,
                    extensions=[".py", ".txt"],
                    recreate_collection=True,
                )

            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        client = FakeClient.instances[0]
        self.assertFalse(optimized.exists())
        self.assertEqual(result["processed"], 2)
        self.assertEqual(result["skipped"], 2)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(client.kwargs["api_key"], "code-secret")
        self.assertEqual(client.deleted_collections, ["code"])
        self.assertEqual(client.created[0][1].size, 2)
        self.assertEqual(client.deleted_selectors[0].must[0].match.value, "doc-good")
        payload = client.upserts[0][1][0].payload
        self.assertEqual(payload["doc_type"], "code")
        self.assertEqual(payload["module"], "pkg.good")
        self.assertEqual(payload["symbol_name"], "demo")
        self.assertEqual(payload["line_start"], 1)
        self.assertEqual(saved_state["docs"][unsupported.as_posix()]["chunks"], 0)
        self.assertIn(
            "Unsupported language",
            saved_state["docs"][unsupported.as_posix()]["error"],
        )
        self.assertEqual(saved_state["docs"][empty.as_posix()]["chunks"], 0)
        self.assertIn(
            "RuntimeError: bad symbol parse",
            saved_state["docs"][boom.as_posix()]["error"],
        )


if __name__ == "__main__":
    unittest.main()

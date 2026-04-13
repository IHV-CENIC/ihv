"""Coverage-focused tests for moved ihv paper-indexer helpers."""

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


class MovedIhvPaperCoverageTests(unittest.TestCase):
    """Cover the split paper extraction and chunking helpers."""

    def test_indexer_index_papers_covers_parent_chunks_and_failure_paths(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda _text, index: [float(index), float(index) + 0.25],
            fail_on_init_call=1,
            init_exception_factory=lambda: RuntimeError("INVALID_PROTOBUF stale cache"),
        )

        embeddings_module = load_embeddings_source_module(
            "test_indexer_papers_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )
        qdrant_helpers, FakeClient = load_qdrant_helpers_with_recording_client(
            "test_indexer_papers_qdrant_helpers_module",
            missing_on_get=True,
            delete_collection_error_factory=lambda: RuntimeError("already missing"),
        )
        indexing_runtime = load_indexing_runtime_source_module(
            "test_indexer_papers_indexing_runtime_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=qdrant_helpers,
        )
        indexer = load_module(
            "test_indexer_papers_module",
            INDEXER_PATH,
            stub_modules={
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": qdrant_helpers,
            },
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            cache_root = root / "fastembed"
            optimized = cache_root / "subdir" / "model_optimized.onnx"
            optimized.parent.mkdir(parents=True)
            optimized.write_text("bad", encoding="utf-8")

            good = root / "good.pdf"
            good.write_bytes(b"%PDF-good")
            invalid = root / "invalid.pdf"
            invalid.write_bytes(b"HELLO")
            empty = root / "empty.pdf"
            empty.write_bytes(b"%PDF-empty")
            broken = root / "broken.pdf"
            broken.write_bytes(b"%PDF-broken")
            unreadable = root / "unreadable.pdf"
            unreadable.write_bytes(b"%PDF-unreadable")
            state_path = root / "state.json"

            original_path_open = Path.open

            def patched_path_open(path_obj: Path, *args, **kwargs):
                mode = args[0] if args else kwargs.get("mode", "r")
                if path_obj == unreadable and mode == "rb":
                    raise OSError("permission denied")
                return original_path_open(path_obj, *args, **kwargs)

            def fake_extract_pdf_metadata(path_obj: Path):
                return types.SimpleNamespace(
                    title=f"Title {path_obj.stem}",
                    authors=["Alice"],
                    year=2026,
                    language="en",
                )

            def fake_extract_pdf_pages(path_obj: Path):
                if path_obj == broken:
                    raise RuntimeError("explode")
                return [
                    types.SimpleNamespace(
                        source_path=path_obj.as_posix(),
                        page_number=1,
                        text=f"text for {path_obj.stem}",
                    )
                ]

            def fake_chunk_pages(
                pages: list[Any],
                *,
                target_tokens: int,
                overlap_tokens: int,
                title: str,
                authors: list[str],
                year: int,
                language: str,
                last_modified: str,
                chunk_id_kind: str,
            ):
                del overlap_tokens, authors, year, language, target_tokens
                source_path = pages[0].source_path
                if source_path == empty.as_posix():
                    return []
                if chunk_id_kind == "parent":
                    return [
                        indexer.ChunkRecord(
                            chunk_id=f"parent-{Path(source_path).stem}",
                            doc_id=f"doc-{Path(source_path).stem}",
                            chunk_index=0,
                            source_path=source_path,
                            title=title,
                            authors=["Alice"],
                            year=2026,
                            language="en",
                            page_start=1,
                            page_end=2,
                            last_modified=last_modified,
                            text="parent body",
                        )
                    ]
                return [
                    indexer.ChunkRecord(
                        chunk_id=f"child-{Path(source_path).stem}-0",
                        doc_id=f"doc-{Path(source_path).stem}",
                        chunk_index=0,
                        source_path=source_path,
                        title=title,
                        authors=["Alice"],
                        year=2026,
                        language="en",
                        page_start=1,
                        page_end=1,
                        last_modified=last_modified,
                        text="child one",
                    ),
                    indexer.ChunkRecord(
                        chunk_id=f"child-{Path(source_path).stem}-1",
                        doc_id=f"doc-{Path(source_path).stem}",
                        chunk_index=1,
                        source_path=source_path,
                        title=title,
                        authors=["Alice"],
                        year=2026,
                        language="en",
                        page_start=2,
                        page_end=2,
                        last_modified=last_modified,
                        text="child two",
                    ),
                ]

            with (
                patch.dict(
                    os.environ,
                    {
                        "FASTEMBED_CACHE_PATH": str(cache_root),
                        "EMBEDDING_THREADS": "4",
                        "EMBEDDING_CUDA": "true",
                        "EMBEDDING_DEVICE_IDS": "0,3",
                        "EMBEDDING_BATCH_SIZE": "1",
                        "QDRANT_API_KEY": "paper-secret",
                    },
                    clear=False,
                ),
                patch.object(
                    indexer,
                    "iter_files_by_extensions",
                    return_value=[good, invalid, empty, broken, unreadable],
                ),
                patch.object(
                    indexer,
                    "extract_pdf_metadata",
                    side_effect=fake_extract_pdf_metadata,
                ),
                patch.object(
                    indexer,
                    "extract_pdf_pages",
                    side_effect=fake_extract_pdf_pages,
                ),
                patch.object(
                    indexer,
                    "chunk_pages",
                    side_effect=fake_chunk_pages,
                ),
                patch("pathlib.Path.open", new=patched_path_open),
            ):
                result = indexer.index_papers(
                    papers_dir=root,
                    qdrant_url="http://qdrant",
                    collection="papers",
                    embedding_model="paper-model",
                    target_tokens=200,
                    overlap_tokens=25,
                    parent_target_tokens=400,
                    parent_overlap_tokens=50,
                    state_path=state_path,
                    recreate_collection=True,
                )
                second = indexer.index_papers(
                    papers_dir=root,
                    qdrant_url="http://qdrant",
                    collection="papers",
                    embedding_model="paper-model",
                    target_tokens=200,
                    overlap_tokens=25,
                    parent_target_tokens=400,
                    parent_overlap_tokens=50,
                    state_path=state_path,
                    max_files=1,
                )

            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        client = FakeClient.instances[0]
        self.assertFalse(optimized.exists())
        self.assertEqual(result["processed"], 2)
        self.assertEqual(result["failed"], 3)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(client.kwargs["api_key"], "paper-secret")
        self.assertEqual(client.deleted_collections, ["papers"])
        self.assertEqual(client.created[0][1].size, 2)
        self.assertEqual(client.deleted_selectors[0].must[0].match.value, "doc-good")
        self.assertEqual(len(client.upserts), 3)
        self.assertEqual(client.upserts[0][1][0].payload["chunk_level"], "parent")
        self.assertEqual(client.upserts[0][1][0].payload["parent_chunk_id"], "parent-good")
        self.assertEqual(client.upserts[1][1][0].payload["chunk_level"], "child")
        self.assertEqual(client.upserts[1][1][0].payload["parent_chunk_id"], "parent-good")
        self.assertEqual(saved_state["docs"][good.as_posix()]["parent_chunks"], 1)
        self.assertEqual(
            saved_state["docs"][invalid.as_posix()]["error"],
            "Invalid PDF header (missing %PDF-)",
        )
        self.assertIn(
            "Unreadable file",
            saved_state["docs"][unreadable.as_posix()]["error"],
        )
        self.assertIn(
            "RuntimeError: explode",
            saved_state["docs"][broken.as_posix()]["error"],
        )


if __name__ == "__main__":
    unittest.main()

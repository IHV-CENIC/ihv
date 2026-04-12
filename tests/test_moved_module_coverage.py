"""Coverage-focused tests for moved ihv modules."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from ihv import bm25, chunking, code_extract
from tests.ihv_test_support import (
    FakeFastMCP,
    FakeHTTPRequest,
    FakeResponseHandlingException,
    FakeToolError,
    build_fake_qdrant_hit,
    build_fake_qdrant_model_namespace,
    ihv_source_path,
    load_embeddings_source_module,
    load_ihv_source_module,
    load_indexing_runtime_source_module,
    load_mcp_server_source_module,
    load_module_from_path,
    load_qdrant_helpers_with_recording_client,
    load_retrieval_runtime_source_module,
    make_fake_text_embedding_class,
    make_fake_retrieval_qdrant_client_class,
    make_recording_qdrant_client_class,
)


IMAGE_EXTRACT_PATH = ihv_source_path("image_extract.py")
IMAGE_INDEXER_PATH = ihv_source_path("image_indexer.py")
INDEXER_PATH = ihv_source_path("indexer.py")
MCP_SERVER_PATH = ihv_source_path("mcp_server.py")
PDF_EXTRACT_PATH = ihv_source_path("pdf_extract.py")
VIDEO_INDEXER_PATH = ihv_source_path("video_indexer.py")


load_module = load_module_from_path


class _FakeVector:
    def __init__(self, values: list[float]) -> None:
        self._values = values

    def tolist(self) -> list[float]:
        return list(self._values)


def _recreate_collection_if_requested(
    client: Any,
    *,
    collection: str,
    recreate_collection: bool,
) -> None:
    if recreate_collection:
        client.delete_collection(collection)


class _StubQdrantUpsertState:
    def __init__(
        self,
        *,
        collection_ready: bool = False,
        vector_size: int | None = None,
    ) -> None:
        self.collection_ready = collection_ready
        self.vector_size = vector_size


def _build_qdrant_helpers_stub(
    *,
    client_factory,
    ensured: list[tuple[str, int]] | None = None,
    deleted_docs: list[str] | None = None,
):
    def _build_chunk_payload(
        chunk,
        *,
        doc_type: str,
        path: str | None = None,
        extra_fields: dict[str, object] | None = None,
    ) -> dict[str, object]:
        payload = dict(vars(chunk))
        payload.pop("chunk_id", None)
        payload.setdefault("doc_type", doc_type)
        payload.setdefault("path", path or payload.get("source_path", ""))
        if extra_fields:
            payload.update(extra_fields)
        return payload

    def _build_qdrant_client(*, qdrant_url: str, timeout=None):
        return client_factory(qdrant_url=qdrant_url, timeout=timeout)

    def _build_paper_payload_factory(
        *,
        level: str,
        target_tokens: int,
        parent_target_tokens: int | None = None,
        resolve_parent_chunk_id=None,
    ):
        if level not in {"parent", "child"}:
            raise ValueError("level must be 'parent' or 'child'")

        chunk_target_tokens = (
            int(parent_target_tokens or 0) if level == "parent" else int(target_tokens)
        )

        def _build_payload(chunk):
            payload = _build_chunk_payload(
                chunk,
                doc_type="paper",
                extra_fields={
                    "chunk_level": level,
                    "chunk_target_tokens": chunk_target_tokens,
                },
            )
            payload["parent_chunk_id"] = (
                getattr(chunk, "chunk_id", None)
                if level == "parent"
                else (
                    resolve_parent_chunk_id(chunk)
                    if resolve_parent_chunk_id is not None
                    else None
                )
            )
            return payload

        return _build_payload

    def _build_code_payload_factory():
        def _build_payload(chunk):
            payload = _build_chunk_payload(chunk, doc_type="code")
            symbol_title = getattr(chunk, "title", "") or ""
            if "." in symbol_title:
                module_name, symbol_name = symbol_title.rsplit(".", maxsplit=1)
            else:
                module_name, symbol_name = "", symbol_title
            payload["module"] = module_name
            payload["symbol_name"] = symbol_name
            payload["line_start"] = getattr(chunk, "page_start", None)
            payload["line_end"] = getattr(chunk, "page_end", None)
            return payload

        return _build_payload

    def _build_image_payload_factory(
        *,
        image_url: str,
        width: int,
        height: int,
        image_format: str | None,
    ):
        def _build_payload(chunk):
            return _build_chunk_payload(
                chunk,
                doc_type="image",
                extra_fields={
                    "image_url": image_url,
                    "width": width,
                    "height": height,
                    "format": image_format,
                },
            )

        return _build_payload

    def _build_video_payload_factory(*, video_url: str):
        def _build_payload(chunk):
            return _build_chunk_payload(
                chunk,
                doc_type="video",
                extra_fields={"video_url": video_url},
            )

        return _build_payload

    def _ensure_collection(_client, *, collection: str, vector_size: int) -> None:
        if ensured is not None:
            ensured.append((collection, vector_size))

    def _delete_doc_points(_client, *, collection: str, doc_id: str) -> None:
        del collection
        if deleted_docs is not None:
            deleted_docs.append(doc_id)

    def _upsert_embedded_chunks(
        *,
        client,
        collection: str,
        chunks,
        embedder,
        batch_size: int,
        build_payload,
        doc_id: str | None,
        state=None,
    ):
        if batch_size <= 0:
            raise ValueError("batch_size must be > 0")

        current_state = state or _StubQdrantUpsertState()
        for offset in range(0, len(chunks), batch_size):
            batch_chunks = chunks[offset : offset + batch_size]
            batch_vectors = embedder.embed([chunk.text for chunk in batch_chunks])

            points: list[object] = []
            for chunk, vector_nd in zip(batch_chunks, batch_vectors, strict=True):
                vector = vector_nd.tolist()
                if current_state.vector_size is None:
                    current_state.vector_size = len(vector)

                if not current_state.collection_ready:
                    _ensure_collection(
                        client,
                        collection=collection,
                        vector_size=current_state.vector_size,
                    )
                    if doc_id is not None:
                        _delete_doc_points(
                            client,
                            collection=collection,
                            doc_id=doc_id,
                        )
                    current_state.collection_ready = True

                points.append(
                    types.SimpleNamespace(
                        id=chunk.chunk_id,
                        vector=vector,
                        payload=build_payload(chunk),
                    )
                )

            if points:
                client.upsert(
                    collection_name=collection,
                    points=points,
                )

        return current_state

    return types.SimpleNamespace(
        QdrantUpsertState=_StubQdrantUpsertState,
        build_code_payload_factory=_build_code_payload_factory,
        build_chunk_payload=_build_chunk_payload,
        build_image_payload_factory=_build_image_payload_factory,
        build_paper_payload_factory=_build_paper_payload_factory,
        build_qdrant_client=_build_qdrant_client,
        build_video_payload_factory=_build_video_payload_factory,
        delete_doc_points=_delete_doc_points,
        ensure_collection=_ensure_collection,
        recreate_collection_if_requested=_recreate_collection_if_requested,
        upsert_embedded_chunks=_upsert_embedded_chunks,
    )


class MovedIhvModuleCoverageTests(unittest.TestCase):
    def test_image_extract_helpers_and_image_indexer_cover_success_and_skip_paths(
        self,
    ) -> None:
        class FakeImageObject:
            def __init__(self, *, mode: str = "RGBA", fmt: str = "PNG") -> None:
                self.width = 640
                self.height = 320
                self.format = fmt
                self.mode = mode
                self.size = (self.width, self.height)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def convert(self, mode: str):
                return FakeImageObject(mode=mode, fmt=self.format)

            def save(self, buffer, format: str | None = None) -> None:
                buffer.write(f"{format or self.format}:{self.mode}".encode("utf-8"))

            def split(self) -> list[object]:
                return [object(), object(), object(), object()]

            def paste(self, _img: object, mask: object | None = None) -> None:
                self.last_mask = mask

        class FakeImageModule:
            @staticmethod
            def open(_path: Path) -> FakeImageObject:
                return FakeImageObject()

            @staticmethod
            def new(_mode: str, _size: tuple[int, int], _color: tuple[int, int, int]):
                return FakeImageObject(mode="RGB", fmt="JPEG")

        class FakeBlipProcessor:
            @classmethod
            def from_pretrained(cls, _name: str):
                return cls()

            def __call__(self, _img: object, return_tensors: str) -> dict[str, object]:
                return {"pixel_values": return_tensors}

            def decode(self, _ids: object, *, skip_special_tokens: bool) -> str:
                return "vineyard panorama"

        class FakeBlipModel:
            @classmethod
            def from_pretrained(cls, _name: str):
                return cls()

            def generate(self, **_kwargs) -> list[list[int]]:
                return [[1, 2, 3]]

        image_extract = load_module(
            "test_image_extract_module",
            IMAGE_EXTRACT_PATH,
            stub_modules={
                "PIL": types.SimpleNamespace(Image=FakeImageModule),
                "pytesseract": types.SimpleNamespace(
                    image_to_string=lambda _img: "  OCR text  "
                ),
                "transformers": types.SimpleNamespace(
                    BlipForConditionalGeneration=FakeBlipModel,
                    BlipProcessor=FakeBlipProcessor,
                ),
                "torch": types.SimpleNamespace(),
            },
        )
        file_discovery = load_ihv_source_module(
            "test_image_file_discovery_module",
            "file_discovery.py",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            visible = root / "frame.png"
            visible.write_bytes(b"image")
            hidden_dir = root / ".hidden"
            hidden_dir.mkdir()
            (hidden_dir / "ignored.jpg").write_bytes(b"image")
            macos_dir = root / "__MACOSX"
            macos_dir.mkdir()
            (macos_dir / "ignored.png").write_bytes(b"image")
            (root / "._sidecar.png").write_bytes(b"image")

            metadata = image_extract.extract_image_metadata(visible)
            ocr_text = image_extract.extract_ocr_text(visible)
            caption = image_extract.generate_caption_local(visible)
            text_record = image_extract.extract_image_text(
                visible,
                use_ocr=True,
                use_caption=True,
            )
            discovered = list(
                file_discovery.iter_files_by_extensions(
                    root,
                    extensions=[".png", ".jpg"],
                )
            )
            base64_payload = image_extract.image_to_base64(visible)

            with patch.object(
                image_extract,
                "extract_ocr_text",
                side_effect=ImportError("missing"),
            ):
                no_ocr_record = image_extract.extract_image_text(visible, use_ocr=True)

            empty = root / "empty.png"
            empty.write_bytes(b"image")
            success = root / "success.png"
            success.write_bytes(b"image")

            FakeTextEmbedding = make_fake_text_embedding_class(
                vector_builder=lambda text, _index: [float(len(text)), 1.0],
            )
            FakeClient = make_recording_qdrant_client_class(deleted_collection_attr="deleted")

            class FakePointStruct:
                def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
                    self.id = id
                    self.vector = vector
                    self.payload = payload

            ensured: list[tuple[str, int]] = []
            deleted_docs: list[str] = []
            embeddings_module = load_embeddings_source_module(
                "test_image_embeddings_module",
                text_embedding=FakeTextEmbedding,
            )
            qdrant_helpers = _build_qdrant_helpers_stub(
                client_factory=lambda *, qdrant_url, timeout=None: FakeClient(
                    url=qdrant_url,
                    api_key=os.environ.get("QDRANT_API_KEY"),
                    timeout=timeout,
                ),
                ensured=ensured,
                deleted_docs=deleted_docs,
            )
            indexing_runtime = load_indexing_runtime_source_module(
                "test_image_indexing_runtime_module",
                embeddings_module=embeddings_module,
                qdrant_helpers_module=qdrant_helpers,
            )
            state_path = root / "image-state.json"

            image_indexer = load_module(
                "test_image_indexer_module",
                IMAGE_INDEXER_PATH,
                stub_modules={
                    "ihv.image_extract": image_extract,
                    "ihv.indexing_runtime": indexing_runtime,
                    "ihv.qdrant_helpers": qdrant_helpers,
                },
            )

            def fake_extract_image_text(path: Path, *, use_ocr: bool, use_caption: bool):
                del use_ocr, use_caption
                if path.name == "empty.png":
                    return types.SimpleNamespace(
                        ocr_text="",
                        caption="",
                        width=320,
                        height=160,
                        format="PNG",
                    )
                return types.SimpleNamespace(
                    ocr_text="vine row",
                    caption="north block",
                    width=320,
                    height=160,
                    format="PNG",
                )

            with (
                patch.dict(
                    os.environ,
                    {
                        "EMBEDDING_THREADS": "2",
                        "EMBEDDING_CUDA": "yes",
                        "EMBEDDING_DEVICE_IDS": "0,2",
                        "EMBEDDING_BATCH_SIZE": "1",
                        "QDRANT_API_KEY": "secret",
                    },
                    clear=False,
                ),
                patch.object(
                    image_indexer,
                    "iter_files_by_extensions",
                    return_value=[empty, success],
                ),
                patch.object(
                    image_indexer,
                    "extract_image_text",
                    side_effect=fake_extract_image_text,
                ),
            ):
                result = image_indexer.index_images(
                    images_dir=root,
                    qdrant_url="http://qdrant",
                    collection="images",
                    embedding_model="test-model",
                    state_path=state_path,
                    recreate_collection=True,
                )

            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        self.assertEqual(metadata.width, 640)
        self.assertEqual(ocr_text, "OCR text")
        self.assertEqual(caption, "vineyard panorama")
        self.assertEqual(text_record.caption, "vineyard panorama")
        self.assertIsNone(no_ocr_record.ocr_text)
        self.assertEqual(discovered, [visible])
        self.assertTrue(base64_payload)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(ensured, [("images", 2)])
        self.assertEqual(len(deleted_docs), 1)
        self.assertEqual(FakeClient.instances[0].deleted, ["images"])
        self.assertEqual(len(FakeClient.instances[0].upserts), 1)
        self.assertEqual(FakeTextEmbedding.instances[0].kwargs["device_ids"], [0, 2])
        self.assertEqual(FakeClient.instances[0].kwargs["api_key"], "secret")
        self.assertIn(
            "No text extracted",
            saved_state["docs"][empty.as_posix()]["error"],
        )

    def test_bm25_index_scores_and_normalizes(self) -> None:
        docs = [
            bm25.BM25Doc(id="1", title="Alpha", url="/a", text="alpha beta alpha"),
            bm25.BM25Doc(id="2", title="Beta", url="/b", text="beta gamma"),
        ]

        index = bm25.BM25Index(docs)
        results = index.search("alpha beta", limit=5)

        self.assertEqual(index.docs, docs)
        self.assertEqual(bm25.tokenize("Alpha, BETA!"), ["alpha", "beta"])
        self.assertEqual([doc.id for doc, _ in results], ["1", "2"])
        self.assertEqual(index.search("", limit=5), [])
        self.assertEqual(bm25.minmax_normalize([2.0, 4.0, 6.0]), [0.0, 0.5, 1.0])
        self.assertEqual(bm25.minmax_normalize([3.0, 3.0]), [0.0, 0.0])
        self.assertEqual(bm25.minmax_normalize([]), [])

    def test_chunking_helpers_cover_pages_code_and_images(self) -> None:
        pages = [
            chunking.PageRecord(
                source_path="./docs/demo.pdf",
                page_number=1,
                text="one two\n\nthree four",
                title="Demo",
            ),
            chunking.PageRecord(
                source_path="./docs/demo.pdf",
                page_number=2,
                text="five six seven",
                title="Demo",
            ),
        ]

        page_chunks = chunking.chunk_pages(
            pages,
            target_tokens=4,
            overlap_tokens=2,
            title="Demo",
            authors=["A. Author"],
            year=2026,
            language="en",
            last_modified="2026-03-13T00:00:00+00:00",
        )
        self.assertEqual(len(page_chunks), 2)
        self.assertEqual(page_chunks[0].page_start, 1)
        self.assertEqual(page_chunks[1].page_end, 2)
        self.assertEqual(
            chunking.normalize_source_path("./docs\\demo.pdf"),
            "docs/demo.pdf",
        )
        self.assertEqual(chunking.title_from_source_path("docs/demo.pdf"), "demo.pdf")
        self.assertIn("+00:00", chunking.iso_utc_from_mtime(0))

        doc_id = chunking.doc_id_for_source_path("docs/demo.pdf")
        self.assertEqual(
            chunking.chunk_id_for_doc(doc_id, 0),
            chunking.chunk_id_for_doc(doc_id, 0),
        )
        self.assertNotEqual(
            chunking.chunk_id_for_doc_kind(doc_id, kind="code", chunk_index=0),
            chunking.chunk_id_for_doc_kind(doc_id, kind="image", chunk_index=0),
        )

        code_chunks = chunking.chunk_code_symbols(
            [
                chunking.CodeSymbolRecord(
                    source_path="repo/module.py",
                    language="python",
                    module="repo.module",
                    symbol_name="demo",
                    symbol_type="function",
                    line_start=3,
                    line_end=7,
                    text="def demo():\n    return 1\n",
                )
            ],
            last_modified="2026-03-13T00:00:00+00:00",
        )
        self.assertEqual(code_chunks[0].title, "repo.module.demo")
        self.assertEqual(code_chunks[0].page_start, 3)

        image_chunks = chunking.chunk_images(
            [
                chunking.ImageTextChunk(
                    source_path="images/frame.jpg",
                    text="OCR text Caption text",
                    width=100,
                    height=50,
                    format="JPEG",
                )
            ],
            last_modified="2026-03-13T00:00:00+00:00",
        )
        self.assertEqual(image_chunks[0].title, "frame.jpg")

    def test_code_extract_reads_symbols_metadata_and_filters_files(self) -> None:
        file_discovery = load_ihv_source_module(
            "test_code_file_discovery_module",
            "file_discovery.py",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            package_dir = repo_root / "pkg"
            package_dir.mkdir()
            source_path = package_dir / "sample.py"
            source_path.write_text(
                "class Demo:\n"
                "    def method(self):\n"
                "        return 1\n\n"
                "def helper():\n"
                "    return 2\n",
                encoding="utf-8",
            )
            ignored_dir = repo_root / ".venv"
            ignored_dir.mkdir()
            (ignored_dir / "ignored.py").write_text("print('ignored')\n", encoding="utf-8")

            meta = code_extract.extract_code_metadata(source_path, repo_root=repo_root)
            symbols = code_extract.extract_python_symbols(source_path, repo_root=repo_root)
            files = list(
                file_discovery.iter_files_by_extensions(
                    repo_root,
                    extensions=[".py"],
                )
            )

        self.assertEqual(meta.language, "python")
        self.assertEqual(meta.module, "pkg.sample")
        self.assertEqual(meta.repo_path, "pkg/sample.py")
        self.assertEqual(
            {symbol.symbol_name for symbol in symbols},
            {"Demo", "method", "helper"},
        )
        symbol_types = {symbol.symbol_name: symbol.symbol_type for symbol in symbols}
        self.assertEqual(symbol_types["Demo"], "class")
        self.assertEqual(symbol_types["method"], "method")
        self.assertEqual(symbol_types["helper"], "function")
        self.assertEqual([path.name for path in files], ["sample.py"])

    def test_embeddings_helpers_batch_vectors(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda _text, index: [float(index), float(index) + 0.5],
        )

        embeddings = load_embeddings_source_module(
            "test_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )

        vectors = embeddings.embed_texts(["a", "b"], model_name="test-model")
        batches = list(
            embeddings.embed_texts_batched(
                ["a", "b", "c"],
                batch_size=2,
                model_name="test-model",
            )
        )

        self.assertEqual(vectors, [[1.0, 1.5], [2.0, 2.5]])
        self.assertEqual(len(batches), 2)
        self.assertEqual(batches[1], [[1.0, 1.5]])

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
                            "._ignored.py": {"mtime": "bad"},
                            source_path.as_posix(): {"mtime": "stale", "error": "old"},
                        },
                    }
                ),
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

    def test_mcp_server_build_server_covers_search_fetch_routes_and_auth(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda text, _index: [float(len(text)), 2.0],
            fail_on_init_call=1,
            init_exception_factory=lambda: RuntimeError("INVALID_PROTOBUF bad cache"),
        )

        fake_qdrant_models = build_fake_qdrant_model_namespace()

        def search_scroll_handler(_client, _kwargs: dict[str, object]):
            return (
                [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "text": "alpha beta",
                            "title": "Allowed child",
                            "source_path": "allowed/doc.txt",
                        },
                    )
                ],
                None,
            )

        def search_query_points_handler(client, kwargs: dict[str, object]):
            if kwargs.get("query_filter") is not None and not client.filtered_failed:
                client.filtered_failed = True
                raise FakeResponseHandlingException("timed out")
            return types.SimpleNamespace(
                points=[
                    build_fake_qdrant_hit(
                        id="child-1",
                        score=0.8,
                        payload={
                            "title": "Allowed child",
                            "source_path": "allowed/doc.txt",
                            "text": "alpha beta child",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="child-2",
                        score=0.2,
                        payload={
                            "title": "Blocked child",
                            "source_path": "blocked/doc.txt",
                            "text": "blocked result",
                        },
                    ),
                ]
            )

        def search_retrieve_handler(
            _client,
            ids: list[str],
            _kwargs: dict[str, object],
        ):
            if ids == ["child-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed child",
                            "text": "child payload",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                            "page_start": 1,
                            "page_end": 2,
                        },
                    )
                ]
            if ids == ["parent-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="parent-1",
                        payload={
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed parent",
                            "text": "parent payload",
                            "page_start": 1,
                            "page_end": 5,
                        },
                    )
                ]
            return []

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            scroll_handler=search_scroll_handler,
            query_points_handler=search_query_points_handler,
            retrieve_handler=search_retrieve_handler,
        )

        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_module",
            qdrant_models=fake_qdrant_models,
            qdrant_exceptions=types.SimpleNamespace(
                ResponseHandlingException=FakeResponseHandlingException
            ),
        )
        embeddings_module = load_embeddings_source_module(
            "test_mcp_server_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )

        mcp_server = load_mcp_server_source_module(
            "test_mcp_server_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url, timeout=None: FakeQdrantClient(
                    url=qdrant_url,
                    api_key=os.environ.get("QDRANT_API_KEY"),
                    timeout=timeout,
                ),
            ),
            retrieval_runtime_module=retrieval_runtime,
            get_http_request=lambda: FakeHTTPRequest(headers={"x-api-key": "secret"}),
        )

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch.dict(
                os.environ,
                {
                    "FASTEMBED_CACHE_PATH": temp_dir,
                    "MCP_API_KEY": "secret",
                    "MCP_ALLOWED_PATH_PREFIXES": "allowed/",
                    "RERANKING": "0",
                },
                clear=False,
            ),
        ):
            cache_root = Path(temp_dir)
            optimized = cache_root / "subdir" / "model_optimized.onnx"
            optimized.parent.mkdir(parents=True)
            optimized.write_text("bad", encoding="utf-8")

            server = mcp_server.build_server()

            search_tool = next(tool for tool in server._tools if tool.__name__ == "search")
            fetch_tool = next(tool for tool in server._tools if tool.__name__ == "fetch")
            health_route = server.routes[("/health", "GET")]
            search_route = server.routes[("/search", "GET")]

            search_payload = json.loads(search_tool("alpha")[0]["text"])
            fetch_payload = json.loads(fetch_tool("child-1")[0]["text"])
            missing_payload = json.loads(fetch_tool("missing")[0]["text"])

            unauthorized = asyncio.run(health_route(FakeHTTPRequest(headers={})))
            authorized = asyncio.run(
                health_route(FakeHTTPRequest(headers={"x-api-key": "secret"}))
            )
            search_response = asyncio.run(
                search_route(
                    FakeHTTPRequest(
                        headers={"x-api-key": "secret"},
                        query_params={"query": "alpha", "top_k": "bad"},
                    )
                )
            )

        self.assertFalse(optimized.exists())
        self.assertEqual(
            search_payload["results"],
            [{"id": "child-1", "title": "Allowed child", "url": "allowed/doc.txt"}],
        )
        self.assertEqual(fetch_payload["id"], "parent-1")
        self.assertTrue(fetch_payload["metadata"]["untrusted"])
        self.assertEqual(fetch_payload["metadata"]["tool"], "fetch")
        self.assertEqual(missing_payload["metadata"]["error"], "not_found")
        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(authorized.content, {"status": "ok"})
        self.assertEqual(search_response.content["results"][0]["id"], "child-1")

    def test_mcp_server_post_routes_middleware_and_main_cover_extra_paths(self) -> None:
        current_request: dict[str, object] = {}

        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=(
                lambda text, _index: (
                    [4.0, 1.0] if text.startswith("allowed") else [float(len(text) or 1), 0.5]
                )
            ),
        )

        fake_qdrant_models = build_fake_qdrant_model_namespace()

        def extra_scroll_handler(client, _kwargs: dict[str, object]):
            if client.scroll_call_count == 1:
                raise RuntimeError("scroll failed")
            return (
                [
                    build_fake_qdrant_hit(
                        id="kw-1",
                        payload={
                            "text": "allowed keyword text",
                            "title": "Allowed keyword",
                            "source_path": "allowed/doc.txt",
                        },
                    )
                ],
                None,
            )

        def extra_query_points_handler(_client, _kwargs: dict[str, object]):
            return types.SimpleNamespace(
                points=[
                    build_fake_qdrant_hit(
                        id="child-1",
                        score=0.8,
                        payload={
                            "title": "Allowed child",
                            "source_path": "allowed/doc.txt",
                            "text": "allowed child body",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                        },
                    ),
                    build_fake_qdrant_hit(
                        id="child-2",
                        score=0.7,
                        payload={
                            "title": "Denied child",
                            "source_path": "denied/doc.txt",
                            "text": "denied child body",
                        },
                    ),
                ]
            )

        def extra_retrieve_handler(
            _client,
            ids: list[str],
            _kwargs: dict[str, object],
        ):
            if ids == ["child-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="child-1",
                        payload={
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed child",
                            "text": "allowed child body",
                            "parent_chunk_id": "parent-1",
                            "chunk_level": "child",
                            "page_start": 1,
                            "page_end": 2,
                        },
                    )
                ]
            if ids == ["parent-1"]:
                return [
                    build_fake_qdrant_hit(
                        id="parent-1",
                        payload={
                            "source_path": "allowed/doc.txt",
                            "title": "Allowed parent",
                            "text": "allowed parent body",
                            "page_start": 1,
                            "page_end": 4,
                        },
                    )
                ]
            if ids == ["blocked"]:
                return [
                    build_fake_qdrant_hit(
                        id="blocked",
                        payload={
                            "source_path": "denied/doc.txt",
                            "title": "Denied",
                            "text": "secret",
                        },
                    )
                ]
            return []

        FakeQdrantClient = make_fake_retrieval_qdrant_client_class(
            scroll_handler=extra_scroll_handler,
            query_points_handler=extra_query_points_handler,
            retrieve_handler=extra_retrieve_handler,
        )

        retrieval_runtime = load_retrieval_runtime_source_module(
            "test_retrieval_runtime_extra_module",
            qdrant_models=fake_qdrant_models,
            qdrant_exceptions=types.SimpleNamespace(ResponseHandlingException=RuntimeError),
        )
        embeddings_module = load_embeddings_source_module(
            "test_mcp_server_extra_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )

        mcp_server = load_mcp_server_source_module(
            "test_mcp_server_extra_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=types.SimpleNamespace(
                build_qdrant_client=lambda *, qdrant_url, timeout=None: FakeQdrantClient(
                    url=qdrant_url,
                    api_key=os.environ.get("QDRANT_API_KEY"),
                    timeout=timeout,
                ),
            ),
            retrieval_runtime_module=retrieval_runtime,
            get_http_request=lambda: current_request["request"],
        )

        async def allow_next(_context: object) -> str:
            return "allowed"

        async def deny_next(_context: object) -> str:
            return "nope"

        with patch.dict(
            os.environ,
            {
                "MCP_API_KEY": "secret",
                "MCP_ALLOWED_CIDRS": "10.0.0.0/8",
                "MCP_ALLOWED_PATH_PREFIXES": "allowed/",
                "HYBRID_RETRIEVAL": "1",
                "RERANKING": "1",
                "RERANK_TOP_N": "2",
                "SEARCH_TOP_K": "3",
                "MCP_PORT": "9393",
                "MCP_SSE_PATH": "/events/",
            },
            clear=False,
        ):
            server = mcp_server.build_server()

            search_tool = next(tool for tool in server._tools if tool.__name__ == "search")
            fetch_tool = next(tool for tool in server._tools if tool.__name__ == "fetch")
            search_post = server.routes[("/search", "POST")]
            fetch_post = server.routes[("/fetch", "POST")]
            health_route = server.routes[("/health", "GET")]
            redirect_route = server.routes[("/sse", "GET")]

            current_request["request"] = FakeHTTPRequest(
                headers={"authorization": "Bearer secret"},
                client_host="10.1.2.3",
            )
            middleware_result = asyncio.run(
                server.middleware[0].on_request(
                    object(),
                    allow_next,
                )
            )
            current_request["request"] = FakeHTTPRequest(
                headers={},
                client_host="192.168.1.5",
            )
            with self.assertRaises(FakeToolError):
                asyncio.run(server.middleware[0].on_request(object(), deny_next))

            search_response = asyncio.run(
                search_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        body={"text": "allowed query", "top_k": 2},
                    )
                )
            )
            empty_response = asyncio.run(
                search_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        json_error=True,
                    )
                )
            )
            fetch_response = asyncio.run(
                fetch_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        body={"id": "child-1"},
                    )
                )
            )
            blocked_fetch = asyncio.run(
                fetch_post(
                    FakeHTTPRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        body={"id": "blocked"},
                    )
                )
            )
            denied_health = asyncio.run(
                health_route(FakeHTTPRequest(headers={}, client_host="192.168.1.5"))
            )
            redirect_response = asyncio.run(
                redirect_route(
                    FakeHTTPRequest(
                        headers={"authorization": "Bearer secret"},
                        client_host="10.1.2.3",
                        query_params={"api_key": "secret"},
                    )
                )
            )
            empty_search_payload = json.loads(search_tool("   ")[0]["text"])
            blocked_fetch_payload = json.loads(fetch_tool("blocked")[0]["text"])

            run_server = FakeFastMCP()
            with patch.object(mcp_server, "build_server", return_value=run_server):
                mcp_server.main()

        self.assertEqual(middleware_result, "allowed")
        self.assertEqual(search_response.content["results"][0]["id"], "child-1")
        self.assertEqual(len(search_response.content["results"]), 1)
        self.assertEqual(empty_response.content, {"results": []})
        self.assertEqual(fetch_response.content["id"], "parent-1")
        self.assertEqual(blocked_fetch.content["error"], "not_found")
        self.assertEqual(denied_health.status_code, 401)
        self.assertEqual(redirect_response.url, "/sse/")
        self.assertEqual(empty_search_payload["results"], [])
        self.assertEqual(blocked_fetch_payload["metadata"]["error"], "not_found")
        self.assertEqual(
            run_server.run_kwargs,
            {"transport": "sse", "host": "0.0.0.0", "port": 9393, "path": "/events/"},
        )

    def test_pdf_extract_handles_metadata_pages_and_file_iteration(self) -> None:
        class FakePage:
            def __init__(self, text: str) -> None:
                self._text = text

            def extract_text(self) -> str:
                return self._text

        class FakeReader:
            def __init__(self) -> None:
                self.metadata = {
                    "/Title": "  Demo PDF  ",
                    "/Author": "Alice; Bob",
                    "/CreationDate": "created 2024-01-01",
                }
                self.pages = [FakePage("first page"), FakePage("")]

        def fake_pdf_reader(*args, **kwargs):
            if "strict" in kwargs:
                raise TypeError("strict unsupported")
            return FakeReader()

        pdf_extract = load_module(
            "test_pdf_extract_module",
            PDF_EXTRACT_PATH,
            stub_modules={
                "pypdf": types.SimpleNamespace(PdfReader=fake_pdf_reader),
            },
        )
        file_discovery = load_ihv_source_module(
            "test_pdf_file_discovery_module",
            "file_discovery.py",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf_path = root / "paper_2025.pdf"
            pdf_path.write_bytes(b"%PDF")
            macos_dir = root / "__MACOSX"
            macos_dir.mkdir()
            (macos_dir / "ignored.pdf").write_bytes(b"%PDF")
            sidecar = root / "._sidecar.pdf"
            sidecar.write_bytes(b"%PDF")

            meta = pdf_extract.extract_pdf_metadata(pdf_path)
            pages = pdf_extract.extract_pdf_pages(pdf_path)
            discovered = list(
                file_discovery.iter_files_by_extensions(root, extensions=[".pdf"])
            )

        self.assertEqual(meta.title, "Demo PDF")
        self.assertEqual(meta.authors, ["Alice", "Bob"])
        self.assertEqual(meta.year, 2024)
        self.assertEqual([page.page_number for page in pages], [1, 2])
        self.assertEqual([page.text for page in pages], ["first page", ""])
        self.assertEqual(discovered, [pdf_path])

    def test_video_indexer_helpers_and_index_videos_work_with_stubs(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda text, _index: [float(len(text)), 1.0],
        )
        FakeClient = make_recording_qdrant_client_class(deleted_collection_attr="deleted")

        fake_image_extract = types.SimpleNamespace(
            extract_image_text=lambda *args, **kwargs: types.SimpleNamespace(
                ocr_text="readable text",
                caption="frame caption",
            )
        )
        ensured: list[tuple[str, int]] = []
        deleted_docs: list[str] = []
        fake_qdrant_helpers = _build_qdrant_helpers_stub(
            client_factory=lambda *, qdrant_url, timeout=None: FakeClient(
                url=qdrant_url,
                api_key=os.environ.get("QDRANT_API_KEY"),
                timeout=timeout,
            ),
            ensured=ensured,
            deleted_docs=deleted_docs,
        )
        embeddings_module = load_embeddings_source_module(
            "test_video_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )
        indexing_runtime = load_indexing_runtime_source_module(
            "test_video_indexing_runtime_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=fake_qdrant_helpers,
        )
        subprocess_helpers = load_ihv_source_module(
            "test_video_subprocess_helpers_module",
            "subprocess_helpers.py",
        )

        video_indexer = load_module(
            "test_video_indexer_module",
            VIDEO_INDEXER_PATH,
            stub_modules={
                "ihv.image_extract": fake_image_extract,
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": fake_qdrant_helpers,
                "ihv.subprocess_helpers": subprocess_helpers,
            },
        )

        self.assertEqual(video_indexer._format_timestamp(65.25), "01:05.25")
        self.assertEqual(video_indexer._format_timestamp(3661.0), "01:01:01.00")
        transcript_segments = video_indexer._build_segments_from_transcript(
            source_path="videos/demo.mp4",
            transcript_segments=[
                {"start": 0.0, "end": 1.0, "text": " hello "},
                {"start": 1.0, "end": 1.5, "text": "  "},
            ],
        )
        self.assertEqual(len(transcript_segments), 1)
        self.assertIn("Transcript [00:00.00-00:01.00]", transcript_segments[0].text)

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            output_dir = temp_root / "frames"
            output_dir.mkdir()
            video_path = temp_root / "demo.mp4"
            video_path.write_bytes(b"video")

            with (
                patch.object(
                    video_indexer,
                    "require_binary",
                    return_value="ffmpeg",
                ),
                patch.object(
                    video_indexer,
                    "_ffprobe_time_base",
                    return_value=0.5,
                ),
                patch.object(video_indexer, "run_process") as run_process,
            ):

                def fake_run_process(args: list[str]) -> str:
                    if str(output_dir / "keyframe_%d.jpg") in args:
                        (output_dir / "keyframe_2.jpg").write_bytes(b"img")
                        (output_dir / "keyframe_4.jpg").write_bytes(b"img")
                    return ""

                run_process.side_effect = fake_run_process
                frames = video_indexer._extract_keyframes(
                    video_path=video_path,
                    output_dir=output_dir,
                    mode="interval",
                    interval_seconds=2.0,
                    max_frames=1,
                )

            self.assertEqual(len(frames), 1)
            self.assertEqual(frames[0].t_seconds, 1.0)

            keyframe_segments = video_indexer._build_segments_from_keyframes(
                source_path=video_path.as_posix(),
                frames=[
                    video_indexer.VideoFrame(
                        path=output_dir / "keyframe_2.jpg",
                        t_seconds=1.0,
                    )
                ],
                use_ocr=True,
                use_caption=True,
            )
            self.assertEqual(len(keyframe_segments), 1)
            self.assertIn("Keyframe [00:01.00]", keyframe_segments[0].text)

            state_path = temp_root / "state.json"

            with (
                patch.object(
                    video_indexer,
                    "iter_files_by_extensions",
                    return_value=[video_path],
                ),
                patch.object(
                    video_indexer,
                    "_extract_audio",
                    return_value=None,
                ),
                patch.object(
                    video_indexer,
                    "_transcribe_with_whisper",
                    return_value=[{"start": 0.0, "end": 1.0, "text": "alpha beta"}],
                ),
                patch.object(
                    video_indexer,
                    "_extract_keyframes",
                    return_value=[
                        video_indexer.VideoFrame(
                            path=output_dir / "frame.jpg",
                            t_seconds=2.0,
                        )
                    ],
                ),
            ):
                result = video_indexer.index_videos(
                    videos_dir=temp_root,
                    qdrant_url="http://qdrant",
                    collection="videos",
                    embedding_model="test-model",
                    state_path=state_path,
                    target_tokens=50,
                    overlap_tokens=0,
                    recreate_collection=True,
                )

            saved_state = json.loads(state_path.read_text(encoding="utf-8"))

        client = FakeClient.instances[0]
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(client.deleted, ["videos"])
        self.assertEqual(ensured, [("videos", 2)])
        self.assertEqual(len(deleted_docs), 1)
        self.assertEqual(len(client.upserts), 1)
        saved_doc = next(iter(saved_state["docs"].values()))
        self.assertEqual(saved_doc["chunks"], 1)

    def test_video_indexer_covers_binary_timebase_and_skip_paths(self) -> None:
        FakeTextEmbedding = make_fake_text_embedding_class(
            vector_builder=lambda _text, _index: [],
        )
        FakeClient = make_recording_qdrant_client_class(deleted_collection_attr="deleted")

        fake_qdrant_helpers = _build_qdrant_helpers_stub(
            client_factory=lambda *, qdrant_url, timeout=None: FakeClient(
                url=qdrant_url,
                api_key=os.environ.get("QDRANT_API_KEY"),
                timeout=timeout,
            ),
        )
        embeddings_module = load_embeddings_source_module(
            "test_video_extra_embeddings_module",
            text_embedding=FakeTextEmbedding,
        )
        indexing_runtime = load_indexing_runtime_source_module(
            "test_video_extra_indexing_runtime_module",
            embeddings_module=embeddings_module,
            qdrant_helpers_module=fake_qdrant_helpers,
        )
        subprocess_helpers = load_ihv_source_module(
            "test_video_extra_subprocess_helpers_module",
            "subprocess_helpers.py",
        )

        video_indexer = load_module(
            "test_video_indexer_module_extra",
            VIDEO_INDEXER_PATH,
            stub_modules={
                "ihv.image_extract": types.SimpleNamespace(
                    extract_image_text=lambda *args, **kwargs: None
                ),
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": fake_qdrant_helpers,
                "ihv.subprocess_helpers": subprocess_helpers,
            },
        )

        with (
            patch.object(
                video_indexer,
                "require_binary",
                return_value="ffprobe",
            ),
            patch.object(
                video_indexer,
                "run_process",
                side_effect=["1/25", "not-a-fraction"],
            ),
        ):
            self.assertEqual(video_indexer._ffprobe_time_base(Path("demo.mp4")), 0.04)
            self.assertEqual(video_indexer._ffprobe_time_base(Path("demo.mp4")), 1.0)

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            video_path = temp_root / "demo.mp4"
            video_path.write_bytes(b"video")
            mtime_iso = chunking.iso_utc_from_mtime(video_path.stat().st_mtime)
            current_config = {
                "chunk_schema_version": 1,
                "embedding_model": "test-model",
                "extensions": [".mp4", ".mov", ".mkv", ".avi", ".webm"],
                "target_tokens": 300,
                "overlap_tokens": 50,
                "use_asr": False,
                "whisper_model": "base",
                "keyframe_mode": "keyframes",
                "keyframe_interval": None,
                "max_keyframes": None,
                "use_ocr": False,
                "use_caption": False,
            }
            state_path = temp_root / "state.json"
            state_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "generated_at": "2026-03-13T00:00:00+00:00",
                        "docs": {
                            video_path.as_posix(): {
                                "mtime": mtime_iso,
                                "error": None,
                            }
                        },
                        "index_config": current_config,
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch.object(
                    video_indexer,
                    "iter_files_by_extensions",
                    return_value=[video_path],
                ),
            ):
                result = video_indexer.index_videos(
                    videos_dir=temp_root,
                    qdrant_url="http://qdrant",
                    collection="videos",
                    embedding_model="test-model",
                    state_path=state_path,
                    use_asr=False,
                    use_ocr=False,
                    use_caption=False,
                )

            self.assertEqual(result["skipped"], 1)

            no_segments_state_path = temp_root / "empty-state.json"
            with (
                patch.object(
                    video_indexer,
                    "iter_files_by_extensions",
                    return_value=[video_path],
                ),
                patch.object(
                    video_indexer,
                    "_extract_keyframes",
                    return_value=[],
                ),
            ):
                result = video_indexer.index_videos(
                    videos_dir=temp_root,
                    qdrant_url="http://qdrant",
                    collection="videos",
                    embedding_model="test-model",
                    state_path=no_segments_state_path,
                    use_asr=False,
                    use_ocr=False,
                    use_caption=False,
                )

            no_segments_state = json.loads(no_segments_state_path.read_text(encoding="utf-8"))

            self.assertEqual(result["skipped"], 1)
            self.assertIn(
                "No transcript or keyframe text extracted",
                next(iter(no_segments_state["docs"].values()))["error"],
            )


if __name__ == "__main__":
    unittest.main()

"""Coverage-focused tests for moved ihv modules."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from ihv import bm25, chunking, code_extract


REPO_ROOT = Path(__file__).resolve().parents[1]
EMBEDDINGS_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "embeddings.py"
IMAGE_EXTRACT_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "image_extract.py"
IMAGE_INDEXER_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "image_indexer.py"
INDEXER_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "indexer.py"
MCP_SERVER_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "mcp_server.py"
PDF_EXTRACT_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "pdf_extract.py"
VIDEO_INDEXER_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "video_indexer.py"


def load_module(
    module_name: str,
    module_path: Path,
    *,
    stub_modules: dict[str, object] | None = None,
):
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, stub_modules or {}, clear=False):
        sys.modules[module_name] = module
        spec.loader.exec_module(module)
    return module


class _FakeVector:
    def __init__(self, values: list[float]) -> None:
        self._values = values

    def tolist(self) -> list[float]:
        return list(self._values)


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
                image_extract.iter_image_files(root, extensions=[".png", ".jpg"])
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

            class FakeTextEmbedding:
                instances: list["FakeTextEmbedding"] = []

                def __init__(self, **kwargs) -> None:
                    self.kwargs = kwargs
                    type(self).instances.append(self)

                def embed(self, texts: list[str]):
                    for text in texts:
                        yield _FakeVector([float(len(text)), 1.0])

            class FakeClient:
                instances: list["FakeClient"] = []

                def __init__(self, **kwargs) -> None:
                    self.kwargs = kwargs
                    self.deleted: list[str] = []
                    self.upserts: list[tuple[str, list[object]]] = []
                    type(self).instances.append(self)

                def delete_collection(self, collection_name: str) -> None:
                    self.deleted.append(collection_name)

                def upsert(self, collection_name: str, points: list[object]) -> None:
                    self.upserts.append((collection_name, points))

            class FakePointStruct:
                def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
                    self.id = id
                    self.vector = vector
                    self.payload = payload

            saved_states: list[dict] = []
            ensured: list[tuple[str, int]] = []
            deleted_docs: list[str] = []

            image_indexer = load_module(
                "test_image_indexer_module",
                IMAGE_INDEXER_PATH,
                stub_modules={
                    "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                    "qdrant_client": types.SimpleNamespace(QdrantClient=FakeClient),
                    "qdrant_client.http.models": types.SimpleNamespace(
                        PointStruct=FakePointStruct
                    ),
                    "ihv.image_extract": image_extract,
                    "ihv.indexer": types.SimpleNamespace(
                        _delete_doc_points=lambda _client, *, collection, doc_id: (
                            deleted_docs.append(doc_id)
                        ),
                        _ensure_collection=lambda _client, *, collection, vector_size: (
                            ensured.append((collection, vector_size))
                        ),
                        load_state=lambda *_args, **_kwargs: {"docs": {}},
                        save_state=lambda _state_path, state: saved_states.append(
                            {
                                "docs": dict(state["docs"]),
                                "index_config": dict(state.get("index_config") or {}),
                            }
                        ),
                    ),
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

            with patch.dict(
                os.environ,
                {
                    "EMBEDDING_THREADS": "2",
                    "EMBEDDING_CUDA": "yes",
                    "EMBEDDING_DEVICE_IDS": "0,2",
                    "EMBEDDING_BATCH_SIZE": "1",
                    "QDRANT_API_KEY": "secret",
                },
                clear=False,
            ), patch.object(
                image_indexer,
                "iter_image_files",
                return_value=[empty, success],
            ), patch.object(
                image_indexer,
                "extract_image_text",
                side_effect=fake_extract_image_text,
            ):
                result = image_indexer.index_images(
                    images_dir=root,
                    qdrant_url="http://qdrant",
                    collection="images",
                    embedding_model="test-model",
                    state_path=root / "image-state.json",
                    recreate_collection=True,
                )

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
            saved_states[-2]["docs"][empty.as_posix()]["error"],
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
            files = list(code_extract.iter_code_files(repo_root, extensions=[".py"]))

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
        class FakeTextEmbedding:
            def __init__(self, *, model_name: str) -> None:
                self.model_name = model_name

            def embed(self, texts: list[str]):
                for index, _text in enumerate(texts, start=1):
                    yield _FakeVector([float(index), float(index) + 0.5])

        embeddings = load_module(
            "test_embeddings_module",
            EMBEDDINGS_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
            },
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
        class FakeTextEmbedding:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs

            def embed(self, texts: list[str]):
                for index, _text in enumerate(texts, start=1):
                    yield _FakeVector([float(index), float(index) + 1.0])

        class FakeVectorParams:
            def __init__(self, *, size: int, distance: object) -> None:
                self.size = size
                self.distance = distance

        class FakeMatchValue:
            def __init__(self, *, value: str) -> None:
                self.value = value

        class FakeFieldCondition:
            def __init__(self, *, key: str, match: FakeMatchValue) -> None:
                self.key = key
                self.match = match

        class FakeFilter:
            def __init__(self, *, must: list[FakeFieldCondition]) -> None:
                self.must = must

        class FakePointStruct:
            def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
                self.id = id
                self.vector = vector
                self.payload = payload

        class FakeClient:
            instances: list["FakeClient"] = []

            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                self.created: list[tuple[str, FakeVectorParams]] = []
                self.deleted_collections: list[str] = []
                self.deleted_selectors: list[FakeFilter] = []
                self.upserts: list[tuple[str, list[FakePointStruct]]] = []
                type(self).instances.append(self)

            def get_collection(self, _collection_name: str) -> None:
                raise RuntimeError("missing")

            def create_collection(
                self,
                *,
                collection_name: str,
                vectors_config: FakeVectorParams,
            ) -> None:
                self.created.append((collection_name, vectors_config))

            def delete_collection(self, *, collection_name: str) -> None:
                self.deleted_collections.append(collection_name)

            def delete(self, *, collection_name: str, points_selector: FakeFilter) -> None:
                del collection_name
                self.deleted_selectors.append(points_selector)

            def upsert(self, *, collection_name: str, points: list[FakePointStruct]) -> None:
                self.upserts.append((collection_name, points))

        indexer = load_module(
            "test_indexer_module",
            INDEXER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    Distance=types.SimpleNamespace(COSINE="cosine"),
                    FieldCondition=FakeFieldCondition,
                    Filter=FakeFilter,
                    MatchValue=FakeMatchValue,
                    PointStruct=FakePointStruct,
                    VectorParams=FakeVectorParams,
                ),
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

            filtered_state = indexer.load_state(state_path)
            config = indexer._build_index_config(
                embedding_model="test-model",
                target_tokens=200,
                overlap_tokens=25,
                parent_target_tokens=400,
                parent_overlap_tokens=50,
            )
            indexer.save_state(state_path, filtered_state)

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
        class FakeTextEmbedding:
            init_calls = 0

            def __init__(self, **kwargs) -> None:
                type(self).init_calls += 1
                self.kwargs = kwargs
                if type(self).init_calls == 1:
                    raise RuntimeError("INVALID_PROTOBUF stale cache")

            def embed(self, texts: list[str]):
                for index, _text in enumerate(texts, start=1):
                    yield _FakeVector([float(index), float(index) + 0.25])

        class FakeVectorParams:
            def __init__(self, *, size: int, distance: object) -> None:
                self.size = size
                self.distance = distance

        class FakeMatchValue:
            def __init__(self, *, value: str) -> None:
                self.value = value

        class FakeFieldCondition:
            def __init__(self, *, key: str, match: FakeMatchValue) -> None:
                self.key = key
                self.match = match

        class FakeFilter:
            def __init__(self, *, must: list[FakeFieldCondition]) -> None:
                self.must = must

        class FakePointStruct:
            def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
                self.id = id
                self.vector = vector
                self.payload = payload

        class FakeClient:
            instances: list["FakeClient"] = []

            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                self.created: list[tuple[str, FakeVectorParams]] = []
                self.deleted_collections: list[str] = []
                self.deleted_selectors: list[FakeFilter] = []
                self.upserts: list[tuple[str, list[FakePointStruct]]] = []
                type(self).instances.append(self)

            def get_collection(self, _collection_name: str) -> None:
                raise RuntimeError("missing")

            def create_collection(
                self,
                *,
                collection_name: str,
                vectors_config: FakeVectorParams,
            ) -> None:
                self.created.append((collection_name, vectors_config))

            def delete_collection(self, *, collection_name: str) -> None:
                self.deleted_collections.append(collection_name)
                raise RuntimeError("already missing")

            def delete(self, *, collection_name: str, points_selector: FakeFilter) -> None:
                del collection_name
                self.deleted_selectors.append(points_selector)

            def upsert(self, *, collection_name: str, points: list[FakePointStruct]) -> None:
                self.upserts.append((collection_name, points))

        indexer = load_module(
            "test_indexer_papers_module",
            INDEXER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    Distance=types.SimpleNamespace(COSINE="cosine"),
                    FieldCondition=FakeFieldCondition,
                    Filter=FakeFilter,
                    MatchValue=FakeMatchValue,
                    PointStruct=FakePointStruct,
                    VectorParams=FakeVectorParams,
                ),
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

            with patch.dict(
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
            ), patch.object(
                indexer,
                "iter_pdf_files",
                return_value=[good, invalid, empty, broken, unreadable],
            ), patch.object(
                indexer,
                "extract_pdf_metadata",
                side_effect=fake_extract_pdf_metadata,
            ), patch.object(
                indexer,
                "extract_pdf_pages",
                side_effect=fake_extract_pdf_pages,
            ), patch.object(
                indexer,
                "chunk_pages",
                side_effect=fake_chunk_pages,
            ), patch("pathlib.Path.open", new=patched_path_open):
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
        class FakeTextEmbedding:
            init_calls = 0

            def __init__(self, **kwargs) -> None:
                type(self).init_calls += 1
                self.kwargs = kwargs
                if type(self).init_calls == 1:
                    raise RuntimeError("InvalidProtobuf cache")

            def embed(self, texts: list[str]):
                for index, _text in enumerate(texts, start=1):
                    yield _FakeVector([float(index), float(index) + 2.0])

        class FakeVectorParams:
            def __init__(self, *, size: int, distance: object) -> None:
                self.size = size
                self.distance = distance

        class FakeMatchValue:
            def __init__(self, *, value: str) -> None:
                self.value = value

        class FakeFieldCondition:
            def __init__(self, *, key: str, match: FakeMatchValue) -> None:
                self.key = key
                self.match = match

        class FakeFilter:
            def __init__(self, *, must: list[FakeFieldCondition]) -> None:
                self.must = must

        class FakePointStruct:
            def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
                self.id = id
                self.vector = vector
                self.payload = payload

        class FakeClient:
            instances: list["FakeClient"] = []

            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                self.deleted_collections: list[str] = []
                self.deleted_selectors: list[FakeFilter] = []
                self.created: list[tuple[str, FakeVectorParams]] = []
                self.upserts: list[tuple[str, list[FakePointStruct]]] = []
                type(self).instances.append(self)

            def get_collection(self, _collection_name: str) -> None:
                raise RuntimeError("missing")

            def create_collection(
                self,
                *,
                collection_name: str,
                vectors_config: FakeVectorParams,
            ) -> None:
                self.created.append((collection_name, vectors_config))

            def delete_collection(self, *, collection_name: str) -> None:
                self.deleted_collections.append(collection_name)

            def delete(self, *, collection_name: str, points_selector: FakeFilter) -> None:
                del collection_name
                self.deleted_selectors.append(points_selector)

            def upsert(self, *, collection_name: str, points: list[FakePointStruct]) -> None:
                self.upserts.append((collection_name, points))

        indexer = load_module(
            "test_indexer_code_edges_module",
            INDEXER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    Distance=types.SimpleNamespace(COSINE="cosine"),
                    FieldCondition=FakeFieldCondition,
                    Filter=FakeFilter,
                    MatchValue=FakeMatchValue,
                    PointStruct=FakePointStruct,
                    VectorParams=FakeVectorParams,
                ),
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
                                "mtime": indexer.iso_utc_from_mtime(skip_file.stat().st_mtime),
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

            with patch.dict(
                os.environ,
                {
                    "FASTEMBED_CACHE_PATH": str(cache_root),
                    "EMBEDDING_BATCH_SIZE": "1",
                    "QDRANT_API_KEY": "code-secret",
                },
                clear=False,
            ), patch.object(
                indexer,
                "iter_code_files",
                return_value=[skip_file, unsupported, empty, boom, good],
            ), patch.object(
                indexer,
                "extract_code_metadata",
                side_effect=fake_extract_code_metadata,
            ), patch.object(
                indexer,
                "extract_python_symbols",
                side_effect=fake_extract_python_symbols,
            ), patch.object(
                indexer,
                "chunk_code_symbols",
                side_effect=fake_chunk_code_symbols,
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
        class FakeToolError(RuntimeError):
            pass

        class FakeResponse:
            def __init__(self, content: object = None, status_code: int = 200) -> None:
                self.content = content
                self.status_code = status_code

        class FakeJSONResponse(FakeResponse):
            pass

        class FakeRedirectResponse(FakeResponse):
            def __init__(self, *, url: str, status_code: int) -> None:
                super().__init__(content=None, status_code=status_code)
                self.url = url

        class FakeRequest:
            def __init__(
                self,
                *,
                method: str = "GET",
                headers: dict[str, str] | None = None,
                query_params: dict[str, object] | None = None,
                body: dict[str, object] | None = None,
                client_host: str = "127.0.0.1",
            ) -> None:
                self.method = method
                self.headers = headers or {}
                self.query_params = query_params or {}
                self._body = body or {}
                self.client = types.SimpleNamespace(host=client_host)

            async def json(self) -> dict[str, object]:
                return self._body

        class FakeFastMCP:
            def __init__(
                self,
                *_args,
                middleware: list[object] | None = None,
                **_kwargs,
            ) -> None:
                self.middleware = middleware or []
                self.routes: dict[tuple[str, str], object] = {}
                self._tools: list[object] = []

            def custom_route(self, path: str, *, methods: list[str], include_in_schema: bool):
                del include_in_schema

                def decorator(func):
                    for method in methods:
                        self.routes[(path, method)] = func
                    return func

                return decorator

            def tool(self):
                def decorator(func):
                    func.name = func.__name__
                    self._tools.append(func)
                    return func

                return decorator

            def run(self, **kwargs) -> None:
                self.run_kwargs = kwargs

        class FakeTextEmbedding:
            init_calls = 0

            def __init__(self, **kwargs) -> None:
                type(self).init_calls += 1
                self.kwargs = kwargs
                if type(self).init_calls == 1:
                    raise RuntimeError("INVALID_PROTOBUF bad cache")

            def embed(self, texts: list[str]):
                for text in texts:
                    yield _FakeVector([float(len(text)), 2.0])

        class FakeFilter:
            def __init__(self, *, must: list[object]) -> None:
                self.must = must

        class FakeFieldCondition:
            def __init__(self, *, key: str, match: object) -> None:
                self.key = key
                self.match = match

        class FakeMatchValue:
            def __init__(self, *, value: object) -> None:
                self.value = value

        class FakeResponseHandlingException(Exception):
            pass

        class FakeQdrantClient:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                self.filtered_failed = False

            def scroll(self, **_kwargs):
                return (
                    [
                        types.SimpleNamespace(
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

            def query_points(self, **kwargs):
                if kwargs.get("query_filter") is not None and not self.filtered_failed:
                    self.filtered_failed = True
                    raise FakeResponseHandlingException("timed out")
                return types.SimpleNamespace(
                    points=[
                        types.SimpleNamespace(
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
                        types.SimpleNamespace(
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

            def retrieve(self, *, ids: list[str], **_kwargs):
                if ids == ["child-1"]:
                    return [
                        types.SimpleNamespace(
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
                        types.SimpleNamespace(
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

        mcp_server = load_module(
            "test_mcp_server_module",
            MCP_SERVER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "fastmcp": types.SimpleNamespace(FastMCP=FakeFastMCP),
                "fastmcp.exceptions": types.SimpleNamespace(ToolError=FakeToolError),
                "fastmcp.server.dependencies": types.SimpleNamespace(
                    get_http_request=lambda: FakeRequest(headers={"x-api-key": "secret"})
                ),
                "fastmcp.server.middleware": types.SimpleNamespace(
                    Middleware=object,
                    MiddlewareContext=object,
                ),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeQdrantClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    FieldCondition=FakeFieldCondition,
                    Filter=FakeFilter,
                    MatchValue=FakeMatchValue,
                ),
                "qdrant_client.http.exceptions": types.SimpleNamespace(
                    ResponseHandlingException=FakeResponseHandlingException
                ),
                "starlette.requests": types.SimpleNamespace(Request=FakeRequest),
                "starlette.responses": types.SimpleNamespace(
                    JSONResponse=FakeJSONResponse,
                    RedirectResponse=FakeRedirectResponse,
                    Response=FakeResponse,
                ),
            },
        )

        with tempfile.TemporaryDirectory() as temp_dir, patch.dict(
            os.environ,
            {
                "FASTEMBED_CACHE_PATH": temp_dir,
                "MCP_API_KEY": "secret",
                "MCP_ALLOWED_PATH_PREFIXES": "allowed/",
                "RERANKING": "0",
            },
            clear=False,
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

            unauthorized = asyncio.run(health_route(FakeRequest(headers={})))
            authorized = asyncio.run(
                health_route(FakeRequest(headers={"x-api-key": "secret"}))
            )
            search_response = asyncio.run(
                search_route(
                    FakeRequest(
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

        class FakeToolError(RuntimeError):
            pass

        class FakeResponse:
            def __init__(self, content: object = None, status_code: int = 200) -> None:
                self.content = content
                self.status_code = status_code

        class FakeJSONResponse(FakeResponse):
            pass

        class FakeRedirectResponse(FakeResponse):
            def __init__(self, *, url: str, status_code: int) -> None:
                super().__init__(content=None, status_code=status_code)
                self.url = url

        class FakeRequest:
            def __init__(
                self,
                *,
                method: str = "GET",
                headers: dict[str, str] | None = None,
                query_params: dict[str, object] | None = None,
                body: dict[str, object] | None = None,
                client_host: str = "10.1.2.3",
                json_error: bool = False,
            ) -> None:
                self.method = method
                self.headers = headers or {}
                self.query_params = query_params or {}
                self._body = body or {}
                self._json_error = json_error
                self.client = types.SimpleNamespace(host=client_host)

            async def json(self) -> dict[str, object]:
                if self._json_error:
                    raise ValueError("bad json")
                return self._body

        class FakeFastMCP:
            def __init__(
                self,
                *_args,
                middleware: list[object] | None = None,
                **_kwargs,
            ) -> None:
                self.middleware = middleware or []
                self.routes: dict[tuple[str, str], object] = {}
                self._tools: list[object] = []
                self.run_kwargs: dict[str, object] | None = None

            def custom_route(self, path: str, *, methods: list[str], include_in_schema: bool):
                del include_in_schema

                def decorator(func):
                    for method in methods:
                        self.routes[(path, method)] = func
                    return func

                return decorator

            def tool(self):
                def decorator(func):
                    func.name = func.__name__
                    self._tools.append(func)
                    return func

                return decorator

            def run(self, **kwargs) -> None:
                self.run_kwargs = kwargs

        class FakeTextEmbedding:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs

            def embed(self, texts: list[str]):
                for text in texts:
                    if text.startswith("allowed"):
                        yield _FakeVector([4.0, 1.0])
                    else:
                        yield _FakeVector([float(len(text) or 1), 0.5])

        class FakeFilter:
            def __init__(self, *, must: list[object]) -> None:
                self.must = must

        class FakeFieldCondition:
            def __init__(self, *, key: str, match: object) -> None:
                self.key = key
                self.match = match

        class FakeMatchValue:
            def __init__(self, *, value: object) -> None:
                self.value = value

        class FakeQdrantClient:
            instances: list["FakeQdrantClient"] = []

            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                self.scroll_calls = 0
                type(self).instances.append(self)

            def scroll(self, **_kwargs):
                self.scroll_calls += 1
                if self.scroll_calls == 1:
                    raise RuntimeError("scroll failed")
                return (
                    [
                        types.SimpleNamespace(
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

            def query_points(self, **_kwargs):
                return types.SimpleNamespace(
                    points=[
                        types.SimpleNamespace(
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
                        types.SimpleNamespace(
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

            def retrieve(self, *, ids: list[str], **_kwargs):
                if ids == ["child-1"]:
                    return [
                        types.SimpleNamespace(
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
                        types.SimpleNamespace(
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
                        types.SimpleNamespace(
                            id="blocked",
                            payload={
                                "source_path": "denied/doc.txt",
                                "title": "Denied",
                                "text": "secret",
                            },
                        )
                    ]
                return []

        mcp_server = load_module(
            "test_mcp_server_extra_module",
            MCP_SERVER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "fastmcp": types.SimpleNamespace(FastMCP=FakeFastMCP),
                "fastmcp.exceptions": types.SimpleNamespace(ToolError=FakeToolError),
                "fastmcp.server.dependencies": types.SimpleNamespace(
                    get_http_request=lambda: current_request["request"]
                ),
                "fastmcp.server.middleware": types.SimpleNamespace(
                    Middleware=object,
                    MiddlewareContext=object,
                ),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeQdrantClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    FieldCondition=FakeFieldCondition,
                    Filter=FakeFilter,
                    MatchValue=FakeMatchValue,
                ),
                "qdrant_client.http.exceptions": types.SimpleNamespace(
                    ResponseHandlingException=RuntimeError
                ),
                "starlette.requests": types.SimpleNamespace(Request=FakeRequest),
                "starlette.responses": types.SimpleNamespace(
                    JSONResponse=FakeJSONResponse,
                    RedirectResponse=FakeRedirectResponse,
                    Response=FakeResponse,
                ),
            },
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

            current_request["request"] = FakeRequest(
                headers={"authorization": "Bearer secret"}
            )
            middleware_result = asyncio.run(
                server.middleware[0].on_request(
                    object(),
                    allow_next,
                )
            )
            current_request["request"] = FakeRequest(headers={}, client_host="192.168.1.5")
            with self.assertRaises(FakeToolError):
                asyncio.run(server.middleware[0].on_request(object(), deny_next))

            search_response = asyncio.run(
                search_post(
                    FakeRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        body={"text": "allowed query", "top_k": 2},
                    )
                )
            )
            empty_response = asyncio.run(
                search_post(
                    FakeRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        json_error=True,
                    )
                )
            )
            fetch_response = asyncio.run(
                fetch_post(
                    FakeRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        body={"id": "child-1"},
                    )
                )
            )
            blocked_fetch = asyncio.run(
                fetch_post(
                    FakeRequest(
                        method="POST",
                        headers={"authorization": "Bearer secret"},
                        body={"id": "blocked"},
                    )
                )
            )
            denied_health = asyncio.run(
                health_route(FakeRequest(headers={}, client_host="192.168.1.5"))
            )
            redirect_response = asyncio.run(
                redirect_route(
                    FakeRequest(
                        headers={"authorization": "Bearer secret"},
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
            discovered = list(pdf_extract.iter_pdf_files(root))

        self.assertEqual(meta.title, "Demo PDF")
        self.assertEqual(meta.authors, ["Alice", "Bob"])
        self.assertEqual(meta.year, 2024)
        self.assertEqual([page.page_number for page in pages], [1, 2])
        self.assertEqual([page.text for page in pages], ["first page", ""])
        self.assertEqual(discovered, [pdf_path])

    def test_video_indexer_helpers_and_index_videos_work_with_stubs(self) -> None:
        class FakeTextEmbedding:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs

            def embed(self, texts: list[str]):
                for text in texts:
                    yield _FakeVector([float(len(text)), 1.0])

        class FakeClient:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs
                self.deleted: list[str] = []
                self.upserts: list[tuple[str, list[object]]] = []

            def delete_collection(self, collection_name: str) -> None:
                self.deleted.append(collection_name)

            def upsert(self, collection_name: str, points: list[object]) -> None:
                self.upserts.append((collection_name, points))

        class FakePointStruct:
            def __init__(self, *, id: str, vector: list[float], payload: dict) -> None:
                self.id = id
                self.vector = vector
                self.payload = payload

        fake_image_extract = types.SimpleNamespace(
            extract_image_text=lambda *args, **kwargs: types.SimpleNamespace(
                ocr_text="readable text",
                caption="frame caption",
            )
        )
        fake_indexer = types.SimpleNamespace(
            _delete_doc_points=lambda *args, **kwargs: None,
            _ensure_collection=lambda *args, **kwargs: None,
            load_state=lambda *_args, **_kwargs: {"docs": {}},
            save_state=lambda *_args, **_kwargs: None,
        )

        video_indexer = load_module(
            "test_video_indexer_module",
            VIDEO_INDEXER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    PointStruct=FakePointStruct
                ),
                "ihv.image_extract": fake_image_extract,
                "ihv.indexer": fake_indexer,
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

            with patch.object(
                video_indexer,
                "_require_binary",
                return_value="ffmpeg",
            ), patch.object(
                video_indexer,
                "_ffprobe_time_base",
                return_value=0.5,
            ), patch.object(video_indexer, "_run_process") as run_process:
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

            saved_states: list[dict] = []
            ensured: list[tuple[str, int]] = []
            deleted_docs: list[str] = []

            def fake_save_state(_state_path: Path, state: dict) -> None:
                saved_states.append(
                    {
                        "docs": dict(state["docs"]),
                        "index_config": dict(state["index_config"]),
                    }
                )

            fake_client = FakeClient(url="http://qdrant", api_key=None)

            with patch.object(
                video_indexer,
                "iter_video_files",
                return_value=[video_path],
            ), patch.object(
                video_indexer,
                "QdrantClient",
                return_value=fake_client,
            ), patch.object(
                video_indexer,
                "save_state",
                side_effect=fake_save_state,
            ), patch.object(
                video_indexer,
                "load_state",
                return_value={"docs": {}},
            ), patch.object(
                video_indexer,
                "_extract_audio",
                return_value=None,
            ), patch.object(
                video_indexer,
                "_transcribe_with_whisper",
                return_value=[{"start": 0.0, "end": 1.0, "text": "alpha beta"}],
            ), patch.object(
                video_indexer,
                "_extract_keyframes",
                return_value=[
                    video_indexer.VideoFrame(
                        path=output_dir / "frame.jpg",
                        t_seconds=2.0,
                    )
                ],
            ), patch.object(
                video_indexer,
                "_ensure_collection",
                side_effect=lambda client, collection, vector_size: ensured.append(
                    (collection, vector_size)
                ),
            ), patch.object(
                video_indexer,
                "_delete_doc_points",
                side_effect=lambda client, collection, doc_id: deleted_docs.append(doc_id),
            ):
                result = video_indexer.index_videos(
                    videos_dir=temp_root,
                    qdrant_url="http://qdrant",
                    collection="videos",
                    embedding_model="test-model",
                    state_path=temp_root / "state.json",
                    target_tokens=50,
                    overlap_tokens=0,
                    recreate_collection=True,
                )

        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(fake_client.deleted, ["videos"])
        self.assertEqual(ensured, [("videos", 2)])
        self.assertEqual(len(deleted_docs), 1)
        self.assertEqual(len(fake_client.upserts), 1)
        self.assertTrue(saved_states)
        saved_doc = next(iter(saved_states[-1]["docs"].values()))
        self.assertEqual(saved_doc["chunks"], 1)

    def test_video_indexer_covers_binary_timebase_and_skip_paths(self) -> None:
        class FakeTextEmbedding:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs

            def embed(self, texts: list[str]):
                return iter(())

        class FakeClient:
            def __init__(self, **kwargs) -> None:
                self.kwargs = kwargs

            def delete_collection(self, collection_name: str) -> None:
                return None

        video_indexer = load_module(
            "test_video_indexer_module_extra",
            VIDEO_INDEXER_PATH,
            stub_modules={
                "fastembed": types.SimpleNamespace(TextEmbedding=FakeTextEmbedding),
                "qdrant_client": types.SimpleNamespace(QdrantClient=FakeClient),
                "qdrant_client.http.models": types.SimpleNamespace(
                    PointStruct=object
                ),
                "ihv.image_extract": types.SimpleNamespace(
                    extract_image_text=lambda *args, **kwargs: None
                ),
                "ihv.indexer": types.SimpleNamespace(
                    _delete_doc_points=lambda *args, **kwargs: None,
                    _ensure_collection=lambda *args, **kwargs: None,
                    load_state=lambda *_args, **_kwargs: {"docs": {}},
                    save_state=lambda *_args, **_kwargs: None,
                ),
            },
        )

        with patch.object(video_indexer.shutil, "which", return_value=None):
            with self.assertRaises(FileNotFoundError):
                video_indexer._require_binary("ffmpeg")

        with patch.object(video_indexer.subprocess, "run") as run_process:
            run_process.return_value = types.SimpleNamespace(stdout="ok\n")
            self.assertEqual(video_indexer._run_process(["echo", "ok"]), "ok")

        with patch.object(
            video_indexer,
            "_require_binary",
            return_value="ffprobe",
        ), patch.object(
            video_indexer,
            "_run_process",
            side_effect=["1/25", "not-a-fraction"],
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
            saved_states: list[dict] = []

            with patch.object(
                video_indexer,
                "iter_video_files",
                return_value=[video_path],
            ), patch.object(
                video_indexer,
                "load_state",
                return_value={
                    "docs": {
                        video_path.as_posix(): {
                            "mtime": mtime_iso,
                            "error": None,
                        }
                    },
                    "index_config": current_config,
                },
            ), patch.object(
                video_indexer,
                "save_state",
                side_effect=lambda _state_path, state: saved_states.append(
                    state.copy()
                ),
            ):
                result = video_indexer.index_videos(
                    videos_dir=temp_root,
                    qdrant_url="http://qdrant",
                    collection="videos",
                    embedding_model="test-model",
                    state_path=temp_root / "state.json",
                    use_asr=False,
                    use_ocr=False,
                    use_caption=False,
                )

            self.assertEqual(result["skipped"], 1)

            no_segments_states: list[dict] = []
            with patch.object(
                video_indexer,
                "iter_video_files",
                return_value=[video_path],
            ), patch.object(
                video_indexer,
                "load_state",
                return_value={"docs": {}},
            ), patch.object(
                video_indexer,
                "save_state",
                side_effect=lambda _state_path, state: no_segments_states.append(
                    {"docs": dict(state["docs"])}
                ),
            ), patch.object(
                video_indexer,
                "_extract_keyframes",
                return_value=[],
            ):
                result = video_indexer.index_videos(
                    videos_dir=temp_root,
                    qdrant_url="http://qdrant",
                    collection="videos",
                    embedding_model="test-model",
                    state_path=temp_root / "state.json",
                    use_asr=False,
                    use_ocr=False,
                    use_caption=False,
                )

            self.assertEqual(result["skipped"], 1)
            self.assertIn(
                "No transcript or keyframe text extracted",
                next(iter(no_segments_states[-1]["docs"].values()))["error"],
            )


if __name__ == "__main__":
    unittest.main()

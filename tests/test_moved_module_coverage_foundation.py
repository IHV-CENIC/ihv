"""Coverage-focused tests for moved ihv foundation and image helpers."""

from __future__ import annotations

import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from ihv import bm25, code_extract
from ihv.artifact_chunking import chunk_code_symbols, chunk_images
from ihv.chunk_models import CodeSymbolRecord, ImageTextChunk, PageRecord
from ihv.chunk_utils import (
    chunk_id_for_doc,
    chunk_id_for_doc_kind,
    doc_id_for_source_path,
    iso_utc_from_mtime,
    normalize_source_path,
    title_from_source_path,
)
from ihv.page_chunking import chunk_pages
from tests.test_ihv_module_loaders import (
    load_embeddings_source_module,
    load_ihv_source_module,
    load_indexing_runtime_source_module,
)
from tests.test_ihv_test_doubles import (
    make_fake_text_embedding_class,
    make_recording_qdrant_client_class,
)
from tests.test_moved_module_coverage_test_support import (
    IMAGE_EXTRACT_PATH,
    IMAGE_INDEXER_PATH,
    build_qdrant_helpers_stub,
    load_module,
)


class MovedIhvFoundationCoverageTests(unittest.TestCase):
    """Cover the shared foundation helpers after the module split refactor."""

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

            ensured: list[tuple[str, int]] = []
            deleted_docs: list[str] = []
            embeddings_module = load_embeddings_source_module(
                "test_image_embeddings_module",
                text_embedding=FakeTextEmbedding,
            )
            qdrant_helpers = build_qdrant_helpers_stub(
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
            PageRecord(
                source_path="./docs/demo.pdf",
                page_number=1,
                text="one two\n\nthree four",
                title="Demo",
            ),
            PageRecord(
                source_path="./docs/demo.pdf",
                page_number=2,
                text="five six seven",
                title="Demo",
            ),
        ]

        page_chunks = chunk_pages(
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
            normalize_source_path("./docs\\demo.pdf"),
            "docs/demo.pdf",
        )
        self.assertEqual(title_from_source_path("docs/demo.pdf"), "demo.pdf")
        self.assertIn("+00:00", iso_utc_from_mtime(0))

        doc_id = doc_id_for_source_path("docs/demo.pdf")
        self.assertEqual(
            chunk_id_for_doc(doc_id, 0),
            chunk_id_for_doc(doc_id, 0),
        )
        self.assertNotEqual(
            chunk_id_for_doc_kind(doc_id, kind="code", chunk_index=0),
            chunk_id_for_doc_kind(doc_id, kind="image", chunk_index=0),
        )

        code_chunks = chunk_code_symbols(
            [
                CodeSymbolRecord(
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

        image_chunks = chunk_images(
            [
                ImageTextChunk(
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


if __name__ == "__main__":
    unittest.main()

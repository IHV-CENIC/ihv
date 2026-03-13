"""Coverage-focused tests for moved ihv modules."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from ihv import bm25, chunking, code_extract


REPO_ROOT = Path(__file__).resolve().parents[1]
EMBEDDINGS_PATH = REPO_ROOT / "mcp" / "src" / "ihv" / "embeddings.py"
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

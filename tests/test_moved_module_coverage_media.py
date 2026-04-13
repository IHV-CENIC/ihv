"""Coverage-focused tests for moved ihv PDF and video helpers."""

from __future__ import annotations

import json
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from ihv.chunk_utils import iso_utc_from_mtime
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
    PDF_EXTRACT_PATH,
    VIDEO_EXTRACT_PATH,
    VIDEO_INDEXER_PATH,
    build_qdrant_helpers_stub,
    load_module,
)


class MovedIhvMediaCoverageTests(unittest.TestCase):
    """Cover the split media extraction and indexing modules."""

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
        fake_qdrant_helpers = build_qdrant_helpers_stub(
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
        video_extract = load_module(
            "test_video_extract_module",
            VIDEO_EXTRACT_PATH,
            stub_modules={
                "ihv.image_extract": fake_image_extract,
                "ihv.subprocess_helpers": subprocess_helpers,
            },
        )

        video_indexer = load_module(
            "test_video_indexer_module",
            VIDEO_INDEXER_PATH,
            stub_modules={
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": fake_qdrant_helpers,
                "ihv.video_extract": video_extract,
            },
        )

        self.assertEqual(video_extract.format_timestamp(65.25), "01:05.25")
        self.assertEqual(video_extract.format_timestamp(3661.0), "01:01:01.00")
        transcript_segments = video_extract.build_transcript_segments(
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
                    video_extract,
                    "require_binary",
                    return_value="ffmpeg",
                ),
                patch.object(
                    video_extract,
                    "probe_time_base",
                    return_value=0.5,
                ),
                patch.object(video_extract, "run_process") as run_process,
            ):

                def fake_run_process(args: list[str]) -> str:
                    if str(output_dir / "keyframe_%d.jpg") in args:
                        (output_dir / "keyframe_2.jpg").write_bytes(b"img")
                        (output_dir / "keyframe_4.jpg").write_bytes(b"img")
                    return ""

                run_process.side_effect = fake_run_process
                frames = video_extract.extract_keyframes(
                    video_path=video_path,
                    output_dir=output_dir,
                    mode="interval",
                    interval_seconds=2.0,
                    max_frames=1,
                )

            self.assertEqual(len(frames), 1)
            self.assertEqual(frames[0].t_seconds, 1.0)

            keyframe_segments = video_extract.build_keyframe_segments(
                source_path=video_path.as_posix(),
                frames=[
                    video_extract.VideoFrame(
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
                    video_indexer.VIDEO_EXTRACT,
                    "extract_audio",
                    return_value=None,
                ),
                patch.object(
                    video_indexer.VIDEO_EXTRACT,
                    "transcribe_with_whisper",
                    return_value=[{"start": 0.0, "end": 1.0, "text": "alpha beta"}],
                ),
                patch.object(
                    video_indexer.VIDEO_EXTRACT,
                    "extract_keyframes",
                    return_value=[
                        video_extract.VideoFrame(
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

        fake_qdrant_helpers = build_qdrant_helpers_stub(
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
        video_extract = load_module(
            "test_video_extract_module_extra",
            VIDEO_EXTRACT_PATH,
            stub_modules={
                "ihv.image_extract": types.SimpleNamespace(
                    extract_image_text=lambda *args, **kwargs: None
                ),
                "ihv.subprocess_helpers": subprocess_helpers,
            },
        )

        video_indexer = load_module(
            "test_video_indexer_module_extra",
            VIDEO_INDEXER_PATH,
            stub_modules={
                "ihv.indexing_runtime": indexing_runtime,
                "ihv.qdrant_helpers": fake_qdrant_helpers,
                "ihv.video_extract": video_extract,
            },
        )

        with (
            patch.object(
                video_extract,
                "require_binary",
                return_value="ffprobe",
            ),
            patch.object(
                video_extract,
                "run_process",
                side_effect=["1/25", "not-a-fraction"],
            ),
        ):
            self.assertEqual(video_extract.probe_time_base(Path("demo.mp4")), 0.04)
            self.assertEqual(video_extract.probe_time_base(Path("demo.mp4")), 1.0)

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            video_path = temp_root / "demo.mp4"
            video_path.write_bytes(b"video")
            mtime_iso = iso_utc_from_mtime(video_path.stat().st_mtime)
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
                    video_indexer.VIDEO_EXTRACT,
                    "extract_keyframes",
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

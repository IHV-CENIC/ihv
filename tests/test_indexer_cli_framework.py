"""Focused regression tests for the shared indexer CLI framework."""

from __future__ import annotations

import io
import sys
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_ihv_module_loaders import load_module_from_path, repo_path


SCRIPTS_ROOT = repo_path("mcp", "scripts")
FRAMEWORK_PATH = SCRIPTS_ROOT / "indexer_cli_framework.py"


def load_script_module(
    module_name: str,
    script_name: str,
    *,
    stub_modules: dict[str, object] | None = None,
) -> object:
    """Load a script module from `mcp/scripts` with optional import stubs."""
    script_path = SCRIPTS_ROOT / script_name
    with patch.object(sys, "path", [str(SCRIPTS_ROOT), *sys.path]):
        return load_module_from_path(
            module_name,
            script_path,
            stub_modules=stub_modules,
        )


def capture_stdout(func: object) -> tuple[int, str]:
    """Execute a CLI main function and capture its stdout."""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        exit_code = func()
    return exit_code, buffer.getvalue()


class IndexerCliFrameworkTests(unittest.TestCase):
    """Exercise the shared CLI parser and summary-formatting helpers."""

    def test_framework_helpers_normalize_counts_and_reject_unknown_styles(self) -> None:
        framework = load_script_module(
            "test_indexer_cli_framework_module",
            "indexer_cli_framework.py",
        )

        self.assertIsNone(framework.positive_int_or_none(None))
        self.assertIsNone(framework.positive_int_or_none(0))
        self.assertEqual(framework.positive_int_or_none(3), 3)

        with self.assertRaisesRegex(ValueError, "Unsupported summary style"):
            framework.print_index_summary({}, style="invalid", label="bad")

    def test_index_papers_main_uses_shared_summary_and_positive_filters(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_index_papers(**kwargs):
            calls.append(kwargs)
            return {
                "processed": 2,
                "skipped": 1,
                "failed": 4,
                "collection": kwargs["collection"],
                "state_path": kwargs["state_path"],
            }

        module = load_script_module(
            "test_index_papers_cli_module",
            "index_papers.py",
            stub_modules={
                "ihv.indexer": types.SimpleNamespace(index_papers=fake_index_papers),
            },
        )

        with patch.object(
            sys,
            "argv",
            [
                "index_papers.py",
                "--papers-dir",
                "docs",
                "--collection",
                "papers",
                "--state",
                "state.json",
                "--max-files",
                "0",
                "--parent-target-tokens",
                "500",
                "--force",
            ],
        ):
            exit_code, output = capture_stdout(module.main)

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            calls,
            [
                {
                    "papers_dir": Path("docs"),
                    "qdrant_url": "http://localhost:6333",
                    "collection": "papers",
                    "embedding_model": "BAAI/bge-base-en-v1.5",
                    "target_tokens": 900,
                    "overlap_tokens": 150,
                    "parent_target_tokens": 500,
                    "parent_overlap_tokens": 0,
                    "state_path": Path("state.json"),
                    "max_files": None,
                    "force_reindex": True,
                    "recreate_collection": False,
                }
            ],
        )
        self.assertEqual(
            output,
            "Indexed PDFs: processed=2, skipped=1, collection=papers, state=state.json\n",
        )

    def test_index_code_main_shares_common_parser_and_summary(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_index_code_files(**kwargs):
            calls.append(kwargs)
            return {
                "processed": 3,
                "skipped": 2,
                "failed": 1,
                "collection": kwargs["collection"],
                "state_path": kwargs["state_path"],
            }

        module = load_script_module(
            "test_index_code_cli_module",
            "index_code.py",
            stub_modules={
                "ihv.indexer": types.SimpleNamespace(index_code_files=fake_index_code_files),
            },
        )

        with patch.object(
            sys,
            "argv",
            [
                "index_code.py",
                "--repo-root",
                "repo",
                "--extensions",
                ".py",
                ".sh",
                "--max-files",
                "4",
                "--force-reindex",
                "--recreate-collection",
            ],
        ):
            exit_code, output = capture_stdout(module.main)

        self.assertEqual(exit_code, 0)
        self.assertEqual(calls[0]["repo_root"], Path("repo"))
        self.assertEqual(calls[0]["extensions"], [".py", ".sh"])
        self.assertEqual(calls[0]["max_files"], 4)
        self.assertTrue(calls[0]["force_reindex"])
        self.assertTrue(calls[0]["recreate_collection"])
        self.assertEqual(
            output,
            "\nIndexing complete:\n"
            "  Processed: 3\n"
            "  Skipped: 2\n"
            "  Failed: 1\n"
            "  State: /Users/josephording/Downloads/ihv/data/code_index_state.json\n"
            "  Collection: ihv_code\n",
        )

    def test_index_images_main_respects_toggle_pairs(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_index_images(**kwargs):
            calls.append(kwargs)
            return {
                "processed": 5,
                "skipped": 0,
                "failed": 0,
                "collection": kwargs["collection"],
                "state_path": kwargs["state_path"],
            }

        module = load_script_module(
            "test_index_images_cli_module",
            "index_images.py",
            stub_modules={
                "ihv.image_indexer": types.SimpleNamespace(index_images=fake_index_images),
            },
        )

        with patch.object(
            sys,
            "argv",
            [
                "index_images.py",
                "--images-dir",
                "images",
                "--no-ocr",
                "--use-caption",
            ],
        ):
            exit_code, output = capture_stdout(module.main)

        self.assertEqual(exit_code, 0)
        self.assertFalse(calls[0]["use_ocr"])
        self.assertTrue(calls[0]["use_caption"])
        self.assertIsNone(calls[0]["max_files"])
        self.assertEqual(
            output,
            "\nIndexing complete:\n"
            "  Processed: 5\n"
            "  Skipped: 0\n"
            "  Failed: 0\n"
            "  State: /Users/josephording/Downloads/ihv/data/image_index_state.json\n"
            "  Collection: ihv_images\n",
        )

    def test_index_videos_main_passes_video_specific_options(self) -> None:
        calls: list[dict[str, object]] = []

        def fake_index_videos(**kwargs):
            calls.append(kwargs)
            return {
                "processed": 1,
                "skipped": 1,
                "failed": 0,
                "collection": kwargs["collection"],
                "state_path": kwargs["state_path"],
            }

        module = load_script_module(
            "test_index_videos_cli_module",
            "index_videos.py",
            stub_modules={
                "ihv.video_indexer": types.SimpleNamespace(index_videos=fake_index_videos),
            },
        )

        with patch.object(
            sys,
            "argv",
            [
                "index_videos.py",
                "--videos-dir",
                "videos",
                "--no-asr",
                "--whisper-model",
                "tiny",
                "--keyframe-mode",
                "interval",
                "--keyframe-interval",
                "3.5",
                "--max-keyframes",
                "10",
                "--no-ocr",
                "--use-caption",
                "--max-files",
                "2",
            ],
        ):
            exit_code, output = capture_stdout(module.main)

        self.assertEqual(exit_code, 0)
        self.assertEqual(calls[0]["videos_dir"], Path("videos"))
        self.assertEqual(calls[0]["target_tokens"], 300)
        self.assertEqual(calls[0]["overlap_tokens"], 50)
        self.assertFalse(calls[0]["use_asr"])
        self.assertEqual(calls[0]["whisper_model"], "tiny")
        self.assertEqual(calls[0]["keyframe_mode"], "interval")
        self.assertEqual(calls[0]["keyframe_interval"], 3.5)
        self.assertEqual(calls[0]["max_keyframes"], 10)
        self.assertFalse(calls[0]["use_ocr"])
        self.assertTrue(calls[0]["use_caption"])
        self.assertEqual(calls[0]["max_files"], 2)
        self.assertEqual(
            output,
            "\nIndexing complete:\n"
            "  Processed: 1\n"
            "  Skipped: 1\n"
            "  Failed: 0\n"
            "  State: /Users/josephording/Downloads/ihv/data/video_index_state.json\n"
            "  Collection: ihv_videos\n",
        )


if __name__ == "__main__":
    unittest.main()

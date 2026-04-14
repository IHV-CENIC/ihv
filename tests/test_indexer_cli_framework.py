"""Focused regression tests for the shared indexer CLI framework."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import types
import unittest
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

from tests.test_ihv_module_loaders import load_module_from_path, repo_path


SCRIPTS_ROOT = repo_path("mcp", "scripts")
FRAMEWORK_PATH = SCRIPTS_ROOT / "indexer_cli_framework.py"


def load_script_module(
    module_name: str,
    script_name: str,
    *,
    stub_modules: dict[str, object] | None = None,
) -> Any:
    """Load a script module from `mcp/scripts` with optional import stubs."""
    script_path = SCRIPTS_ROOT / script_name
    with patch.object(sys, "path", [str(SCRIPTS_ROOT), *sys.path]):
        return load_module_from_path(
            module_name,
            script_path,
            stub_modules=stub_modules,
        )


def capture_stdout(func: Callable[[], int]) -> tuple[int, str]:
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

    def test_ensure_mcp_src_on_path_is_idempotent_when_path_is_patched(self) -> None:
        framework = load_script_module(
            "test_indexer_cli_framework_bootstrap_module",
            "indexer_cli_framework.py",
        )

        with patch.object(framework.sys, "path", ["alpha"]):
            first = framework.ensure_mcp_src_on_path()
            second = framework.ensure_mcp_src_on_path()
            patched_path = list(framework.sys.path)

        self.assertEqual(first, framework.MCP_SRC)
        self.assertEqual(second, framework.MCP_SRC)
        self.assertEqual(patched_path[0], str(framework.MCP_SRC))
        self.assertEqual(patched_path.count(str(framework.MCP_SRC)), 1)

    def test_build_indexer_command_parser_and_run_indexer_cli_share_common_flow(self) -> None:
        framework = load_script_module(
            "test_indexer_cli_framework_runner_module",
            "indexer_cli_framework.py",
        )
        parser = framework.build_indexer_command_parser(
            "Index demo artifacts",
            path_flag="--demo-dir",
            path_help="Directory containing demo artifacts",
            path_default=Path("demo"),
            collection_default="demo_collection",
            embedding_model_default="demo-model",
            state_flag="--state-path",
            state_default=Path("data/demo_state.json"),
            state_help="Path to demo state file",
            extensions_default=[".txt"],
            extensions_help="Extensions to index",
        )
        calls: list[dict[str, object]] = []

        def fake_run_indexer(args: Any) -> dict[str, object]:
            parsed_args = cast(Any, args)
            calls.append(
                {
                    "demo_dir": parsed_args.demo_dir,
                    "extensions": parsed_args.extensions,
                    "max_files": parsed_args.max_files,
                    "force_reindex": parsed_args.force_reindex,
                    "recreate_collection": parsed_args.recreate_collection,
                }
            )
            return {
                "processed": 1,
                "skipped": 0,
                "failed": 0,
                "collection": parsed_args.collection,
                "state_path": parsed_args.state_path,
            }

        with patch.object(
            sys,
            "argv",
            [
                "demo.py",
                "--demo-dir",
                "artifacts",
                "--extensions",
                ".txt",
                ".md",
                "--max-files",
                "2",
                "--force-reindex",
                "--recreate-collection",
            ],
        ):
            exit_code, output = capture_stdout(
                lambda: framework.run_indexer_cli(
                    parser=parser,
                    run_indexer=fake_run_indexer,
                    summary_style="single-line",
                    summary_label="Indexed demo",
                )
            )

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            calls,
            [
                {
                    "demo_dir": Path("artifacts"),
                    "extensions": [".txt", ".md"],
                    "max_files": 2,
                    "force_reindex": True,
                    "recreate_collection": True,
                }
            ],
        )
        self.assertEqual(
            output,
            "Indexed demo: processed=1, skipped=0, failed=0, "
            "collection=demo_collection, state=data/demo_state.json\n",
        )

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

    def test_embed_chunks_main_uses_shared_bootstrap_and_writes_points(self) -> None:
        def fake_embed_texts(texts: list[str], *, model_name: str) -> list[list[float]]:
            self.assertEqual(model_name, "demo-model")
            return [[float(index), float(len(text))] for index, text in enumerate(texts)]

        module = load_script_module(
            "test_embed_chunks_cli_module",
            "embed_chunks.py",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            chunks_path = temp_root / "chunks.jsonl"
            out_path = temp_root / "points.jsonl"
            chunks_path.write_text(
                "".join(
                    [
                        json.dumps({"chunk_id": "a", "text": "alpha", "source_path": "a"})
                        + "\n",
                        json.dumps({"chunk_id": "b", "text": "beta beta", "source_path": "b"})
                        + "\n",
                    ]
                ),
                encoding="utf-8",
            )

            with (
                patch.dict(
                    sys.modules,
                    {"ihv.embeddings": types.SimpleNamespace(embed_texts=fake_embed_texts)},
                ),
                patch.object(
                    sys,
                    "argv",
                    [
                        "embed_chunks.py",
                        "--chunks",
                        str(chunks_path),
                        "--out",
                        str(out_path),
                        "--batch-size",
                        "1",
                        "--model",
                        "demo-model",
                    ],
                ),
            ):
                exit_code, output = capture_stdout(module.main)

            points = [
                json.loads(line)
                for line in out_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]

        self.assertEqual(exit_code, 0)
        self.assertEqual([point["id"] for point in points], ["a", "b"])
        self.assertEqual(points[0]["payload"]["doc_type"], "paper")
        self.assertIn(f"Embedded 2 chunks -> {out_path}", output)


if __name__ == "__main__":
    unittest.main()

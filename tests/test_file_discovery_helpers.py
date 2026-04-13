"""Focused tests for shared file discovery helpers."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tests.test_ihv_module_loaders import load_ihv_source_module


class FileDiscoveryHelperTests(unittest.TestCase):
    """Cover the shared file discovery helpers used by the indexers."""

    def test_iter_files_by_extensions_filters_hidden_entries_and_sorts_results(self) -> None:
        file_discovery = load_ihv_source_module(
            "test_file_discovery_module",
            "file_discovery.py",
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            pdf_path = root / "a" / "report.pdf"
            png_path = root / "images" / "frame.PNG"
            py_path = root / "pkg" / "demo.py"
            pdf_path.parent.mkdir()
            png_path.parent.mkdir()
            py_path.parent.mkdir()
            pdf_path.write_text("pdf", encoding="utf-8")
            png_path.write_text("png", encoding="utf-8")
            py_path.write_text("print('demo')\n", encoding="utf-8")

            ignored_paths = [
                root / ".hidden" / "secret.png",
                root / "__MACOSX" / "sidecar.pdf",
                root / "node_modules" / "skip.py",
                root / "build" / "artifact.pdf",
                root / "._frame.PNG",
            ]
            for ignored_path in ignored_paths:
                ignored_path.parent.mkdir(parents=True, exist_ok=True)
                ignored_path.write_text("ignored", encoding="utf-8")

            discovered = list(
                file_discovery.iter_files_by_extensions(
                    root,
                    extensions=[".pdf", ".png", ".py"],
                )
            )

        self.assertEqual(discovered, [pdf_path, png_path, py_path])

    def test_is_ignored_discovery_path_covers_hidden_and_build_artifacts(self) -> None:
        file_discovery = load_ihv_source_module(
            "test_file_discovery_ignore_module",
            "file_discovery.py",
        )

        self.assertTrue(
            file_discovery.is_ignored_discovery_path(Path("repo/.hidden/file.txt"))
        )
        self.assertTrue(file_discovery.is_ignored_discovery_path(Path("repo/build/file.txt")))
        self.assertFalse(file_discovery.is_ignored_discovery_path(Path("repo/docs/file.txt")))


if __name__ == "__main__":
    unittest.main()

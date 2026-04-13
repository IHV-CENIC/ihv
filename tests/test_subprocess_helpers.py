"""Focused tests for shared subprocess helper utilities."""

from __future__ import annotations

import types
import unittest
from unittest.mock import patch

from tests.test_ihv_module_loaders import load_ihv_source_module


class SubprocessHelperTests(unittest.TestCase):
    """Exercise the shared subprocess execution and binary lookup helpers."""

    def test_require_binary_returns_path_and_raises_when_missing(self) -> None:
        subprocess_helpers = load_ihv_source_module(
            "test_subprocess_helpers_require",
            "subprocess_helpers.py",
        )

        with patch.object(subprocess_helpers.shutil, "which", return_value="/usr/bin/ffmpeg"):
            self.assertEqual(subprocess_helpers.require_binary("ffmpeg"), "/usr/bin/ffmpeg")

        with patch.object(subprocess_helpers.shutil, "which", return_value=None):
            with self.assertRaises(FileNotFoundError):
                subprocess_helpers.require_binary("ffmpeg")

    def test_run_process_returns_stripped_stdout(self) -> None:
        subprocess_helpers = load_ihv_source_module(
            "test_subprocess_helpers_run",
            "subprocess_helpers.py",
        )

        with patch.object(subprocess_helpers.subprocess, "run") as run_process:
            run_process.return_value = types.SimpleNamespace(stdout="ok\n")
            self.assertEqual(subprocess_helpers.run_process(["echo", "ok"]), "ok")


if __name__ == "__main__":
    unittest.main()

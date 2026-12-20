"""Run each tracked Node test file outside the Better Auth package under ``node --test``.

``tests/map/better_auth/test_node_suite.py`` runs the Better Auth tests with that package's
own settings and a test database. Every other tracked ``*.test.js``, ``*.test.mjs``, or
``*.test.cjs`` file runs here, so a new Node test file joins the gate when Git tracks it.
"""

from pathlib import Path
import subprocess

import pytest

from dev.tools.python_sources import tracked_source_paths

ROOT = Path(__file__).resolve().parents[2]
NPM_PACKAGE = Path("map/better_auth")
NODE_TEST_PATTERNS = ("*.test.js", "*.test.mjs", "*.test.cjs")


def node_test_files() -> list[Path]:
    """Return the tracked Node test files outside the npm package, relative to the root."""
    paths = (
        path.relative_to(ROOT)
        for pattern in NODE_TEST_PATTERNS
        for path in tracked_source_paths(ROOT, pattern, include_tests=True)
    )
    return sorted(path for path in paths if not path.is_relative_to(NPM_PACKAGE))


NODE_TEST_FILES = node_test_files()


def test_node_test_discovery_finds_the_splat_viewer_tests() -> None:
    """Discovery finds the catalog and comment tests, so an empty list cannot pass."""
    assert Path("splat/review/review-catalog.test.mjs") in NODE_TEST_FILES
    assert Path("splat/review/comments.test.mjs") in NODE_TEST_FILES


@pytest.mark.parametrize("test_file", NODE_TEST_FILES, ids=str)
def test_node_test_file_passes(test_file: Path) -> None:
    """Each file passes under ``node --test`` from the repository root."""
    result = subprocess.run(
        ["node", "--test", str(test_file)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr

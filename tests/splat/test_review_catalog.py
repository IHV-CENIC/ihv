"""Run the Splat viewer catalog tests, which import the live catalog and its column code."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
CATALOG_TESTS = ROOT / "splat/review/review-catalog.test.mjs"


def test_review_catalog_node_tests_pass() -> None:
    """Filters, details, downloads, and short unique row names pass under node --test."""
    result = subprocess.run(
        ["node", "--test", str(CATALOG_TESTS)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr

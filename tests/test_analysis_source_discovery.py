"""Protect each analysis command's source scope while sharing Git discovery."""

from pathlib import Path
import os
import subprocess
import sys

import pytest

from dev.analysis import scan_forwarder_callers


@pytest.fixture
def source_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Stage source, test, vendor, and deleted entries in a private Git index."""

    for name in ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(name, raising=False)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    files = {
        "app.py": "def _unused():\n    return target()\n\ndef _used():\n    return target()\n",
        "tests/test_app.py": "from app import _used\n_used()\n",
        "nested/tests/example.py": "def _nested():\n    return target()\n",
        "reference/vendor.py": "def _vendor_only():\n    return target()\n",
        ".venv/venv.py": "def _venv_only():\n    return target()\n",
        "deleted.py": "pass\n",
    }
    for name, source in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-f", "."], check=True)
    (tmp_path / "deleted.py").unlink()
    return tmp_path


def run_analysis(name: str, root: Path, *arguments: str) -> str:
    """Run a direct analysis script without an inherited Python import path."""

    script = Path(__file__).resolve().parents[1] / "dev/analysis" / name
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    return subprocess.run(
        [sys.executable, str(script), *arguments],
        cwd=root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def test_private_candidates_count_test_references(source_repo: Path) -> None:
    """Root tests count as uses while only production definitions become candidates."""

    assert run_analysis("find_private_function_candidates.py", source_repo).splitlines() == [
        ".venv/venv.py:1:_venv_only",
        "app.py:1:_unused",
        "nested/tests/example.py:1:_nested",
    ]


@pytest.mark.parametrize("include_tests", [False, True])
def test_complexity_keeps_test_option_and_tolerates_invalid_sources(
    source_repo: Path, include_tests: bool
) -> None:
    """Malformed sources are omitted and nested tests retain their original scope."""

    (source_repo / "tests/test_app.py").write_text("def test_case():\n    return 1\n")
    (source_repo / "broken.py").write_text("def broken(:\n")
    subprocess.run(["git", "-C", str(source_repo), "add", "broken.py"], check=True)
    output = run_analysis(
        "function_complexity.py", source_repo, *(["--include-tests"] if include_tests else [])
    )
    assert "app.py:1:_unused" in output
    assert "nested/tests/example.py:1:_nested" in output
    assert ("tests/test_app.py:1:test_case" in output) is include_tests
    assert "venv.py" not in output
    assert "vendor.py" not in output
    assert "broken.py" not in output
    assert "deleted.py" not in output


def test_forwarder_counts_include_test_uses(
    source_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Test references prevent a used production forwarder from appearing as unused."""

    monkeypatch.setattr(
        scan_forwarder_callers, "__file__", str(source_repo / "dev/analysis/scan.py")
    )
    monkeypatch.setattr(sys, "argv", ["scan", "--max-references", "0"])
    scan_forwarder_callers.main()
    output = capsys.readouterr().out
    assert "forwarders=4" in output
    assert "forwarders_with_at_most_0_references=3" in output
    assert "app.py:1:_unused" in output
    assert "app.py:4:_used" not in output
    assert "nested/tests/example.py:1:_nested" in output
    assert ".venv/venv.py:1:_venv_only" in output

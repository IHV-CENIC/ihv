"""Check indexed source selection against a real temporary Git repository."""

from pathlib import Path
import os
import subprocess
import sys

import pytest

from dev.tools.python_sources import tracked_python_paths, tracked_source_paths
from tests.support.git_repository_support import GitRepository


def test_source_discovery_preserves_filters_order_and_missing_policy(
    tmp_path: Path, git_repository: GitRepository
) -> None:
    """Keep first-party paths in order and exclude marked files and task records.

    A folder name alone excludes nothing: ``reference`` and a nested ``tmp`` stay in.
    """

    names = [
        "a space.py",
        "b\nline.py",
        "deleted.py",
        "nested/tests/helper.py",
        "tests/test_app.py",
        "pkg/adapter.py",
        "pkg/upstream.py",
        "pkg/reference/kept.py",
        "_vendor/skip.py",
        "metadata/skip.py",
        "tmp/skip.py",
        "nested/tmp/kept.py",
        "not-python.txt",
        "tools/run.sh",
        "tmp/skip.sh",
    ]
    git_repository(
        tmp_path,
        {name: "pass\n" for name in names}
        | {
            ".gitattributes": "/pkg/upstream.py ihv-lint-exclude\n"
            "/_vendor/** ihv-lint-exclude\n"
            "/metadata/** ihv-lint-exclude\n"
        },
    )
    (tmp_path / "deleted.py").unlink()
    (tmp_path / "untracked.py").write_text("pass\n", encoding="utf-8")

    assert tracked_python_paths(tmp_path) == [
        tmp_path / "a space.py",
        tmp_path / "b\nline.py",
        tmp_path / "nested/tests/helper.py",
        tmp_path / "nested/tmp/kept.py",
        tmp_path / "pkg/adapter.py",
        tmp_path / "pkg/reference/kept.py",
    ]
    assert tracked_python_paths(tmp_path, include_tests=True, existing_only=False) == [
        tmp_path / "a space.py",
        tmp_path / "b\nline.py",
        tmp_path / "deleted.py",
        tmp_path / "nested/tests/helper.py",
        tmp_path / "nested/tmp/kept.py",
        tmp_path / "pkg/adapter.py",
        tmp_path / "pkg/reference/kept.py",
        tmp_path / "tests/test_app.py",
    ]
    assert tracked_source_paths(tmp_path, "*.sh") == [tmp_path / "tools/run.sh"]


def test_source_discovery_propagates_git_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An invalid repository cannot silently become an empty source inventory."""

    # A project-local temporary directory must not discover the parent checkout.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    with pytest.raises(subprocess.CalledProcessError):
        tracked_python_paths(tmp_path)


def test_forwarding_report_runs_as_a_standalone_script(tmp_path: Path) -> None:
    """The direct command resolves shared imports without caller path setup."""

    script = Path(__file__).resolve().parents[3] / "dev/analysis/forwarding_families.py"
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.startswith("same_owner_forwarding_families=")
    assert "cross_module_forwarding_families=" in result.stdout

"""Verify the shared clean-bash runner that shell-script tests use."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.support.shell_script_test_support import run_shell, write_executable


def test_sources_load_in_order_under_strict_mode(tmp_path: Path) -> None:
    """Load each library in order, then stop at the first failing command."""

    first = tmp_path / "first.sh"
    second = tmp_path / "second.sh"
    first.write_text('ORDER="first"\n', encoding="utf-8")
    second.write_text('ORDER="$ORDER second"\n', encoding="utf-8")

    result = run_shell(
        "printf '%s\\n' \"$ORDER\"\nfalse\nprintf 'after\\n'\n", sources=[first, second]
    )

    assert result.returncode == 1
    assert result.stdout == "first second\n"


def test_sources_reject_unset_variables_and_pipeline_failures(tmp_path: Path) -> None:
    """Run sourced snippets with ``-u`` and ``pipefail`` as well as ``-e``."""

    library = tmp_path / "empty.sh"
    library.write_text("", encoding="utf-8")

    unset = run_shell('printf "%s" "$IHV_UNSET_VALUE"\n', sources=[library])
    pipeline = run_shell("false | true\nprintf 'after\\n'\n", sources=[library])

    assert unset.returncode != 0 and "IHV_UNSET_VALUE" in unset.stderr
    assert pipeline.returncode == 1 and pipeline.stdout == ""


def test_a_library_that_fails_to_load_stops_the_run(tmp_path: Path) -> None:
    """Stop before the snippet when a library's last command fails."""

    library = tmp_path / "broken.sh"
    library.write_text("false\n", encoding="utf-8")

    result = run_shell("printf 'after\\n'\n", sources=[library])

    assert result.returncode == 1
    assert result.stdout == ""


def test_sources_quote_library_paths(tmp_path: Path) -> None:
    """Source a library whose path holds a space and a single quote."""

    library = tmp_path / "it's a dir" / "lib.sh"
    library.parent.mkdir()
    library.write_text("marker() { printf 'loaded\\n'; }\n", encoding="utf-8")

    result = run_shell("marker\n", sources=[str(library)])

    assert result.returncode == 0, result.stderr
    assert result.stdout == "loaded\n"


def test_a_snippet_without_sources_keeps_default_bash_options() -> None:
    """Add no strict mode when the caller loads no library."""

    result = run_shell("false\nprintf 'after\\n'\n")

    assert result.returncode == 0
    assert result.stdout == "after\n"


def test_cwd_and_timeout_reach_the_subprocess(tmp_path: Path) -> None:
    """Run in the given directory, and fail a run that passes its time limit."""

    result = run_shell("pwd -P\n", cwd=tmp_path)

    assert result.stdout.strip() == str(tmp_path.resolve())
    with pytest.raises(subprocess.TimeoutExpired):
        run_shell("sleep 5\n", timeout=0.2)


def test_bash_selects_the_shell_executable(tmp_path: Path) -> None:
    """Start the given executable with the clean-bash flags."""

    shell = tmp_path / "bash"
    write_executable(shell, "#!/bin/bash\nprintf '%s|' \"$@\"\n")

    result = run_shell("true", bash=shell)

    assert result.stdout == "--noprofile|--norc|-lc|true|"

"""Verify the shared clean-bash runner and the executable doubles of shell-script tests."""

from __future__ import annotations

import stat
import subprocess
from pathlib import Path

import pytest

import tests.support.shell_script_test_support as support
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


@pytest.fixture
def cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give ``write_executable`` a new cache folder for one test."""
    folder = tmp_path / "cache"
    folder.mkdir()
    monkeypatch.setattr(support, "_EXECUTABLE_CACHE", folder)
    return folder


def test_doubles_of_one_content_share_a_read_only_file(tmp_path: Path, cache: Path) -> None:
    """Link each double of one content to one read-only file, and keep each double's path."""
    script = '#!/bin/sh\nprintf "%s\\n" "$0"\n'
    first, second = tmp_path / "a" / "kubectl", tmp_path / "b" / "kubectl"
    for double in (first, second):
        double.parent.mkdir()
        write_executable(double, script)

    (shared,) = cache.iterdir()
    assert first.stat().st_ino == second.stat().st_ino == shared.stat().st_ino
    assert stat.S_IMODE(shared.stat().st_mode) == 0o555
    for double in (first, second):
        run = subprocess.run([double], capture_output=True, text=True, check=True)
        assert run.stdout == f"{double}\n"


@pytest.mark.parametrize("change", ["mode", "bytes"])
def test_a_changed_shared_file_is_not_reused(tmp_path: Path, cache: Path, change: str) -> None:
    """Write a new shared file when a test changed the mode or the bytes of the old one."""
    first, second = tmp_path / "first", tmp_path / "second"
    write_executable(first, "#!/bin/sh\nexit 0\n")
    if change == "mode":
        first.chmod(0o755)
    else:
        first.chmod(0o755)
        first.write_text("#!/bin/sh\nexit 9\n")
        first.chmod(0o555)

    write_executable(second, "#!/bin/sh\nexit 0\n")

    assert second.stat().st_ino != first.stat().st_ino
    assert second.read_text() == "#!/bin/sh\nexit 0\n"
    assert stat.S_IMODE(second.stat().st_mode) == 0o555
    assert len(list(cache.iterdir())) == 1
    assert first.read_text().endswith("exit 9\n" if change == "bytes" else "exit 0\n")


def test_a_double_written_again_leaves_the_others(tmp_path: Path, cache: Path) -> None:
    """Replace only the path that a test writes again, not the shared file of the others."""
    kept, rewritten = tmp_path / "kept", tmp_path / "rewritten"
    write_executable(kept, "#!/bin/sh\nexit 0\n")
    write_executable(rewritten, "#!/bin/sh\nexit 0\n")

    write_executable(rewritten, "#!/bin/sh\nexit 4\n")

    assert kept.read_text() == "#!/bin/sh\nexit 0\n"
    assert subprocess.run([rewritten]).returncode == 4
    assert len(list(cache.iterdir())) == 2


def test_without_a_cache_each_double_is_its_own_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outside a test session, write a plain file with mode 0o755."""
    monkeypatch.setattr(support, "_EXECUTABLE_CACHE", None)
    first, second = tmp_path / "first", tmp_path / "second"
    write_executable(first, "#!/bin/sh\n")
    write_executable(second, "#!/bin/sh\n")

    assert first.stat().st_ino != second.stat().st_ino
    assert stat.S_IMODE(first.stat().st_mode) == 0o755

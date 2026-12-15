"""Keep each Mac payload list closed under imports and installed by one installer call.

``storage/macos/payloads/<name>.list`` names the repository files that one LaunchAgent payload
imports from its installed copy. ``macos_install_source_list`` copies each listed file to the
same relative path under the scripts directory and fails when one does not arrive.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

import pytest

from dev.tools.source_closure import unstaged_imports

REPO_ROOT = Path(__file__).resolve().parents[3]
SUPPORT = REPO_ROOT / "storage/macos/install_macos_support.sh"
LISTS = sorted((REPO_ROOT / "storage/macos/payloads").glob("*.list"))


@pytest.mark.parametrize("payload_list", LISTS, ids=lambda path: path.stem)
def test_each_payload_list_names_existing_files_closed_under_imports(
    payload_list: Path,
) -> None:
    """A staged module that imports an unlisted repository module fails on the Mac only."""

    entries = payload_list.read_text(encoding="utf-8").split()

    assert entries == sorted(set(entries))
    assert [entry for entry in entries if not (REPO_ROOT / entry).is_file()] == []
    assert unstaged_imports(REPO_ROOT, entries) == set()


def test_installer_installs_each_payload_list_once() -> None:
    """Each list has one installer call, so an unused or unknown list name fails here."""

    named = re.findall(
        r'macos_install_source_list "([a-z0-9-]+)"', SUPPORT.read_text(encoding="utf-8")
    )

    assert sorted(named) == [path.stem for path in LISTS]


def test_list_installer_copies_each_file_and_names_the_missing_ones(tmp_path: Path) -> None:
    """A missing source fails the install and names the file, after the others are copied."""

    repo = tmp_path / "repo"
    payloads = repo / "storage/macos/payloads"
    payloads.mkdir(parents=True)
    (repo / "pkg").mkdir()
    (repo / "pkg/present.py").write_text("VALUE = 1\n", encoding="utf-8")
    (payloads / "demo.list").write_text("pkg/present.py\npkg/absent.py", encoding="utf-8")
    scripts = tmp_path / "scripts"
    script = (
        'MACOS_INSTALL_REPO_ROOT="$1" MACOS_INSTALL_SOURCE_DIR="$1/storage/macos" '
        'MACOS_INSTALL_SCRIPTS_DIR="$2"; source "$3"; macos_install_source_list demo'
    )

    result = subprocess.run(
        ["bash", "-c", script, "bash", str(repo), str(scripts), str(SUPPORT)],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 1
    assert result.stderr.splitlines()[-1] == (
        "ERROR: demo payload was not installed completely: pkg/absent.py"
    )
    assert (scripts / "pkg/present.py").read_text(encoding="utf-8") == "VALUE = 1\n"

"""Keep the folder tables of storage/README.md equal to the tracked files they describe."""

from __future__ import annotations

from pathlib import Path
import re
import subprocess

REPO_ROOT = Path(__file__).resolve().parents[2]
README = REPO_ROOT / "storage/README.md"


def _first_table_names(heading: str) -> set[str]:
    """Return the code names in the first column of the first table under a heading.

    A name inside a folder, such as ``payloads/<agent>.list``, counts as its folder.
    """

    text = README.read_text(encoding="utf-8")
    section = text.split(f"\n{heading}\n", 1)[1]
    lines = section.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("|"))
    rows = []
    for line in lines[start:]:
        if not line.startswith("|"):
            break
        rows.append(line)
    names = {match[1] for row in rows if (match := re.match(r"\| `([^`]+)` +\|", row))}
    return {name.split("/", 1)[0] + "/" if "/" in name else name for name in names}


def _tracked_entries(folder: str) -> set[str]:
    """Return the tracked files directly in a folder, and its subfolders with a slash."""

    paths = subprocess.check_output(
        ["git", "ls-files", "--", folder], cwd=REPO_ROOT, text=True
    ).splitlines()
    entries = set()
    for path in paths:
        name, *rest = path.removeprefix(f"{folder}/").split("/")
        entries.add(f"{name}/" if rest else name)
    return entries


def test_the_scripts_table_names_each_script_folder() -> None:
    """Each subfolder of storage/scripts has one row, and each row names a subfolder."""

    folders = {entry for entry in _tracked_entries("storage/scripts") if entry.endswith("/")}
    assert _first_table_names("## Scripts (`storage/scripts/`)") == folders


def test_the_launchagent_table_names_each_file_of_the_macos_folder() -> None:
    """Each file and subfolder of storage/macos has one row, and each row names one of them."""

    assert _first_table_names("## macOS LaunchAgents (`storage/macos/`)") == _tracked_entries(
        "storage/macos"
    )

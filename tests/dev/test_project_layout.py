"""Enforce the project roots and separate repository ownership requested by the user."""

from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
PROJECTS = {
    "vision",
    "storage",
    "sensors",
    "notebooks",
    "map",
    "k8s",
    "ingestion",
    "gis",
    "dev",
    "common",
}


def test_project_roots_contain_only_documents_and_subfolders() -> None:
    """Keep files in owner folders and allow aliases to folders in the same project."""
    paths = (
        subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
        .decode()
        .split("\0")
    )
    misplaced = [
        path.as_posix()
        for path in map(Path, paths)
        if len(path.parts) == 2
        and path.parts[0] in PROJECTS
        and path.suffix.lower() not in {".md", ".rst", ".txt"}
        and not (
            (ROOT / path).is_symlink()
            and (ROOT / path).is_dir()
            and (ROOT / path).resolve().is_relative_to(ROOT / path.parts[0])
        )
    ]
    assert not misplaced, misplaced


def test_test_cases_and_support_have_domain_folders() -> None:
    """Keep pytest configuration at the root and organize cases and helpers below it."""
    paths = (
        subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z", "--", "tests"])
        .decode()
        .split("\0")
    )
    misplaced = [
        name
        for name in paths
        if len(Path(name).parts) == 2
        and Path(name).name not in {"README.md", "conftest.py", "__init__.py"}
    ]
    assert not misplaced, misplaced


def test_standalone_repositories_have_no_local_source_copy() -> None:
    """Coder and MCP source ownership stays in their separate repositories."""
    paths = (
        subprocess.check_output(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--", "coder", "mcp"]
        )
        .decode()
        .split("\0")
    )
    assert paths == [""]


def test_readme_folder_table_names_existing_folders() -> None:
    """Every owner folder in the README folder table exists below its project root."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## Folder organization", 1)[1]
    table = section[section.index("\n| ") + 1 :].split("\n\n", 1)[0]
    rows = table.splitlines()[2:]
    missing = []
    for row in rows:
        project, owners = (cell.strip() for cell in row.strip("|").split("|"))
        root = project.strip("`")
        for owner in re.findall(r"`([^`]+/)`", owners):
            if not (ROOT / root / owner).is_dir():
                missing.append(f"{root}{owner}")
    assert rows
    assert missing == []

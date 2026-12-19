"""Discover tracked first-party sources for audits, tests, and the repository type gate."""

from __future__ import annotations

from pathlib import Path
import subprocess


# Task records under tmp/ are lint and format input, but they are not source modules.
# Several records share a file name, so Mypy cannot check them as one program.
_RECORD_ROOT = "tmp"


def tracked_python_paths(
    root: Path, *, include_tests: bool = False, existing_only: bool = True
) -> list[Path]:
    """Discover first-party Python files in Git index order.

    Args:
        root: Repository directory passed to Git and prepended to each path.
        include_tests: Include the root test suite when true. Nested test folders remain.
        existing_only: Omit missing files and non-files when true.

    Returns:
        The ``tracked_source_paths`` result for the ``*.py`` pathspec.

    Raises:
        subprocess.CalledProcessError: If Git cannot list tracked files.
        OSError: If Git cannot start.
        UnicodeDecodeError: If an indexed path cannot be decoded as UTF-8.
    """
    return tracked_source_paths(
        root, "*.py", include_tests=include_tests, existing_only=existing_only
    )


def tracked_source_paths(
    root: Path, pathspec: str, *, include_tests: bool = False, existing_only: bool = True
) -> list[Path]:
    """Discover first-party files that match one Git pathspec, in Git index order.

    Args:
        root: Repository directory passed to Git and prepended to each path.
        pathspec: Git pathspec such as ``"*.py"`` or ``"*.sh"``.
        include_tests: Include the root test suite when true. Nested test folders remain.
        existing_only: Omit missing files and non-files when true.

    Returns:
        Tracked paths without the ihv-lint-exclude Git attribute, outside the task
        records under the top ``tmp`` folder.

    Raises:
        subprocess.CalledProcessError: If Git cannot list tracked files.
        OSError: If Git cannot start.
        UnicodeDecodeError: If an indexed path cannot be decoded as UTF-8.
    """

    output = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "ls-files",
            "-z",
            "--",
            pathspec,
            ":(exclude,attr:ihv-lint-exclude)**",
        ],
        check=True,
        capture_output=True,
    ).stdout
    paths: list[Path] = []
    for raw_path in output.split(b"\0"):
        if not raw_path:
            continue
        relative = Path(raw_path.decode())
        if relative.parts[0] == _RECORD_ROOT:
            continue
        if not include_tests and relative.parts[0] == "tests":
            continue
        path = root / relative
        if not existing_only or path.is_file():
            paths.append(path)
    return paths

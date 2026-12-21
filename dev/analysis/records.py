"""Read and write the files of the analysis commands, and parse their shared options.

The commands write JSON Lines files and a manifest to one output folder. A reference names
its caller and its callee with symbol IDs, or with one of two other forms:

- ``text:<path>`` is a caller that is a text file, such as a Dockerfile, or a Python file
  of a dependent repository.
- ``?.<name>`` is a callee that is an attribute of an object of unknown type. It can be
  each symbol with that name.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Mapping, Sequence
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any

from dev.analysis.settings import DEFAULT_CONFIG, AnalysisConfig, load_config

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = 3

_TEXT = "text:"
_UNKNOWN = "?."


def text_caller(path: str) -> str:
    """Return the caller of the text file at a path, ``text:<path>``."""

    return f"{_TEXT}{path}"


def text_file(caller: str) -> str | None:
    """Return the path of a ``text:<path>`` caller, or ``None`` for a symbol ID."""

    return caller.removeprefix(_TEXT) if caller.startswith(_TEXT) else None


def unknown_attribute(name: str) -> str:
    """Return the callee of an attribute of an object of unknown type, ``?.<name>``."""

    return f"{_UNKNOWN}{name}"


def attribute_name(callee: str) -> str | None:
    """Return the name of a ``?.<name>`` callee, or ``None`` for a symbol ID."""

    return callee.removeprefix(_UNKNOWN) if callee.startswith(_UNKNOWN) else None


def source_hash(lines: Sequence[str]) -> str:
    """Return the first 16 hex digits of the SHA-256 hash of some source lines.

    ``symbols.jsonl`` holds this hash of the lines of each symbol, so a later run can
    see that the code of a symbol changed.
    """

    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def read_manifest(output_dir: Path) -> dict[str, Any]:
    """Read the manifest that ``write_index`` wrote, and check its schema version.

    Args:
        output_dir: Folder of the index files.

    Returns:
        The manifest, with the schema version, the commit, the counts, and the failures.

    Raises:
        OSError: If the manifest cannot be read.
        ValueError: If the manifest names another schema version than this code writes.
    """

    manifest: dict[str, Any] = json.loads(
        (output_dir / "manifest.json").read_text(encoding="utf-8")
    )
    if manifest.get("schema") != SCHEMA_VERSION:
        raise ValueError(
            f"{output_dir / 'manifest.json'} has schema {manifest.get('schema')}, not "
            f"{SCHEMA_VERSION}. Run python3 -m dev.analysis.code_index again."
        )
    return manifest


def read_index(output_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read the symbols and references that ``write_index`` wrote.

    Args:
        output_dir: Folder of the index files.

    Returns:
        The symbol records and the reference records.

    Raises:
        OSError: If a file cannot be read.
        ValueError: If the manifest names another schema version than this code writes.
    """

    read_manifest(output_dir)
    return read_jsonl(output_dir / "symbols.jsonl"), read_jsonl(
        output_dir / "references.jsonl"
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read the records of one JSON Lines file.

    Args:
        path: The file to read.

    Returns:
        One record for each line that is not blank.

    Raises:
        OSError: If the file cannot be read.
        json.JSONDecodeError: If a line is not valid JSON.
    """

    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def write_jsonl(
    path: Path, rows: Iterable[Mapping[str, Any]], *, append: bool = False
) -> None:
    """Write one compact JSON object for each record, one record on each line.

    Args:
        path: The file to write.
        rows: The records to write.
        append: Add the records at the end of the file. Else the file is replaced.
    """

    with path.open("a" if append else "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, separators=(",", ":")) + "\n")


def parse_command(
    argv: Sequence[str] | None,
    description: str,
    add_arguments: Callable[[argparse.ArgumentParser], None] | None = None,
) -> tuple[AnalysisConfig, Path, argparse.Namespace]:
    """Read the ``--config`` and ``--output`` options that all analysis commands take.

    Args:
        argv: Command-line arguments, or ``None`` for ``sys.argv``.
        description: The command description for ``--help``.
        add_arguments: Adds the other arguments of one command to the parser.

    Returns:
        The settings, the output folder, and all parsed arguments. The output folder is
        ``--output``, or the folder of the settings below the repository root.

    Raises:
        SystemExit: With code 2, when the settings file cannot be read or misses a setting.
    """

    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path)
    if add_arguments is not None:
        add_arguments(parser)
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except (OSError, ValueError) as error:
        parser.error(f"cannot read the settings: {error}")
    return config, args.output or ROOT / config.output_dir, args


def current_commit(root: Path) -> str:
    """Return the commit that a new index describes.

    Args:
        root: Repository root.

    Returns:
        The ``HEAD`` commit, with ``-dirty`` when tracked files have changes.

    Raises:
        subprocess.CalledProcessError: If ``git`` fails, such as outside a repository.
    """

    def git(*arguments: str) -> str:
        return subprocess.run(
            ["git", "-C", str(root), *arguments], check=True, capture_output=True, text=True
        ).stdout.strip()

    commit = git("rev-parse", "HEAD")
    return (
        f"{commit}-dirty" if git("status", "--porcelain", "--untracked-files=no") else commit
    )

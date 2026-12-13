"""Move files and folders, and rewrite every tracked reference to them.

A folder split or rename changes many paths at once. Imports, ``mock.patch`` targets, ``-m``
commands, image source lists, Dockerfile copies, CI rules, test path lists, and Markdown links
all name the old paths. This tool moves the files and rewrites those references in one pass,
so a move does not depend on a hand-made search. It skips records of the past:
``CHANGELOG.md``, ``CHANGELOG.md.bak``, ``tmp/``, ``k8s/archive/``, the recorded audits in
``tests/fixtures/operational_evidence/``, and the image qualifications in
``tests/fixtures/weather-gov-image-entrypoints.json``. Each qualification records the module
that one image digest contained, so a moved module needs a new qualification, not a rewrite.
It also skips its own code and tests, because they
name example moves such as ``GIS/`` to ``gis/``. A move of this tool needs hand edits.

Usage:
    python -m dev.tools.move_paths OLD=NEW [OLD=NEW ...]
    python -m dev.tools.move_paths --map moves.txt [--dry-run]

Each map line holds ``OLD NEW`` repository-relative paths. A line whose paths end with ``/``
moves a whole folder, untracked files included, as ``git mv`` does. A folder whose name
changes only in case, such as ``GIS/`` to ``gis/``, moves through a temporary name, so the
move also works on a file system that ignores case. Blank lines and ``#`` comments are
ignored. The tool does not change the Git index, so commit the result with the normal
workflow, and run ``ruff format`` on the rewritten Python files.

Exit behavior: exits 1 and changes nothing when a source is missing, a target exists, or an
import needs a person first. Exits 0 after a move and prints each file it rewrote. It also
prints a ``check`` line for each note: a ``__file__`` use it could not follow, an import that
keeps an old module name, and each line that still holds an old name.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from dev.tools.move_paths.plan import Move, MovePlan, parse_moves
from dev.tools.move_paths.references import residual_names, rewrite_text

SKIPPED_FILES = {"CHANGELOG.md", "CHANGELOG.md.bak"}
SKIPPED_PREFIXES = (
    "tmp/",
    "k8s/archive/",
    "tests/fixtures/operational_evidence/",
    "tests/fixtures/weather-gov-image-entrypoints.json",
    "dev/tools/move_paths/",
    "tests/dev/tools/move_paths/",
)


class MoveBlocked(Exception):
    """An import needs a person to edit it before the move can run."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


def _tracked_files(root: Path) -> list[str]:
    """List the files that Git tracks under ``root``."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.split("\0")
    return [name for name in listed if name]


def _readable_texts(root: Path, tracked: list[str]) -> dict[str, str]:
    """Read each tracked UTF-8 text file, without the records of the past."""
    texts = {}
    for name in tracked:
        if Path(name).name in SKIPPED_FILES or name.startswith(SKIPPED_PREFIXES):
            continue
        path = root / name
        if not path.is_file():
            continue
        try:
            texts[name] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
    return texts


def _check_target(source: Path, target: Path) -> None:
    """Refuse a target that exists, unless it is the source with other letter case.

    Raises:
        FileExistsError: If the target exists.
    """
    if target.exists() and not os.path.samefile(source, target):
        raise FileExistsError(str(target))


def _rename(source: Path, target: Path) -> None:
    """Rename ``source`` to ``target``, through a temporary name for a case-only change."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        hop = source.with_name(f"{source.name}.move-paths-tmp")
        source.rename(hop)
        hop.rename(target)
    else:
        source.rename(target)


def move_paths(
    root: Path, moves: list[Move], *, dry_run: bool = False
) -> tuple[list[str], list[str]]:
    """Move the files and folders, and rewrite the tracked references under ``root``.

    Args:
        root: The repository root.
        moves: The moves from :func:`parse_moves`.
        dry_run: List the files to rewrite, and change nothing.

    Returns:
        The rewritten files at their new paths, and the notes for a person.

    Raises:
        FileNotFoundError: If a source file or folder is missing.
        FileExistsError: If a target exists.
        MoveBlocked: If an import needs a person first. Nothing changes on disk then.
    """
    tracked = _tracked_files(root)
    texts = _readable_texts(root, tracked)
    for move in moves:
        source = root / move.old
        if not (source.is_dir() if move.is_folder else source.is_file()):
            raise FileNotFoundError(move.old)
        _check_target(source, root / move.new)
    plan = MovePlan.build(moves, tracked, texts)
    rewrites: dict[str, str] = {}
    problems: list[str] = []
    notes: list[str] = []
    for name, text in texts.items():
        new_text, found, file_notes = rewrite_text(text, name, plan)
        shown = plan.new_path(name)
        problems += [f"{name}: {problem}" for problem in found]
        notes += [f"{shown}: {note}" for note in file_notes]
        notes += [f"{shown}:{hit}" for hit in residual_names(new_text, name, plan)]
        if new_text != text:
            rewrites[name] = new_text
    if problems:
        raise MoveBlocked(problems)
    if not dry_run:
        for name, new_text in rewrites.items():
            (root / name).write_text(new_text, encoding="utf-8")
        for move in moves:
            _rename(root / move.old.rstrip("/"), root / move.new.rstrip("/"))
    return sorted(plan.new_path(name) for name in rewrites), notes


def main(argv: list[str] | None = None) -> int:
    """Run the command line interface."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("pairs", nargs="*", help="OLD=NEW")
    parser.add_argument("--map", type=Path, help="file with one 'OLD NEW' per line")
    parser.add_argument("--dry-run", action="store_true", help="list the files to rewrite")
    args = parser.parse_args(argv)
    map_text = args.map.read_text(encoding="utf-8") if args.map else ""
    moves = parse_moves(args.pairs, map_text)
    root = Path(
        subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True
        ).stdout.strip()
    )
    try:
        rewritten, notes = move_paths(root, moves, dry_run=args.dry_run)
    except MoveBlocked as blocked:
        for problem in blocked.problems:
            print(f"blocked {problem}", file=sys.stderr)
        return 1
    for name in rewritten:
        print(f"rewrite {name}")
    for note in notes:
        print(f"check {note}", file=sys.stderr)
    return 0

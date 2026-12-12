"""Move Python modules and rewrite every tracked reference to them.

A folder split renames many modules at once. Imports, ``mock.patch`` targets, ``-m``
commands, image source lists, test path lists, and Markdown links all name the old paths.
This tool moves the files and rewrites those references in one pass, so a split does not
depend on a hand-made search. It skips records of the past: ``CHANGELOG.md``,
``CHANGELOG.md.bak``, ``tmp/``, and ``k8s/archive/``.

Usage:
    python -m dev.tools.move_python_modules OLD.py=NEW.py [OLD.py=NEW.py ...]
    python -m dev.tools.move_python_modules --map moves.txt [--dry-run]

Each map line holds ``OLD NEW`` repository-relative ``.py`` paths. Blank lines and ``#``
comments are ignored. The tool does not change the Git index, so commit the result with the
normal workflow.

Exit behavior: exits 1 and changes nothing when a source is missing, a target exists, or an
import statement imports a moved module together with other names. Exits 0 after a move and
prints the files it rewrote and the references that need a person to check.
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

SKIPPED_FILES = {"CHANGELOG.md", "CHANGELOG.md.bak"}
SKIPPED_PREFIXES = ("tmp/", "k8s/archive/")
_MARKDOWN_SUFFIXES = {".md", ".mdx"}


@dataclass(frozen=True)
class Move:
    """One module move, as repository-relative ``.py`` paths."""

    old: str
    new: str

    @property
    def old_module(self) -> str:
        """Return the dotted module name of the old path."""
        return _module_name(self.old)

    @property
    def new_module(self) -> str:
        """Return the dotted module name of the new path."""
        return _module_name(self.new)


def _module_name(path: str) -> str:
    """Return the dotted module name of a repository-relative ``.py`` path."""
    return ".".join(Path(path).with_suffix("").parts)


class MoveBlocked(Exception):
    """An import statement needs a person to split it before the move can run."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


def parse_moves(pairs: list[str], map_text: str = "") -> list[Move]:
    """Read moves from ``OLD=NEW`` arguments and ``OLD NEW`` map lines.

    Raises:
        ValueError: If a path is not a relative ``.py`` path, or two moves share a path.
    """
    raw = [pair.split("=") for pair in pairs]
    for line in map_text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            raw.append(line.split())
    moves = []
    for item in raw:
        relative_python = all(p.endswith(".py") and not p.startswith("/") for p in item)
        if len(item) != 2 or not relative_python:
            raise ValueError(f"expected OLD.py NEW.py, got {' '.join(item)!r}")
        moves.append(Move(item[0], item[1]))
    paths = [p for move in moves for p in (move.old, move.new)]
    if len(paths) != len(set(paths)):
        raise ValueError("a path appears in more than one move")
    return moves


def _rewrite_import_from(text: str, moves: list[Move]) -> tuple[str, list[str]]:
    """Rewrite ``from PACKAGE import MODULE`` statements that import a moved module.

    Returns:
        The new text and a problem for each statement that mixes a moved module with other
        names, because that statement needs a person to split it.
    """
    by_parent = {
        (move.old_module.rpartition(".")[0], move.old_module.rpartition(".")[2]): move
        for move in moves
    }
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return text, []
    lines = text.splitlines(keepends=True)
    problems = []
    edits: list[tuple[int, int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom) or node.level or not node.module:
            continue
        hits = [alias for alias in node.names if (node.module, alias.name) in by_parent]
        if not hits:
            continue
        if len(node.names) != 1:
            problems.append(f"line {node.lineno}: split this import before the move")
            continue
        alias = hits[0]
        move = by_parent[(node.module, alias.name)]
        new_parent, _, new_name = move.new_module.rpartition(".")
        bound = alias.asname or alias.name
        suffix = "" if bound == new_name else f" as {bound}"
        line = lines[node.lineno - 1]
        indent = line[: len(line) - len(line.lstrip())]
        statement = f"{indent}from {new_parent} import {new_name}{suffix}\n"
        edits.append((node.lineno, node.end_lineno or node.lineno, statement))
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start - 1 : end] = [replacement]
    return "".join(lines), problems


def rewrite_text(text: str, path: str, moves: list[Move]) -> tuple[str, list[str]]:
    """Rewrite the references to moved modules in one file's text.

    Args:
        text: The file content.
        path: The repository-relative path of the file, which decides the rules that apply.
        moves: The module moves.

    Returns:
        The new text and the problems that need a person.
    """
    problems: list[str] = []
    if path.endswith(".py") or path.endswith(".py.fixture"):
        text, problems = _rewrite_import_from(text, moves)
    for move in sorted(moves, key=lambda m: -len(m.old)):
        text = re.sub(rf"(?<![\w.]){re.escape(move.old_module)}(?!\w)", move.new_module, text)
        text = re.sub(rf"(?<![\w.]){re.escape(move.old)}(?!\w)", move.new, text)
        if Path(path).suffix in _MARKDOWN_SUFFIXES:
            folder = os.path.dirname(path) or "."
            old_link = os.path.relpath(move.old, folder)
            new_link = os.path.relpath(move.new, folder)
            text = re.sub(rf"\]\({re.escape(old_link)}(?=[)#])", f"]({new_link}", text)
    return text, problems


def _tracked_text_files(root: Path) -> list[str]:
    """List tracked files under ``root``, without the records of the past."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.split("\0")
    return [
        name
        for name in listed
        if name
        and Path(name).name not in SKIPPED_FILES
        and not name.startswith(SKIPPED_PREFIXES)
        and (root / name).is_file()
    ]


def move_modules(
    root: Path, moves: list[Move], *, dry_run: bool = False
) -> tuple[list[str], list[str]]:
    """Move the modules and rewrite tracked references under ``root``.

    Returns:
        The rewritten files, and the moved files that use ``__file__``. A ``__file__`` path
        can depend on the folder depth, so a person checks each one.

    Raises:
        FileNotFoundError: If a source file is missing.
        FileExistsError: If a target file exists.
        MoveBlocked: If an import statement mixes a moved module with other names. Nothing
            changes on disk in that case.
    """
    for move in moves:
        if not (root / move.old).is_file():
            raise FileNotFoundError(move.old)
        if (root / move.new).exists():
            raise FileExistsError(move.new)
    rewrites: dict[str, str] = {}
    problems: list[str] = []
    for name in _tracked_text_files(root):
        try:
            text = (root / name).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new_text, found = rewrite_text(text, name, moves)
        problems += [f"{name}: {problem}" for problem in found]
        if new_text != text:
            rewrites[name] = new_text
    if problems:
        raise MoveBlocked(problems)
    if dry_run:
        return sorted(rewrites), []
    for name, new_text in rewrites.items():
        (root / name).write_text(new_text, encoding="utf-8")
    notes = []
    for move in moves:
        target = root / move.new
        target.parent.mkdir(parents=True, exist_ok=True)
        (root / move.old).rename(target)
        if "__file__" in target.read_text(encoding="utf-8"):
            notes.append(f"{move.new}: uses __file__; check paths that depend on folder depth")
    return sorted(rewrites), notes


def main(argv: list[str] | None = None) -> int:
    """Run the command line interface."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("pairs", nargs="*", help="OLD.py=NEW.py")
    parser.add_argument("--map", type=Path, help="file with one 'OLD.py NEW.py' per line")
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
        rewritten, notes = move_modules(root, moves, dry_run=args.dry_run)
    except MoveBlocked as blocked:
        for problem in blocked.problems:
            print(f"blocked {problem}", file=sys.stderr)
        return 1
    for name in rewritten:
        print(f"rewrite {name}")
    for note in notes:
        print(f"check {note}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Move Python modules and rewrite every tracked reference to them.

A folder split renames many modules at once. Imports, ``mock.patch`` targets, ``-m``
commands, image source lists, test path lists, and Markdown links all name the old paths.
This tool moves the files and rewrites those references in one pass, so a split does not
depend on a hand-made search. It skips records of the past: ``CHANGELOG.md``,
``CHANGELOG.md.bak``, ``tmp/``, ``k8s/archive/``, and the recorded audits in
``tests/fixtures/operational_evidence/``.

Usage:
    python -m dev.tools.move_python_modules OLD.py=NEW.py [OLD.py=NEW.py ...]
    python -m dev.tools.move_python_modules --map moves.txt [--dry-run]

Each map line holds ``OLD NEW`` repository-relative ``.py`` paths. Blank lines and ``#``
comments are ignored. The tool does not change the Git index, so commit the result with the
normal workflow.

A moved file keeps each ``Path(__file__).parents[N]`` on the same folder when that folder
sits above both locations, as a repository root does.

An import that names a moved module together with other names becomes one import for the
names that stay and one import for each moved module.

Exit behavior: exits 1 and changes nothing when a source is missing, a target exists, or an
import of a moved module shares a line with other code. Exits 0 after a move and
prints the files it rewrote. It also prints a ``check`` line for each ``__file__`` use it
could not adjust and for each string, comment, or document line that still names an old
module.
"""

from __future__ import annotations

import argparse
import ast
import io
import os
import re
import subprocess
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

SKIPPED_FILES = {"CHANGELOG.md", "CHANGELOG.md.bak"}
_FILE_NOTE = "uses __file__; check paths that depend on folder depth"
_FILE_PARENTS = re.compile(
    r"(Path\(__file__\)(?:\.resolve\(\)|\.absolute\(\))?\.parents\[)(\d+)(\])"
)
SKIPPED_PREFIXES = ("tmp/", "k8s/archive/", "tests/fixtures/operational_evidence/")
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
    """An import line needs a person to split it before the move can run."""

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

    A statement that also imports other names becomes one statement for the names that stay
    and one statement for each moved module. A moved module keeps its bound name, so the
    code that uses it does not change.

    Returns:
        The new text and a problem for each statement that shares a line with other code,
        because a person must split that line first.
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
        end = node.end_lineno or node.lineno
        first, last = lines[node.lineno - 1], lines[end - 1]
        if first[: node.col_offset].strip() or last[node.end_col_offset or 0 :].strip():
            problems.append(f"line {node.lineno}: split this line before the move")
            continue
        indent = first[: node.col_offset]
        statements = []
        stays = [alias for alias in node.names if alias not in hits]
        if stays:
            names = ", ".join(
                alias.name + (f" as {alias.asname}" if alias.asname else "") for alias in stays
            )
            statements.append(f"{indent}from {node.module} import {names}\n")
        for alias in hits:
            new_parent, _, new_name = by_parent[
                (node.module, alias.name)
            ].new_module.rpartition(".")
            bound = alias.asname or alias.name
            suffix = "" if bound == new_name else f" as {bound}"
            statements.append(f"{indent}from {new_parent} import {new_name}{suffix}\n")
        edits.append((node.lineno, end, "".join(statements)))
    for start, stop, replacement in sorted(edits, reverse=True):
        lines[start - 1 : stop] = [replacement]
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
        # Each pattern below contains the old file stem. Skip the regular expressions when
        # the text does not, because a large map compiles more patterns than ``re`` caches.
        if Path(move.old).stem not in text:
            continue
        text = re.sub(rf"(?<![\w.]){re.escape(move.old_module)}(?!\w)", move.new_module, text)
        text = re.sub(rf"(?<![\w.]){re.escape(move.old)}(?!\w)", move.new, text)
        if Path(path).suffix in _MARKDOWN_SUFFIXES:
            folder = os.path.dirname(path) or "."
            old_link = os.path.relpath(move.old, folder)
            new_link = os.path.relpath(move.new, folder)
            text = re.sub(rf"\]\({re.escape(old_link)}(?=[)#])", f"]({new_link}", text)
    return text, problems


def adjust_file_parents(text: str, move: Move) -> tuple[str, bool]:
    """Keep each ``Path(__file__).parents[N]`` of a moved file on the same folder.

    The index changes by the depth difference when the folder sits above both the old and
    the new location, as a repository root does.

    Returns:
        The new text, and whether a ``__file__`` use still needs a person. That is an index
        whose folder is not above the new location, or a form that this rule does not read,
        such as ``Path(__file__).parent``.
    """
    old_dirs = Path(move.old).parent.parts
    new_dirs = Path(move.new).parent.parts
    unresolved = False

    def keep_folder(match: re.Match[str]) -> str:
        nonlocal unresolved
        index = int(match.group(2))
        folder = old_dirs[: len(old_dirs) - index]
        if index > len(old_dirs) or new_dirs[: len(folder)] != folder:
            unresolved = True
            return match.group(0)
        return f"{match.group(1)}{len(new_dirs) - len(folder)}{match.group(3)}"

    text = _FILE_PARENTS.sub(keep_folder, text)
    return text, unresolved or "__file__" in _FILE_PARENTS.sub("", text)


def residual_names(text: str, path: str, stems: set[str]) -> list[str]:
    """Find old module names that remain in strings, docstrings, comments, or prose.

    Imports and dotted names are already rewritten, but a bare name such as
    ``"sorted_report import"`` in a source-text assertion is not. A negative assertion on
    such a text passes without checking anything, so a person reviews each hit.

    Returns:
        ``LINE: NAME`` for each line that names an old module stem.
    """
    if not stems:
        return []
    pattern = re.compile(rf"\b({'|'.join(sorted(map(re.escape, stems)))})\b")
    chunks: list[tuple[int, str]] = []
    if path.endswith(".py"):
        kinds = {tokenize.STRING, tokenize.COMMENT, getattr(tokenize, "FSTRING_MIDDLE", -1)}
        try:
            for token in tokenize.generate_tokens(io.StringIO(text).readline):
                if token.type in kinds:
                    chunks += [
                        (token.start[0] + offset, line)
                        for offset, line in enumerate(token.string.splitlines())
                    ]
        except (tokenize.TokenError, SyntaxError):
            chunks = list(enumerate(text.splitlines(), start=1))
    else:
        chunks = list(enumerate(text.splitlines(), start=1))
    return sorted(
        {f"{number}: {found}" for number, line in chunks for found in pattern.findall(line)},
        key=lambda hit: int(hit.split(":", 1)[0]),
    )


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
        The rewritten files, and the notes for a person: moved files whose ``__file__`` use
        the move could not adjust, and lines that still name an old module in a string,
        comment, or document.

    Raises:
        FileNotFoundError: If a source file is missing.
        FileExistsError: If a target file exists.
        MoveBlocked: If an import of a moved module shares a line with other code. Nothing
            changes on disk in that case.
    """
    for move in moves:
        if not (root / move.old).is_file():
            raise FileNotFoundError(move.old)
        if (root / move.new).exists():
            raise FileExistsError(move.new)
    rewrites: dict[str, str] = {}
    problems: list[str] = []
    notes: list[str] = []
    old_stems = {Path(m.old).stem for m in moves} - {Path(m.new).stem for m in moves}
    moved = {move.old: move for move in moves}
    for name in _tracked_text_files(root):
        try:
            text = (root / name).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new_text, found = rewrite_text(text, name, moves)
        problems += [f"{name}: {problem}" for problem in found]
        if name in moved:
            new_text, unresolved = adjust_file_parents(new_text, moved[name])
            if unresolved:
                notes.append(f"{moved[name].new}: {_FILE_NOTE}")
        shown = moved[name].new if name in moved else name
        notes += [f"{shown}:{hit}" for hit in residual_names(new_text, name, old_stems)]
        if new_text != text:
            rewrites[name] = new_text
    if problems:
        raise MoveBlocked(problems)
    if dry_run:
        return sorted(rewrites), notes
    for name, new_text in rewrites.items():
        (root / name).write_text(new_text, encoding="utf-8")
    for move in moves:
        target = root / move.new
        target.parent.mkdir(parents=True, exist_ok=True)
        (root / move.old).rename(target)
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

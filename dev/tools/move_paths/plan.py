"""Plan file and folder moves, and give every moved path, module, and folder its new name.

A plan reads the requested moves and the tracked files once. Each rewrite rule then asks the
plan for a new name, so all rules agree on one map. A folder move expands to one move for each
tracked file below it. The plan also finds each folder whose tracked files all move together
to one new folder, so a reference to that folder moves with it.
"""

from __future__ import annotations

import keyword
import posixpath
import re
from collections import Counter
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Move:
    """One requested move of a file, or of a folder when both paths end with ``/``."""

    old: str
    new: str

    @property
    def is_folder(self) -> bool:
        """Return whether this move renames a whole folder."""
        return self.old.endswith("/")


def parse_moves(pairs: list[str], map_text: str = "") -> list[Move]:
    """Read moves from ``OLD=NEW`` arguments and ``OLD NEW`` map lines.

    Blank lines and ``#`` comments in the map are ignored.

    Raises:
        ValueError: If a path is absolute or leaves the repository, a folder moves to a file,
            a Python module moves to another file type, a path appears in two moves, or a
            move touches a folder that another move renames.
    """
    raw = [pair.split("=") for pair in pairs]
    for line in map_text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            raw.append(line.split())
    moves = []
    for item in raw:
        if len(item) != 2:
            raise ValueError(f"expected OLD NEW, got {' '.join(item)!r}")
        for path in item:
            if path.startswith("/") or ".." in path.split("/") or not path.strip("/"):
                raise ValueError(f"expected a path inside the repository, got {path!r}")
        move = Move(item[0], item[1])
        if move.is_folder != move.new.endswith("/"):
            raise ValueError(f"a folder moves only to a folder: {' '.join(item)!r}")
        if move.old.endswith(".py") != move.new.endswith(".py"):
            raise ValueError(f"a Python module moves only to a .py path: {' '.join(item)!r}")
        moves.append(move)
    paths = [path.rstrip("/") for move in moves for path in (move.old, move.new)]
    if len(paths) != len(set(paths)):
        raise ValueError("a path appears in more than one move")
    for folder in (move for move in moves if move.is_folder):
        if move_inside(folder.new, folder.old):
            raise ValueError(f"a folder cannot move into itself: {folder.old} {folder.new}")
        for move in moves:
            if move is not folder and any(
                move_inside(path, root)
                for path in (move.old, move.new)
                for root in (folder.old, folder.new)
            ):
                raise ValueError(f"{move.old} touches the folder move {folder.old}")
    return moves


def move_inside(path: str, folder: str) -> bool:
    """Return whether ``path`` is ``folder`` or sits below it."""
    folder = folder.rstrip("/")
    return path.rstrip("/") == folder or path.startswith(folder + "/")


def dotted_name(path: str) -> str | None:
    """Return the dotted module name of a folder or ``.py`` path.

    Returns:
        The name, or ``None`` when a part is not a Python identifier.
    """
    parts = path.removesuffix(".py").split("/")
    if all(part.isidentifier() and not keyword.iskeyword(part) for part in parts):
        return ".".join(parts)
    return None


def _ancestors(path: str) -> list[str]:
    """Return each folder above ``path``, nearest first, without the repository root."""
    folders = []
    path = posixpath.dirname(path)
    while path:
        folders.append(path)
        path = posixpath.dirname(path)
    return folders


def _moved_directories(files: dict[str, str], tracked: frozenset[str]) -> dict[str, str]:
    """Find each folder whose tracked files all move together below one new folder."""
    candidates: dict[str, str | None] = {}
    for old, new in files.items():
        old_parts, new_parts = old.split("/"), new.split("/")
        depth = 1
        while (
            depth < min(len(old_parts), len(new_parts))
            and old_parts[-depth] == new_parts[-depth]
        ):
            folder, target = "/".join(old_parts[:-depth]), "/".join(new_parts[:-depth])
            candidates[folder] = target if candidates.get(folder, target) == target else None
            depth += 1
    inside = Counter(folder for path in tracked for folder in _ancestors(path))
    agreeing = Counter(
        folder
        for path in tracked
        if path in files
        for folder in _ancestors(path)
        if (moved_to := candidates.get(folder))
        and files[path] == moved_to + path[len(folder) :]
    )
    # A folder whose files all move into its own subfolder still holds that subfolder.
    return {
        folder: target
        for folder, target in candidates.items()
        if target and not move_inside(target, folder) and agreeing[folder] == inside[folder]
    }


def _stem(path: str) -> str:
    """Return the file name of ``path`` without its last suffix."""
    return posixpath.splitext(posixpath.basename(path))[0]


def _alternation(names: set[str]) -> str:
    """Return a regular expression group that tries the longest name first."""
    return "(?:" + "|".join(map(re.escape, sorted(names, key=lambda n: (-len(n), n)))) + ")"


@dataclass(frozen=True)
class MovePlan:
    """The moves to make, with the new name of each moved path, module, and folder.

    Attributes:
        files: Each moved file, old path to new path. A folder move adds every tracked file
            below the folder.
        folders: Each requested folder move, old path to new path, without the final ``/``.
        directories: Each folder whose tracked files all move to one new folder.
        modules: The dotted names of moved ``.py`` files and moved folders, old to new.
        tracked: The tracked files.
        tracked_dirs: Each folder that holds a tracked file.
        changed_stems: The old file names, without suffix, that the move changes.
        kept_aliases: Each changed module name that an import keeps as its bound name, with
            the reason. Code elsewhere reads that name as an attribute or a string, so a new
            bound name could break it.
        quoted_files: Old file names that a document can quote alone, with the new path.
        quoted_modules: Old module names that a document can quote alone, with the new
            dotted name.
        anchors: Finds the old names that a path reference to a moved file or folder holds.
        dotted: Finds the old dotted names with two or more parts.
    """

    files: dict[str, str]
    folders: dict[str, str]
    directories: dict[str, str]
    modules: dict[str, str]
    tracked: frozenset[str]
    tracked_dirs: frozenset[str]
    changed_stems: frozenset[str]
    kept_aliases: dict[str, str]
    quoted_files: dict[str, str]
    quoted_modules: dict[str, str]
    anchors: re.Pattern[str] | None
    dotted: re.Pattern[str] | None

    @classmethod
    def build(cls, moves: list[Move], tracked: list[str], texts: dict[str, str]) -> MovePlan:
        """Plan ``moves`` over the ``tracked`` files, using their readable ``texts``.

        Raises:
            FileNotFoundError: If a folder move names a folder with no tracked file.
        """
        tracked_set = frozenset(tracked)
        files: dict[str, str] = {}
        folders: dict[str, str] = {}
        for move in moves:
            if not move.is_folder:
                files[move.old] = move.new
                continue
            old, new = move.old.rstrip("/"), move.new.rstrip("/")
            inside = sorted(path for path in tracked_set if move_inside(path, old))
            if not inside:
                raise FileNotFoundError(move.old)
            folders[old] = new
            files.update({path: new + path[len(old) :] for path in inside})
        directories = _moved_directories(files, tracked_set)
        modules = {}
        python_files = [(old, new) for old, new in files.items() if old.endswith(".py")]
        for old, new in [*python_files, *directories.items()]:
            old_name, new_name = dotted_name(old), dotted_name(new)
            if old_name and new_name:
                modules[old_name] = new_name
        # A reference to a moved path names the top moved folder or the moved file.
        keys = {
            posixpath.basename(path)
            for path in [*directories, *files]
            if not any(folder in directories for folder in _ancestors(path))
        }
        multipart = {name for name in modules if "." in name}
        plan = cls(
            files=files,
            folders=folders,
            directories=directories,
            modules=modules,
            tracked=tracked_set,
            tracked_dirs=frozenset(f for path in tracked_set for f in _ancestors(path)),
            changed_stems=frozenset(
                _stem(old) for old, new in files.items() if _stem(old) != _stem(new)
            ),
            kept_aliases={},
            quoted_files={},
            quoted_modules={},
            anchors=re.compile(rf"(?<![\w\-]){_alternation(keys)}(?![\w\-])")
            if keys
            else None,
            dotted=re.compile(rf"(?<![\w.]){_alternation(multipart)}(?!\w)")
            if multipart
            else None,
        )
        quoted_files, quoted_modules = plan._quoted(texts)
        return replace(
            plan,
            kept_aliases=plan._kept_aliases(texts),
            quoted_files=quoted_files,
            quoted_modules=quoted_modules,
        )

    def new_path(self, path: str) -> str:
        """Return where ``path`` is after the move, or ``path`` when it does not move."""
        if path in self.files:
            return self.files[path]
        for folder in [path, *_ancestors(path)]:
            if folder in self.directories:
                return self.directories[folder] + path[len(folder) :]
        return path

    def new_module(self, name: str) -> str:
        """Return the dotted name of module or package ``name`` after the move."""
        prefix = name
        while prefix:
            if prefix in self.modules:
                return self.modules[prefix] + name[len(prefix) :]
            prefix = prefix.rpartition(".")[0]
        return name

    def renamed_modules(self) -> dict[str, str]:
        """Return each moved ``.py`` file whose file name changes, old path to new path."""
        return {
            old: new
            for old, new in self.files.items()
            if old.endswith(".py") and posixpath.basename(old) != posixpath.basename(new)
        }

    def _kept_aliases(self, texts: dict[str, str]) -> dict[str, str]:
        """Find the changed module names that code also reads as an attribute or a string.

        ``module.old_name`` or ``"old_name"`` can read the name that an import bound, so an
        import that binds the old name keeps it.
        """
        kept = {}
        for old in self.renamed_modules():
            stem = posixpath.basename(old).removesuffix(".py")
            parent = dotted_name(posixpath.dirname(old)) or ""
            use = re.compile(rf"([.\"']){re.escape(stem)}(?!\w)")
            for name, text in texts.items():
                if not name.endswith(".py") or stem not in text:
                    continue
                for match in use.finditer(text):
                    if match.group(1) == ".":
                        if parent and text.endswith(parent, 0, match.start()):
                            continue
                        kept[stem] = f"{name} reads .{stem}"
                    elif text[match.end() : match.end() + 1] == match.group(1):
                        kept[stem] = f"{name} names {match.group(1)}{stem}{match.group(1)}"
                    if stem in kept:
                        break
                if stem in kept:
                    break
        return kept

    def _quoted(self, texts: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
        """Find the old file and module names that a document can quote alone.

        A bare name counts only when it names one tracked file. A module name also needs no
        definition in the Python sources with the same name.

        Returns:
            Old file name to new path, and old module name to new dotted name.
        """
        names = Counter(posixpath.basename(path) for path in self.tracked)
        stems = Counter(_stem(path) for path in self.tracked)
        renamed = {
            old: new
            for old, new in self.files.items()
            if posixpath.basename(old) != posixpath.basename(new)
        }
        defined = _defined_names({_stem(old) for old in renamed}, texts)
        files, modules = {}, {}
        for old, new in renamed.items():
            if names[posixpath.basename(old)] == 1:
                files[posixpath.basename(old)] = new
            new_module = self.modules.get(dotted_name(old) or "")
            stem = _stem(old)
            if old.endswith(".py") and new_module and stems[stem] == 1 and stem not in defined:
                modules[stem] = new_module
        return files, modules


def _defined_names(names: set[str], texts: dict[str, str]) -> set[str]:
    """Return the names in ``names`` that a Python source defines or assigns."""
    if not names:
        return set()
    group = _alternation(names)
    pattern = re.compile(
        rf"^[ \t]*(?:(?:async[ \t]+)?def|class)[ \t]+({group})\b"
        rf"|^[ \t]*({group})[ \t]*(?::[^=\n]*)?=(?!=)",
        re.MULTILINE,
    )
    found: set[str] = set()
    for name, text in texts.items():
        if name.endswith(".py"):
            found.update(m.group(1) or m.group(2) for m in pattern.finditer(text))
    return found

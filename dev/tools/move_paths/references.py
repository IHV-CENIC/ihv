"""Rewrite the references to moved files in any tracked text, and find the old names left.

A path reference can be repository-relative, relative to the file that holds it, or below an
image root such as ``/workspace/``. Python code can also join a path from string parts, such
as ``ROOT / "GIS" / "kmz"``. A dotted name can be a module or a package. A document can
quote a bare file or module name. Each rule finds its matches in the original text, so no rule
rewrites the output of another rule.
"""

from __future__ import annotations

import io
import posixpath
import re
import tokenize

from dev.tools.move_paths.edits import Edits
from dev.tools.move_paths.plan import MovePlan, dotted_name
from dev.tools.move_paths.python_source import python_edits

_MARKDOWN_SUFFIXES = {".md", ".mdx"}
_SCRIPT_SUFFIXES = {".sh", ".mk", ".list", ".yml", ".yaml"}
_MARKDOWN_LINK = re.compile(r"\]\(([^)\s#]+)")
_MARKDOWN_QUOTE = re.compile(r"(?<!`)`([^`\s]+)`(?!`)")
_DOCSTRING_QUOTE = re.compile(r"``([^`\s]+)``")
_ROLE_QUOTE = re.compile(r":[\w:]+:`([^`\s]+)`")
_PLAIN_STRING = re.compile(r"\"[^\"'\\\n]+\"|'[^\"'\\\n]+'")
_FROM_IMPORT = re.compile(
    r"\bfrom\s+(?P<parent>[A-Za-z_][\w.]*)\s+import\s+(?P<name>[A-Za-z_]\w*)\b(?!\s*,)"
)
_FROM_IMPORT_LIST = re.compile(
    r"\bfrom\s+(?P<parent>[A-Za-z_][\w.]*)\s+import\s+"
    r"(?P<names>[A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)+)"
)
_SHELL_ROOT = re.compile(
    r'\$\(dirname "(?:\$\{BASH_SOURCE\[0\]\}|\$0)"\)(?P<relative>(?:/\.\.)+)(?=")'
)
_STRING_TOKENS = {
    tokenize.STRING,
    tokenize.COMMENT,
    getattr(tokenize, "FSTRING_MIDDLE", -1),
    getattr(tokenize, "TSTRING_MIDDLE", -1),
}


def rewrite_text(text: str, path: str, plan: MovePlan) -> tuple[str, list[str], list[str]]:
    """Rewrite the references to moved files in one file's text.

    Args:
        text: The file content.
        path: The repository-relative path of the file before the move. It decides which
            rules apply and the folder that relative paths start from.
        plan: The move plan.

    Returns:
        The new text, the problems that block the move, and the notes for a person.
    """
    edits = Edits(text)
    problems: list[str] = []
    notes: list[str] = []
    if path.endswith((".py", ".py.fixture")):
        problems, notes = python_edits(text, path, plan, edits)
        if plan.anchors is not None and plan.anchors.search(text):
            _joined_path_edits(text, path, plan, edits)
    if posixpath.basename(path).startswith("Dockerfile"):
        _copy_edits(text, plan, edits)
    if path.endswith(".sh"):
        _shell_root_edits(text, path, plan, edits)
    markdown = posixpath.splitext(path)[1] in _MARKDOWN_SUFFIXES
    if "import" in text:
        edits.sub(_FROM_IMPORT, lambda match: _from_import(match, plan))
        _from_import_list_edits(text, plan, edits, notes)
    _path_edits(text, path, plan, edits, markdown)
    if plan.dotted is not None:
        edits.sub(plan.dotted, lambda match: plan.new_module(match.group(0)))
    if plan.quoted_files or plan.quoted_modules:
        _quoted_name_edits(text, path, plan, edits, markdown)
    new_text = edits.result()
    if path.endswith(".list") and new_text != text:
        new_text = _keep_sorted(text, new_text)
    return new_text, problems, notes


def _keep_sorted(old: str, new: str) -> str:
    """Sort a rewritten list again when its original lines were in order.

    A case rename such as ``GIS/`` to ``gis/`` moves names to another place in the order.
    """
    lines = old.splitlines()
    if lines != sorted(lines):
        return new
    return "\n".join(sorted(new.splitlines())) + ("\n" if new.endswith("\n") else "")


def _quoted_name_edits(
    text: str, path: str, plan: MovePlan, edits: Edits, markdown: bool
) -> None:
    """Rewrite each bare file or module name that a document or docstring quotes.

    A file name becomes relative to the quoting file's new folder when the target is below
    it, and complete otherwise. A module name stays bare only when the module sits directly
    in the quoting file's package, and is complete otherwise, because a dotted name has no
    relative form. A Sphinx role such as ``:mod:`name``` gets the complete name, because
    Sphinx looks it up that way.
    """
    home = posixpath.dirname(plan.new_path(path))
    package = dotted_name(home) if home else None
    if markdown:
        quotes = [(_MARKDOWN_QUOTE, False)]
    elif path.endswith(".py"):
        quotes = [(_DOCSTRING_QUOTE, False), (_ROLE_QUOTE, True)]
    else:
        return
    for pattern, complete in quotes:
        for match in pattern.finditer(text):
            name = match.group(1)
            if (target := plan.quoted_files.get(name)) is not None:
                relative = posixpath.relpath(target, home or ".")
                new = target if complete or relative.startswith("..") else relative
            elif (module := plan.quoted_modules.get(name)) is not None:
                parent, _, leaf = module.rpartition(".")
                new = leaf if parent == package and not complete else module
            else:
                continue
            edits.add(match.start(1), match.end(1), new)


def _from_import(match: re.Match[str], plan: MovePlan) -> str | None:
    """Rewrite a ``from PACKAGE import MODULE`` text that names a moved module."""
    new = plan.modules.get(f"{match['parent']}.{match['name']}")
    if new is None or "." not in new:
        return None
    parent, _, name = new.rpartition(".")
    return f"from {parent} import {name}"


def _from_import_list_edits(text: str, plan: MovePlan, edits: Edits, notes: list[str]) -> None:
    """Rewrite a ``from PACKAGE import A, B`` text that names a moved module.

    Each name goes to its new package, in its old order. Names that now live in different
    packages become one ``from`` statement for each package, joined by ``; `` as in a
    ``python -c`` command, and the line gets a note. A Python import statement keeps the
    rewrite of the Python rule, because that rule runs first.
    """
    for match in _FROM_IMPORT_LIST.finditer(text):
        parent = match["parent"]
        groups: dict[str, list[str]] = {}
        moved = False
        for name in re.split(r"[ \t]*,[ \t]*", match["names"]):
            new = plan.modules.get(f"{parent}.{name}")
            if new is not None and "." in new:
                moved = True
                new_parent, _, name = new.rpartition(".")
            else:
                new_parent = parent
            groups.setdefault(new_parent, []).append(name)
        if not moved:
            continue
        statements = [
            f"from {package} import {', '.join(names)}" for package, names in groups.items()
        ]
        if edits.add(match.start(), match.end(), "; ".join(statements)) and len(groups) > 1:
            line = text.count("\n", 0, match.start()) + 1
            notes.append(
                f"line {line}: check the import that now names {len(groups)} packages"
            )


def _shell_root_edits(text: str, path: str, plan: MovePlan, edits: Edits) -> None:
    """Keep a moved script's ``$(dirname "$0")/../..`` chain at the repository root.

    Only a chain whose ``..`` count equals the script's folder depth reached the root, so only
    that chain changes, to the depth of the new folder. A chain to another folder stays.
    """
    old_depth = path.count("/")
    new_depth = plan.new_path(path).count("/")
    if new_depth == old_depth:
        return
    for match in _SHELL_ROOT.finditer(text):
        if match["relative"].count("/") == old_depth:
            edits.add(match.start("relative"), match.end("relative"), "/.." * new_depth)


def _joined_path_edits(text: str, path: str, plan: MovePlan, edits: Edits) -> None:
    """Rewrite a path that Python code joins from string parts, such as ``ROOT / "GIS" / "x"``.

    Two or more plain string parts that ``/`` joins form one path reference, and it changes
    as any other path does. Each changed part keeps its place when the path keeps its number
    of folders. Otherwise the new parts replace the whole run. One part alone stays, because a
    folder name alone, such as the notebook profile ``"yolo"``, can also be a label.
    """
    starts = [0]
    for line in io.StringIO(text).readlines():
        starts.append(starts[-1] + len(line))
    for run in _joined_strings(text):
        bodies = [token.string[1:-1] for token in run]
        old = "/".join(bodies)
        new = _new_reference(old, "", path, plan, markdown=False)
        if new is None:
            continue
        spans = [
            (starts[t.start[0] - 1] + t.start[1], starts[t.end[0] - 1] + t.end[1]) for t in run
        ]
        segments = new.split("/")
        if len(segments) != old.count("/") + 1:
            quote = run[0].string[0]
            joined = " / ".join(f"{quote}{segment}{quote}" for segment in segments)
            edits.add(spans[0][0], spans[-1][1], joined)
            continue
        for (start, end), body in zip(spans, bodies, strict=True):
            count = body.count("/") + 1
            edits.add(start + 1, end - 1, "/".join(segments[:count]))
            segments = segments[count:]


def _joined_strings(text: str) -> list[list[tokenize.TokenInfo]]:
    """Return each run of two or more plain string literals that ``/`` operators join."""
    try:
        tokens = [
            token
            for token in tokenize.generate_tokens(io.StringIO(text).readline)
            if token.type not in (tokenize.NL, tokenize.COMMENT)
        ]
    except (tokenize.TokenError, SyntaxError):
        return []
    runs = []
    index = 0
    while index < len(tokens):
        run = [tokens[index]]
        while (
            _is_plain_string(run[-1])
            and index + 2 < len(tokens)
            and tokens[index + 1].exact_type == tokenize.SLASH
            and _is_plain_string(tokens[index + 2])
        ):
            index += 2
            run.append(tokens[index])
        if len(run) > 1:
            runs.append(run)
        index += 1
    return runs


def _is_plain_string(token: tokenize.TokenInfo) -> bool:
    """Return whether ``token`` is a one-line string literal with no prefix or escape."""
    return token.type == tokenize.STRING and _PLAIN_STRING.fullmatch(token.string) is not None


def _is_token_char(char: str) -> bool:
    """Return whether ``char`` can be part of a path reference."""
    return char.isalnum() or char in "_.-/%"


def _path_edits(text: str, path: str, plan: MovePlan, edits: Edits, markdown: bool) -> None:
    """Rewrite each path reference that names a moved file or folder.

    A line that already names the new path, such as "rename ``yolo/`` to ``vision/``", tells
    about the move itself, so its old path stays.
    """
    spans = set()
    if plan.anchors is not None:
        for match in plan.anchors.finditer(text):
            start, end = match.start(), match.end()
            while start and _is_token_char(text[start - 1]):
                start -= 1
            while end < len(text) and _is_token_char(text[end]):
                end += 1
            spans.add((start, end))
    if markdown and plan.new_path(path) != path:
        spans.update(match.span(1) for match in _MARKDOWN_LINK.finditer(text))
    for start, end in sorted(spans):
        before = text[start - 1] if start else ""
        new = _new_reference(text[start:end], before, path, plan, markdown)
        if new is not None and not _line_names(text, start, new):
            edits.add(start, end, new)


def _line_names(text: str, offset: int, reference: str) -> bool:
    """Return whether the line at ``offset`` holds ``reference`` as a whole path token."""
    start = text.rfind("\n", 0, offset) + 1
    end = text.find("\n", offset)
    line = text[start : end if end >= 0 else len(text)]
    return re.search(rf"(?<![\w./%-]){re.escape(reference)}(?![\w/%-])", line) is not None


def _new_reference(
    token: str, before: str, path: str, plan: MovePlan, markdown: bool
) -> str | None:
    """Return the new text of one path reference, or ``None`` when it does not change.

    A Markdown path, or a path that starts with ``./`` or ``../``, first resolves from the
    folder of the file that holds it. Any other path, and a Markdown path that names no
    tracked file from there, is repository-relative. A repository-relative path can sit below
    an image root such as ``/workspace/``, a variable such as ``$ROOT/``, or in a Dockerfile
    a staging folder such as ``runtime/``, but not below a tracked folder, because then it
    names a different path. A folder name alone, such as ``GIS``, is never rewritten, because
    prose uses the same word.
    """
    core = token.rstrip(".")
    end = token[len(core) :]
    if "%20" in core:
        new = _new_reference(core.replace("%20", " "), before, path, plan, markdown)
        return None if new is None else new.replace(" ", "%20") + end
    if not core.strip("./") or core.startswith("//"):
        return None
    if markdown or core.startswith(("./", "../")):
        new = _relative_reference(core, path, plan)
        if new is not None:
            return new + end if new != core else None
        if core.startswith("../"):
            return None
    if "/" not in core.strip("/"):
        if "/" not in core or core.strip("/") not in plan.directories:
            return None
    parts = core.split("/")
    for first in range(len(parts)):
        prefix = parts[:first]
        if not parts[first] or not _image_root(prefix, before, path, plan):
            continue
        bare_ok = _bare_folder_follows(prefix, before, path)
        for last in range(len(parts), first, -1):
            old, rest = "/".join(parts[first:last]), parts[last:]
            if old in plan.files and not any(rest):
                new = plan.files[old]
            elif old in plan.directories and _names_child(old, rest, plan, bare_ok):
                new = plan.directories[old]
            else:
                continue
            return "/".join([*parts[:first], new, *rest]) + end
    return None


def _relative_reference(core: str, path: str, plan: MovePlan) -> str | None:
    """Resolve a path from the folder of the file that holds it.

    Returns:
        The path from the file's new folder to the target's new place, ``core`` when the
        target is a tracked path that keeps its place, or ``None`` when the path names no
        tracked file or folder.
    """
    folder = posixpath.dirname(path)
    target = posixpath.normpath(posixpath.join(folder, core))
    if target == ".." or target.startswith("../"):
        return None
    is_file = target in plan.tracked or target in plan.files
    if not is_file and target not in plan.tracked_dirs:
        return None
    if not is_file and "/" not in core:
        return None
    new_target = plan.new_path(target)
    new_path = plan.new_path(path)
    if new_target == target and new_path == path:
        return core
    new = posixpath.relpath(new_target, posixpath.dirname(new_path) or ".")
    if core.startswith("./") and not new.startswith("../"):
        new = "./" + new
    return new + "/" if core.endswith("/") else new


def _image_root(prefix: list[str], before: str, path: str, plan: MovePlan) -> bool:
    """Return whether a path prefix can stand for the repository root.

    The prefix can be empty, ``./``, a shell variable such as ``$ROOT/``, or an absolute
    folder that is not a tracked folder, such as ``/workspace/``. In a Dockerfile it can also
    be one relative folder that is not tracked, such as the ``runtime/`` folder where an
    image build stages files. Elsewhere such a path can be an S3 key, such as
    ``_cvat/yolo/trials/``, so it stays.
    """
    if not prefix or all(part in ("", ".") for part in prefix):
        return True
    if ".." in prefix:
        return False
    if prefix[0] == "":
        return "/".join(part for part in prefix if part) not in plan.tracked_dirs
    if before == "$" and len(prefix) == 1:
        return True
    dockerfile = posixpath.basename(path).startswith("Dockerfile")
    return dockerfile and len(prefix) == 1 and prefix[0] not in plan.tracked_dirs


def _bare_folder_follows(prefix: list[str], before: str, path: str) -> bool:
    """Return whether a moved folder with nothing after it follows the move below ``prefix``.

    It follows at the repository root and below ``./`` or a variable such as ``$ROOT/``.
    Below an absolute folder it follows only in a shell, Make, Docker, CI, or list file,
    because in code it can be a URL route, such as ``/dense-video/yolo/``. Below a staging
    folder it never follows, because ``sorter/GIS`` can be a word in a comment.
    """
    if prefix and prefix[0] == "":
        return _is_script(path)
    return all(part == "." for part in prefix) or before == "$"


def _names_child(folder: str, rest: list[str], plan: MovePlan, bare_ok: bool) -> bool:
    """Return whether the path after a moved folder names something in that folder.

    This keeps prose such as ``GIS/remote sensing`` unchanged. ``bare_ok`` says whether the
    folder alone, with no child, counts.
    """
    if not rest or not rest[0]:
        return bare_ok
    if "*" in rest[0]:
        return True
    child = f"{folder}/{rest[0]}"
    return child in plan.tracked or child in plan.tracked_dirs


def _copy_edits(text: str, plan: MovePlan, edits: Edits) -> None:
    """Give a moved file its own Dockerfile ``COPY`` when the copy mirrors its old folder.

    ``COPY a/x.py a/y.py /workspace/a/`` keeps the repository layout below ``/workspace/``.
    When ``a/y.py`` moves to ``b/y.py``, the copy becomes one ``COPY`` for ``a/`` and one for
    ``b/``. A destination that does not mirror the source folder stays the same.
    """
    offset = 0
    lines = text.splitlines(keepends=True)
    index = 0
    while index < len(lines):
        block = [lines[index]]
        while block[-1].rstrip("\n").endswith("\\") and index + 1 < len(lines):
            index += 1
            block.append(lines[index])
        instruction = "".join(block).rstrip("\n")
        new = _split_copy(instruction, plan)
        if new is not None:
            edits.add(offset, offset + len(instruction), new)
        offset += len("".join(block))
        index += 1


def _split_copy(instruction: str, plan: MovePlan) -> str | None:
    """Return the ``COPY`` lines that keep each moved file in its new mirrored folder."""
    indent = instruction[: len(instruction) - len(instruction.lstrip())]
    words = instruction.replace("\\\n", " ").split()
    if not words or words[0] != "COPY":
        return None
    flags = [word for word in words[1:] if word.startswith("--")]
    args = [word for word in words[1:] if not word.startswith("--")]
    if any(flag.startswith("--from") for flag in flags) or len(args) < 2:
        return None
    *sources, destination = args
    if args[0].startswith("[") or not destination.endswith("/"):
        return None
    groups: dict[str, list[str]] = {}
    split = False
    for source in sources:
        target = destination
        folder = posixpath.dirname(source)
        new_folder = posixpath.dirname(plan.new_path(source))
        mirrored = destination == f"{folder}/" or destination.endswith(f"/{folder}/")
        if source in plan.files and folder and new_folder != folder and mirrored:
            if folder not in plan.directories:
                root = destination[: len(destination) - len(folder) - 1]
                target = root + (f"{new_folder}/" if new_folder else "")
                split = True
        groups.setdefault(target, []).append(plan.new_path(source))
    if not split:
        return None
    head = " ".join(["COPY", *flags])
    return "\n".join(
        f"{indent}{head} {' '.join(group)} {target}" for target, group in groups.items()
    )


def residual_names(text: str, path: str, plan: MovePlan) -> list[str]:
    """Find old names that remain after the rewrite.

    An old module name can remain in a string, docstring, comment, or document, such as
    ``"sorted_report import"`` in a source-text assertion. A negative assertion on such a
    text passes without checking anything, so a person reviews each hit. A moved top folder,
    such as ``GIS``, can remain as a whole quoted string, or as a word or a path part such as
    ``/app/GIS/`` in a script line. Prose uses the same word, so other text is not checked.

    Returns:
        ``LINE: NAME`` for each line that holds an old name.
    """
    hits: set[tuple[int, str]] = set()
    stems = plan.changed_stems
    if stems and any(stem in text for stem in stems):
        pattern = re.compile(rf"\b(?P<name>{_names(stems)})\b")
        chunks = _string_chunks(text) if path.endswith(".py") else None
        if chunks is None:
            chunks = list(enumerate(text.splitlines(), start=1))
        hits.update((n, m["name"]) for n, line in chunks for m in pattern.finditer(line))
    words = {folder for folder in plan.directories if "/" not in folder}
    markdown = posixpath.splitext(path)[1] in _MARKDOWN_SUFFIXES
    if words and not markdown and any(word in text for word in words):
        quoted = re.compile(rf"([\"'])(?P<name>{_names(words)})\1")
        bare = re.compile(rf"(?<![\w.\-/])(?P<name>{_names(words)})(?![\w\-/])")
        inside = re.compile(rf"(?<=/)(?P<name>{_names(words)})(?=/)")
        script = _is_script(path)
        for number, line in enumerate(text.splitlines(), start=1):
            hits.update((number, m["name"]) for m in quoted.finditer(line))
            if script and not line.lstrip().startswith("#"):
                code = line.split(" #", 1)[0]
                hits.update((number, m["name"]) for m in bare.finditer(code))
                hits.update((number, m["name"]) for m in inside.finditer(code))
    return [f"{number}: {name}" for number, name in sorted(hits)]


def _names(names: set[str] | frozenset[str]) -> str:
    """Return a regular expression alternation of ``names``."""
    return "|".join(sorted(map(re.escape, names)))


def _is_script(path: str) -> bool:
    """Return whether ``path`` is a shell, Make, Docker, CI, or list file."""
    name = posixpath.basename(path)
    return (
        name.startswith("Dockerfile")
        or name == "Makefile"
        or posixpath.splitext(name)[1] in _SCRIPT_SUFFIXES
    )


def _string_chunks(text: str) -> list[tuple[int, str]] | None:
    """Return the lines of each string and comment in Python source, or ``None`` on error."""
    chunks = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type in _STRING_TOKENS:
                chunks += [
                    (token.start[0] + offset, line)
                    for offset, line in enumerate(token.string.splitlines())
                ]
    except (tokenize.TokenError, SyntaxError):
        return None
    return chunks

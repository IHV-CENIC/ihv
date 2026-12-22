"""Index the shell scripts of the repository.

``read_shell`` reads each tracked ``.sh`` file, and each tracked file without a suffix whose
first line runs ``sh``, ``bash``, ``dash``, ``ksh``, or ``zsh``. Each script is a module. Its
ID is its path, such as ``k8s/jobs/run.sh``, so it never matches a Python or TypeScript name.
Each function is a member ``path:name`` of the kind ``function``. A second definition of one
name adds ``@`` and its line to the ID, and its ``variant_of`` names the first. The comment
lines above a function are its ``docstring``, and the first comment lines of a script belong
to the module.

A script that Git keeps with the executable mode runs as a program, so its ``main_guard`` is
true and the orphan report starts from it. The code outside the functions is the code of the
module.

The scanner reads quotes, comments, and here-documents, so a brace in a string or in a
here-document does not end a function. A function that does not end is a failure.

``read_shell`` also gives the raw references of the paths in the scripts. A path in the
argument of ``source`` or ``.`` is an ``import`` of the script that it names, also inside
``"$(dirname ...)/lib.sh"``. A ShellCheck directive ``# shellcheck source=lib.sh`` is an
``import`` too, because it names the script that a ``source "${variable}"`` loads. Another
path that ends in ``.sh`` is a ``call``. A path after ``$here/``, ``${here}/``, or ``)/`` is
relative, so it names a script beside the script first. The symbol table resolves each path,
as it resolves a Python path.

``shell_calls`` then resolves the names of functions. A word that names a function is a
``call``, also in a string, because a script often names a function in ``trap``, ``bash -c``,
or a variable. A word after ``$``, ``-``, ``/``, or a dot, and a word before ``=``, names
something else, such as a variable or an option. The function is the one of the script itself.
Else it is in the scripts that the script sources, and in the scripts that those source. Else
it is in another script that sourcing links to the script, because a library can call a
function of the script that loads it, or of another library that the same script loads.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import subprocess
from typing import Any

from dev.analysis.python_symbols import RawReference
from dev.analysis.records import source_hash
from dev.analysis.settings import AnalysisConfig
from dev.tools.python_sources import tracked_source_paths

_SHEBANG = re.compile(r"#!\s*(?:\S*/)?(?:env\s+(?:-S\s+)?)?(?:ba|da|k|z)?sh(?:\s|$)")
_DEFINITION = re.compile(
    r"^\s*(?:function\s+(?P<keyword>[A-Za-z_][\w:.@-]*)\s*(?:\(\s*\))?"
    r"|(?P<plain>[A-Za-z_][\w:.@-]*)\s*\(\s*\))\s*(?P<brace>\{(?=\s|$))?"
)
_HEREDOC = re.compile(r"<<(-?)\s*(?:'([^']+)'|\"([^\"]+)\"|\\?([A-Za-z_][\w.-]*))")
_PATH = re.compile(r"[\w./-]*\w\.sh\b")
_SOURCE = re.compile(r"(?:^|[;&|({!]|\b(?:then|do|else|elif))\s*(?:source|\.)(?=\s)")
_DIRECTIVE = re.compile(r"#\s*shellcheck\s[^#]*?\bsource=([^\s,]+)")
_SOURCE_END = ";&|)"
_WORD = re.compile(r"(?<![\w:.$/@-])(?<!\$\{)[A-Za-z_][\w:.-]*(?<![.:-])(?!\w|\+?=)")
_COMMENT_START = " \t;&|()"
_QUOTES = frozenset({"'", "$'", '"'})
_OPEN_BEFORE = " \t;&|("
_CLOSE_BEFORE = " \t;&"
_CLOSE_AFTER = " \t;)&|<>"
_PARSE_ERROR = "a function body does not end"


@dataclass(frozen=True)
class ShellIndex:
    """The shell part of the code index, before the names of functions resolve.

    Attributes:
        symbols: Module and function records with the fields of the Python records.
        paths: Raw references of the paths that the scripts name, by file.
        words: The names that each script uses: its file, its caller, the name, and the line.
        failures: Files that could not be read or scanned, with the error.
        sources: The text of each indexed file, by path.
    """

    symbols: list[dict[str, Any]]
    paths: list[tuple[str, RawReference]]
    words: list[tuple[str, str, str, int]]
    failures: list[dict[str, str]]
    sources: dict[str, str]


@dataclass(frozen=True)
class _View:
    """Two views of the lines of one script, with the same line numbers.

    Attributes:
        code: Each line without its comment, its strings, and its here-document text. The
            braces that remain are the braces of the code.
        words: Each line without its comment. Strings and here-document text stay, because
            they can name a function or a script.
    """

    code: list[str]
    words: list[str]


def read_shell(root: Path, config: AnalysisConfig) -> ShellIndex:
    """Read the symbols and the raw path references of the tracked shell scripts.

    Args:
        root: Repository root.
        config: Analysis settings, for the test file patterns.

    Returns:
        The symbols, the raw references of the paths, the names that each script uses,
        the failures, and the sources.
    """

    executable = _executable_paths(root)
    symbols: list[dict[str, Any]] = []
    paths: list[tuple[str, RawReference]] = []
    words: list[tuple[str, str, str, int]] = []
    failures: list[dict[str, str]] = []
    sources: dict[str, str] = {}
    for path in shell_paths(root):
        file = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            failures.append({"file": file, "error": str(error)})
            continue
        try:
            script = read_script(
                file, text, test=config.is_test(file), executable=file in executable
            )
        except ValueError as error:
            failures.append({"file": file, "error": str(error)})
            continue
        sources[file] = text
        symbols.extend(script.symbols)
        paths.extend((file, reference) for reference in script.paths)
        words.extend((file, caller, name, line) for caller, name, line in script.words)
    return ShellIndex(symbols, paths, words, failures, sources)


def shell_paths(root: Path) -> list[Path]:
    """Return the tracked ``.sh`` files and the files without a suffix that run a shell.

    Args:
        root: Repository root.

    Returns:
        The paths in Git index order, without the files that ``dev.tools.python_sources``
        leaves out.
    """

    found = tracked_source_paths(root, "*.sh", include_tests=True)
    for path in tracked_source_paths(root, "*", include_tests=True):
        if path.suffix or path.name.startswith("."):
            continue
        try:
            with path.open("rb") as stream:
                first = stream.readline(200)
        except OSError:
            continue
        if _SHEBANG.match(first.decode("utf-8", "replace")):
            found.append(path)
    return found


@dataclass(frozen=True)
class ShellScript:
    """The facts of one script.

    Attributes:
        symbols: The module record, then the function records in line order.
        paths: Raw references of the paths that the script names.
        words: Each word of the code that can name a function: its caller, the word, and its
            line. The name of a definition is not a use.
    """

    symbols: list[dict[str, Any]]
    paths: list[RawReference]
    words: list[tuple[str, str, int]]


def read_script(file: str, text: str, *, test: bool, executable: bool) -> ShellScript:
    """Read the symbols, path references, and words of one script.

    Args:
        file: Repository-relative path of the script, which is its module ID.
        text: Text of the script.
        test: Whether the script is a test file.
        executable: Whether Git keeps the script with the executable mode.

    Returns:
        The facts of the script.

    Raises:
        ValueError: If a function body does not end.
    """

    lines = text.splitlines()
    view = _scan(lines)
    functions = _functions(view)
    module = {
        **_record(file, "module", Path(file).name, None, 1, max(len(lines), 1), test),
        "signature": lines[0] if lines and lines[0].startswith("#!") else "",
        "docstring": _leading_comment(lines),
        "main_guard": executable,
        "code_hash": _code_hash(view.words),
        "source_hash": source_hash(lines),
    }
    symbols = [module]
    first: dict[str, str] = {}
    spans: list[tuple[int, int, str]] = []
    for name, start, end in functions:
        symbol_id = f"{file}:{name}"
        variant_of = first.get(name)
        if variant_of is not None:
            symbol_id = f"{symbol_id}@{start}"
        else:
            first[name] = symbol_id
        row = {
            **_record(file, "function", name, file, start, end, test),
            "symbol_id": symbol_id,
            "qualname": name,
            "signature": f"{name}()",
            "docstring": _comment_above(lines, start),
            "variant_of": variant_of,
            "code_hash": _code_hash(view.words[start - 1 : end]),
            "source_hash": source_hash(lines[start - 1 : end]),
        }
        symbols.append(row)
        spans.append((start, end, symbol_id))
    definitions = {(start, name) for name, start, _ in functions}
    paths: list[RawReference] = []
    words: list[tuple[str, str, int]] = []
    for number, line in enumerate(view.words, start=1):
        caller = _caller(spans, number, file)
        arguments = _source_arguments(view.code[number - 1])
        for match in _PATH.finditer(line):
            inside = any(start <= match.start() < end for start, end in arguments)
            kind = "import" if inside else "call"
            paths.append(RawReference(caller, _relative(line, match), kind, number))
        directive = (
            _DIRECTIVE.search(lines[number - 1], len(line)) if number <= len(lines) else None
        )
        if directive is not None and directive[1] != "/dev/null":
            paths.append(RawReference(caller, directive[1], "import", number))
        for match in _WORD.finditer(line):
            if (number, match[0]) in definitions and _defines(view.code[number - 1], match):
                continue
            words.append((caller, match[0], number))
    return ShellScript(symbols, paths, words)


def shell_calls(
    symbols: Iterable[Mapping[str, Any]],
    words: Iterable[tuple[str, str, str, int]],
    imports: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Resolve the words of the scripts to the functions that they name.

    Args:
        symbols: The shell symbol records.
        words: The words of ``ShellIndex.words``.
        imports: The resolved ``import`` references between shell modules.

    Returns:
        One ``call`` reference for each caller, function, and line.
    """

    defined: dict[str, dict[str, str]] = defaultdict(dict)
    for row in symbols:
        if row["kind"] == "function" and row["variant_of"] is None:
            defined[row["module"]][row["name"]] = row["symbol_id"]
    loads: dict[str, set[str]] = defaultdict(set)
    linked: dict[str, set[str]] = defaultdict(set)
    for reference in imports:
        caller = reference["caller"].partition(":")[0]
        callee = reference["callee"]
        if caller != callee:
            loads[caller].add(callee)
            linked[caller].add(callee)
            linked[callee].add(caller)
    seen: set[tuple[str, str, int]] = set()
    references: list[dict[str, Any]] = []
    cache: dict[str, list[list[str]]] = {}
    for file, caller, name, line in words:
        if file not in cache:
            cache[file] = [[file], _reach(file, loads), _reach(file, linked)]
        for modules in cache[file]:
            callees = [defined[module][name] for module in modules if name in defined[module]]
            if callees:
                break
        for callee in callees:
            key = (caller, callee, line)
            if key not in seen:
                seen.add(key)
                references.append(
                    {
                        "caller": caller,
                        "callee": callee,
                        "kind": "call",
                        "file": file,
                        "line": line,
                    }
                )
    return references


def _reach(start: str, edges: Mapping[str, set[str]]) -> list[str]:
    """Return the modules that ``edges`` reach from ``start``, without it, nearest first."""

    order: list[str] = []
    seen = {start}
    queue = deque([start])
    while queue:
        for module in sorted(edges.get(queue.popleft(), ())):
            if module not in seen:
                seen.add(module)
                order.append(module)
                queue.append(module)
    return order


def _record(
    file: str, kind: str, name: str, parent: str | None, start: int, end: int, test: bool
) -> dict[str, Any]:
    """Return a symbol record with the fields of the Python records."""

    return {
        "symbol_id": file,
        "language": "shell",
        "kind": kind,
        "name": name,
        "module": file,
        "qualname": "",
        "parent": parent,
        "file": file,
        "start_line": start,
        "end_line": end,
        "signature": "",
        "docstring": "",
        "decorators": [],
        "bases": [],
        "test": test,
        "main_guard": False,
        "runs_on_import": False,
        "aliases": {},
        "star_imports": [],
        "variant_of": None,
    }


def _caller(spans: Sequence[tuple[int, int, str]], line: int, module: str) -> str:
    """Return the innermost function whose lines hold ``line``, else the module."""

    caller, size = module, None
    for start, end, symbol_id in spans:
        if start <= line <= end and (size is None or end - start < size):
            caller, size = symbol_id, end - start
    return caller


def _source_arguments(code: str) -> list[tuple[int, int]]:
    """Return the first and the end column of the argument of each ``source`` in a code line.

    The code view blanks quoted text, so the argument ends at the first ``;``, ``&``, ``|``,
    or ``)`` of the code, or at the end of the line.
    """

    found: list[tuple[int, int]] = []
    for match in _SOURCE.finditer(code):
        ends = [code.find(character, match.end()) for character in _SOURCE_END]
        found.append((match.end(), min((end for end in ends if end >= 0), default=len(code))))
    return found


def _relative(line: str, match: re.Match[str]) -> str:
    """Return a path without the variable or substitution that starts it.

    ``$here/run.sh``, ``${here}/run.sh``, and ``$(dirname "$0")/run.sh`` give ``run.sh``,
    so the symbol table looks for it beside the script first. A path after a space or a
    quote, such as ``/usr/local/bin/run.sh``, stays absolute.
    """

    path = match[0]
    before = line[: match.start()]
    if before.endswith("$") and "/" in path:
        return path.partition("/")[2]
    if path.startswith("/") and before.endswith(("}", ")")):
        return path[1:]
    return path


def _defines(code: str, match: re.Match[str]) -> bool:
    """Return whether a word is the name in the definition on its line."""

    definition = _DEFINITION.match(code)
    if definition is None:
        return False
    group = "keyword" if definition["keyword"] else "plain"
    return definition.start(group) == match.start()


def _functions(view: _View) -> list[tuple[str, int, int]]:
    """Return the name, first line, and last line of each function, in line order.

    Raises:
        ValueError: If a function body does not end.
    """

    found: list[tuple[str, int, int]] = []
    for index, line in enumerate(view.code):
        match = _DEFINITION.match(line)
        if match is None:
            continue
        name = match["keyword"] or match["plain"]
        if match["brace"]:
            open_line, open_column = index, match.start("brace")
        else:
            following = next(
                (
                    later
                    for later in range(index + 1, len(view.code))
                    if view.code[later].strip()
                ),
                None,
            )
            if following is None or not view.code[following].lstrip().startswith("{"):
                continue
            open_line = following
            open_column = len(view.code[following]) - len(view.code[following].lstrip())
        end = _body_end(view.code, open_line, open_column)
        if end is None:
            raise ValueError(f"{_PARSE_ERROR}: {name} at line {index + 1}")
        found.append((name, index + 1, end + 1))
    return found


def _body_end(code: Sequence[str], line: int, column: int) -> int | None:
    """Return the index of the line with the brace that closes the brace at a place."""

    depth = 0
    for index in range(line, len(code)):
        text = code[index]
        start = column if index == line else 0
        for position in range(start, len(text)):
            character = text[position]
            before = text[position - 1] if position else " "
            after = text[position + 1] if position + 1 < len(text) else " "
            if character == "{" and before in _OPEN_BEFORE and after.isspace():
                depth += 1
            elif character == "}" and before in _CLOSE_BEFORE and after in _CLOSE_AFTER:
                depth -= 1
                if depth == 0:
                    return index
    return None


def _scan(lines: Sequence[str]) -> _View:
    """Return the code and word views of the lines of a script.

    A quote or a substitution can go on to later lines. A here-document starts after the line
    that opens it and ends at its delimiter line, which ``<<-`` lets start with tabs.
    """

    code: list[str] = []
    words: list[str] = []
    stack: tuple[str, ...] = ()
    index = 0
    while index < len(lines):
        line_code, line_words, stack, heredocs = _scan_line(lines[index], stack)
        code.append(line_code)
        words.append(line_words)
        index += 1
        for delimiter, tabs in heredocs:
            while index < len(lines):
                body = lines[index]
                index += 1
                code.append("")
                done = (body.lstrip("\t") if tabs else body) == delimiter
                words.append("" if done else body)
                if done:
                    break
    return _View(code, words)


def _scan_line(
    line: str, stack: tuple[str, ...]
) -> tuple[str, str, tuple[str, ...], list[tuple[str, bool]]]:
    """Scan one line from a stack of open quotes and substitutions.

    The stack holds ``'``, ``$'``, and ``"`` for a quote, ``$(`` and ``(`` for a command
    substitution and a group in it, ``${`` for a parameter expansion, and a backquote. A quote
    in a substitution starts a new level, as in ``"$(command "argument")"``. The code view
    blanks each character in a quote, so only the braces of the code remain.

    Returns:
        The line in the code view, the line in the word view, the stack at its end, and the
        delimiter of each here-document that it opens, with whether ``<<-`` strips tabs.
    """

    code: list[str] = []
    words: list[str] = []
    heredocs: list[tuple[str, bool]] = []
    levels = list(stack)
    position = 0
    while position < len(line):
        character = line[position]
        top = levels[-1] if levels else None
        quoted = any(level in _QUOTES for level in levels)
        width = 1
        if top == "'":
            if character == "'":
                levels.pop()
        elif character == "\\":
            width = 2
        elif top == "$'":
            if character == "'":
                levels.pop()
        elif top == '"':
            if character == '"':
                levels.pop()
            elif line.startswith(("$(", "${"), position):
                levels.append(line[position : position + 2])
                width = 2
            elif character == "`":
                levels.append(character)
        else:
            if (
                character == "#"
                and top != "${"
                and (position == 0 or line[position - 1] in _COMMENT_START)
            ):
                break
            if line.startswith(("$(", "${", "$'"), position):
                levels.append(line[position : position + 2])
                width = 2
            elif character == "'" and not (top == "${" and quoted):
                levels.append(character)
            elif character == '"':
                levels.append(character)
            elif character == "`":
                if top == "`":
                    levels.pop()
                else:
                    levels.append(character)
            elif character == "(" and top in {"$(", "("}:
                levels.append(character)
            elif character == ")" and top in {"$(", "("}:
                levels.pop()
            elif character == "}" and top == "${":
                levels.pop()
            elif (
                line.startswith("<<", position)
                and "<<<" not in line[max(position - 1, 0) : position + 3]
            ):
                heredoc = _HEREDOC.match(line, position)
                if heredoc is not None:
                    delimiter = heredoc[2] or heredoc[3] or heredoc[4]
                    heredocs.append((delimiter, heredoc[1] == "-"))
                    width = len(heredoc[0])
        text = line[position : position + width]
        blank = quoted or any(level in _QUOTES for level in levels)
        code.append(" " * len(text) if blank else text)
        words.append(text)
        position += width
    return "".join(code), "".join(words), tuple(levels), heredocs


def _leading_comment(lines: Sequence[str]) -> str:
    """Return the first comment lines of a script, after its shebang and its directives."""

    text: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#!") and not text:
            continue
        if not stripped.startswith("#"):
            break
        body = stripped.lstrip("#").strip()
        if not body.startswith("shellcheck "):
            text.append(body)
    return "\n".join(text).strip()


def _comment_above(lines: Sequence[str], start: int) -> str:
    """Return the comment lines directly above the definition on line ``start``."""

    text: list[str] = []
    for index in range(start - 2, -1, -1):
        stripped = lines[index].strip()
        if not stripped.startswith("#") or stripped.startswith("#!"):
            break
        text.append(stripped.lstrip("#").strip())
    return "\n".join(reversed(text)).strip()


def _code_hash(lines: Sequence[str]) -> str:
    """Return the hash of code lines without comments, blank lines, or the spacing of words."""

    words = [" ".join(line.split()) for line in lines]
    code = "\n".join(line for line in words if line)
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:16]


def _executable_paths(root: Path) -> set[str]:
    """Return the tracked paths that Git keeps with the executable mode.

    Raises:
        subprocess.CalledProcessError: If ``git`` fails, such as outside a repository.
    """

    listing = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-s", "-z"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    found: set[str] = set()
    for entry in listing.split("\0"):
        meta, _, path = entry.partition("\t")
        if meta.startswith("100755 "):
            found.add(path)
    return found

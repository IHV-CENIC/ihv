"""Preview or apply line wrapping for long Python string literals without AST changes."""

from __future__ import annotations

import argparse
import ast
import difflib
import io
from pathlib import Path
import tokenize


def wrap_literals(source: str, width: int = 95) -> str:
    """Split string constants and require an identical parsed syntax tree."""
    tree = ast.parse(source)
    docstring_spans = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node, clean=False) is not None:
                docstring = node.body[0]
                docstring_spans.add(
                    (docstring.lineno, docstring.end_lineno or docstring.lineno)
                )
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.STRING:
            continue
        if any(start <= token.start[0] <= end for start, end in docstring_spans):
            continue
        line = lines[token.start[0] - 1]
        token_lines = lines[token.start[0] - 1 : token.end[0]]
        if max(len(part.rstrip("\r\n")) for part in token_lines) <= width:
            continue
        try:
            value = ast.literal_eval(token.string)
        except (ValueError, SyntaxError):
            continue
        if not isinstance(value, (str, bytes)):
            continue
        indent = line[: len(line) - len(line.lstrip())]
        available = max(12, width - len(indent) - 8)
        if len(repr(value)) <= available:
            available = max(8, len(repr(value)) // 2)
        pieces = []
        while value:
            length = min(len(value), available)
            while len(repr(value[:length])) > available and length > 1:
                length -= 1
            pieces.append(repr(value[:length]))
            value = value[length:]
        if len(pieces) < 2:
            continue
        replacement = (
            "(\n" + "".join(indent + "    " + p + "\n" for p in pieces) + indent + ")"
        )
        start = offsets[token.start[0] - 1] + token.start[1]
        stop = offsets[token.end[0] - 1] + token.end[1]
        edits.append((start, stop, replacement))
    original_tree = ast.dump(ast.parse(source))
    result = source
    for start, stop, replacement in reversed(edits):
        candidate = result[:start] + replacement + result[stop:]
        try:
            candidate_tree = ast.dump(ast.parse(candidate))
        except SyntaxError:
            # Adjacent literals can require a shared parenthesis rather than one per token.
            continue
        if candidate_tree == original_tree:
            result = candidate
    return result


def main() -> int:
    """Validate every selected file before applying any source changes."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--width", type=int, default=95)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.width < 40:
        parser.error("--width must be at least 40")
    changes = []
    for path in args.paths:
        before = path.read_text(encoding="utf-8")
        after = wrap_literals(before, args.width)
        if before != after:
            changes.append((path, before, after))
    for path, before, after in changes:
        if args.apply:
            path.write_text(after, encoding="utf-8")
        else:
            print(
                "".join(
                    difflib.unified_diff(
                        before.splitlines(True),
                        after.splitlines(True),
                        fromfile=str(path),
                        tofile=str(path),
                    )
                ),
                end="",
            )
    print(f"{'Updated' if args.apply else 'Would update'} {len(changes)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

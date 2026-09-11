"""Preview or apply mapped docstrings while preserving executable Python syntax."""

from __future__ import annotations

import argparse
import ast
import difflib
import io
import json
import tokenize
from pathlib import Path

from dev.check_source_preservation import normalized_python


DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def document_source(source: str, summaries: dict[str, str]) -> tuple[str, set[str]]:
    """Insert missing module-level definition docstrings and reject conflicting text."""
    lines = source.splitlines(keepends=True)
    edits = []
    matched = set()
    for node in ast.parse(source).body:
        if not isinstance(node, DEFINITIONS) or node.name not in summaries:
            continue
        summary = summaries[node.name]
        if not isinstance(summary, str):
            raise ValueError(f"Docstring for {node.name} must be a string")
        matched.add(node.name)
        existing = ast.get_docstring(node, clean=False)
        if existing is not None:
            if existing != summary:
                raise ValueError(f"Definition {node.name} already has a different docstring")
            continue
        first = node.body[0]
        decorators = first.decorator_list if isinstance(first, DEFINITIONS) else []
        row = first.lineno - 1
        if decorators:
            # INDENT starts at the decorator's @, including parenthesized expressions.
            row = next(
                token.start[0] - 1
                for token in tokenize.generate_tokens(io.StringIO(source).readline)
                if token.type == tokenize.INDENT
                and node.lineno < token.start[0] <= first.lineno
            )
        if row <= node.lineno - 1:
            raise ValueError(f"Definition {node.name} must have a multiline body")
        indent = lines[row][: len(lines[row]) - len(lines[row].lstrip())]
        edits.append((row, indent + repr(summary) + "\n"))
    for row, rendered in reversed(edits):
        lines.insert(row, rendered)
    result = "".join(lines)
    if normalized_python(source) != normalized_python(result):
        raise ValueError("Docstring insertion changed executable Python syntax")
    return result, matched


def main(argv: list[str] | None = None) -> int:
    """Validate the complete mapping before changing any selected file."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mapping", type=Path, help="JSON name-to-summary or path-to-mapping object"
    )
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    mapping = json.loads(args.mapping.read_text())
    if not isinstance(mapping, dict) or not mapping:
        parser.error("Mapping must be a nonempty JSON object")
    per_file = all(isinstance(value, dict) for value in mapping.values())
    if not per_file and not all(isinstance(value, str) for value in mapping.values()):
        parser.error("Mapping values must all be strings or all be per-file objects")
    changes = []
    unmatched = set(mapping)
    for path in args.paths:
        summaries = mapping.get(str(path), {}) if per_file else mapping
        before = path.read_text(encoding="utf-8")
        after, matched = document_source(before, summaries)
        if per_file:
            missing = set(summaries) - matched
            if missing:
                raise ValueError(f"Unmatched definitions in {path}: {sorted(missing)}")
            unmatched.discard(str(path))
        else:
            unmatched -= matched
        if after != before:
            changes.append((path, before, after))
    if unmatched:
        raise ValueError(f"Unmatched mapping entries: {sorted(unmatched)}")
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

"""Compare Python logic or shell headers across two source files."""

from __future__ import annotations

import argparse
import ast
from pathlib import Path


class StripDocstrings(ast.NodeTransformer):
    """Remove documentation strings while retaining executable syntax."""

    def strip(self, node):
        """Remove one leading docstring from a module, class, or function."""
        if (
            node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            node.body = node.body[1:]
            if not node.body and not isinstance(node, ast.Module):
                node.body = [ast.Pass()]
        return self.generic_visit(node)

    visit_Module = strip
    visit_ClassDef = strip
    visit_FunctionDef = strip
    visit_AsyncFunctionDef = strip


def normalized_python(source: str) -> str:
    """Return executable Python syntax without comments or docstrings."""
    return ast.dump(
        StripDocstrings().visit(ast.parse(source, type_comments=True)),
        include_attributes=False,
    )


def shell_body(source: str) -> str:
    """Remove the leading shell comment block and preserve the complete body."""
    lines = source.splitlines(keepends=True)
    interpreters = []
    while lines and (not lines[0].strip() or lines[0].lstrip().startswith("#")):
        line = lines.pop(0)
        if line.startswith("#!"):
            interpreters.append(line)
    return "".join(interpreters + lines)


def main() -> int:
    """Compare two local source snapshots and fail when executable content differs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--kind", choices=("python", "shell-header"), default="python")
    args = parser.parse_args()
    normalize = normalized_python if args.kind == "python" else shell_body
    equal = normalize(args.before.read_text()) == normalize(args.after.read_text())
    print("Source preserved" if equal else "Executable source differs")
    return 0 if equal else 1


if __name__ == "__main__":
    raise SystemExit(main())

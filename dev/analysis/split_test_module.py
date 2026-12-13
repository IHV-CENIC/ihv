"""Split one oversized pytest module into per-owner files without editing test bodies.

The splitter is source-preserving: each top-level definition (including its decorators) is
copied verbatim into its target file, imports are re-derived from the names each group actually
references, and shared fixtures move to one support module. Verify a split with
``--verify <original-git-ref>`` to compare unparsed ASTs before and after.

Usage:
    python dev/analysis/split_test_module.py plan  tests/test_x.py
    python dev/analysis/split_test_module.py split tests/test_x.py --config tmp/split_x.json
    python dev/analysis/split_test_module.py verify tests/test_x.py
        --ref HEAD --prefix tests/test_x_
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import re
import subprocess

FIRST_PARTY_ROOTS = {
    "dashboard",
    "map",
    "scripts",
    "tests",
    "gis",
    "splat",
    "storage",
    "vision",
}
THIRD_PARTY_ROOTS = {"pytest", "yaml", "fastapi", "psycopg", "requests", "dagster"}


def node_start(node: ast.stmt) -> int:
    """Return the first source line of a statement, including any decorators."""

    decorators = getattr(node, "decorator_list", [])
    return min([node.lineno, *(item.lineno for item in decorators)])


def apply_renames(text: str, renames: dict[str, str]) -> str:
    "Rename whole identifiers only, so `_payload` never rewrites `historical_event_payload`."

    for old, new in renames.items():
        text = re.sub(rf"(?<![A-Za-z0-9_]){re.escape(old)}\b", new, text)
    return text


def load(path: Path) -> tuple[list[str], ast.Module]:
    """Return a module's source lines and parsed tree."""

    source = path.read_text(encoding="utf-8")
    return source.splitlines(keepends=True), ast.parse(source)


def plan(path: Path) -> None:
    """Print every top-level definition with decorator-aware line ranges."""

    lines, tree = load(path)
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        name = getattr(node, "name", "")
        if isinstance(node, ast.Assign):
            name = ", ".join(t.id for t in node.targets if isinstance(t, ast.Name))
        start = node_start(node)
        print(f"{start:5d}-{node.end_lineno:5d} {type(node).__name__:12s} {name}")


def alias_index(tree: ast.Module) -> dict[str, tuple[str | None, str]]:
    """Map bound names to source modules and import text, including explicit aliases."""

    index: dict[str, tuple[str | None, str]] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                binding = (
                    alias.name if alias.asname is None else f"{alias.name} as {alias.asname}"
                )
                index[alias.asname or alias.name.split(".")[0]] = (None, binding)
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for alias in node.names:
                index[alias.asname or alias.name] = (node.module, alias.name)
    return index


def render_imports(names: set[str], index: dict[str, tuple[str | None, str]]) -> str:
    """Render sorted import blocks that preserve each referenced alias."""

    grouped: dict[str, list[str]] = {}
    plain: list[str] = []
    for alias in sorted(names):
        if alias not in index:
            continue
        module, original = index[alias]
        if module is None:
            plain.append(f"import {original}")
        else:
            grouped.setdefault(module, []).append(
                original if alias == original else f"{original} as {alias}"
            )
    statements = [
        f"from {m} import " + ", ".join(sorted(e)) for m, e in grouped.items()
    ] + plain

    def module_of(statement: str) -> str:
        match = re.match(r"(?:from|import)\s+([\w.]+)", statement)
        assert match, statement
        return match.group(1)

    blocks: dict[str, list[str]] = {"stdlib": [], "third": [], "first": []}
    for statement in statements:
        root = module_of(statement).split(".")[0]
        key = (
            "first"
            if root in FIRST_PARTY_ROOTS
            else "third"
            if root in THIRD_PARTY_ROOTS
            else "stdlib"
        )
        blocks[key].append(statement)
    return "\n\n".join(
        "\n".join(sorted(group, key=module_of)) for group in blocks.values() if group
    )


def split(path: Path, config_path: Path) -> None:
    """Write the support module and per-owner test files described by a JSON config."""

    config = json.loads(config_path.read_text(encoding="utf-8"))
    lines, tree = load(path)
    index = alias_index(tree)
    by_start = {node_start(node): node for node in tree.body}
    renames: dict[str, str] = config.get("renames", {})
    shared_names = set(config["support"]["names"])

    def source_of(starts: list[int]) -> str:
        parts = []
        for start in sorted(starts):
            node = by_start[start]
            parts.append("".join(lines[start - 1 : node.end_lineno]).rstrip("\n"))
        return apply_renames("\n\n\n".join(parts), renames)

    support = config["support"]
    support_body = source_of(support["statements"])
    support_text = (
        f'"""{support["docstring"]}"""\n\nfrom __future__ import annotations\n\n'
        + render_imports(set(re.findall(r"\b\w+\b", support_body)), index)
        + "\n\n\n"
        + support_body
        + "\n\n\n__all__ = [\n"
        + "".join(f'    "{name}",\n' for name in sorted(shared_names))
        + "]\n"
    )
    Path(support["path"]).write_text(support_text, encoding="utf-8")
    print(f"{support['path']}: {len(support_text.splitlines())} lines")

    for group in config["groups"]:
        body = source_of(group["statements"])
        referenced = set(re.findall(r"\b\w+\b", body))
        shared = sorted(referenced & shared_names)
        parts = [render_imports(referenced, index)]
        if shared:
            module = support["path"].removesuffix(".py").replace("/", ".")
            parts.append(f"from {module} import " + ", ".join(shared))
        text = (
            f'"""{group["docstring"]}"""\n\nfrom __future__ import annotations\n\n'
            + "\n\n".join(p for p in parts if p)
            + "\n\n\n"
            + body
            + "\n"
        )
        Path(group["path"]).write_text(text, encoding="utf-8")
        print(f"{group['path']}: {len(text.splitlines())} lines, shared={shared}")


def definitions(source: str, skip: set[str]) -> dict[str, str]:
    """Return unparsed top-level definitions keyed by name."""

    return {
        node.name: ast.unparse(node)
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and node.name not in skip
    }


def verify(path: Path, ref: str, prefix: str, config_path: Path) -> int:
    """Compare every moved definition against the pre-split revision."""

    config = json.loads(config_path.read_text(encoding="utf-8"))
    renames: dict[str, str] = config.get("renames", {})
    original = subprocess.run(
        ["git", "show", f"{ref}:{path}"], capture_output=True, text=True, check=True
    ).stdout
    before = definitions(original, set(renames))
    after: dict[str, str] = {}
    for candidate in sorted(Path(prefix).parent.glob(f"{Path(prefix).name}*.py")):
        for name, body in definitions(candidate.read_text(encoding="utf-8"), set()).items():
            assert name not in after, f"duplicate definition {name}"
            after[name] = body
    if set(before) != set(after):
        print("definition sets differ:", set(before) ^ set(after))
        return 1
    mismatched = []
    for name, body in before.items():
        if apply_renames(body, renames) != after[name]:
            mismatched.append(name)
    tests = sum(1 for name in before if name.startswith("test_"))
    print(f"definitions={len(before)} tests={tests} mismatches={mismatched or 'none'}")
    return 1 if mismatched else 0


def main(argv: list[str] | None = None) -> int:
    """Run the requested splitter command."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("plan", "split", "verify"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--prefix", default="")
    args = parser.parse_args(argv)
    if args.command == "plan":
        plan(args.path)
        return 0
    if args.command == "split":
        split(args.path, args.config)
        return 0
    return verify(args.path, args.ref, args.prefix, args.config)


if __name__ == "__main__":
    raise SystemExit(main())

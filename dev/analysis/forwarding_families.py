"""Group production forwarding functions by the call target they expose."""

from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
SKIPPED_PARTS = {"_vendor", "metadata", "reference", "tests", "tmp"}


@dataclass(frozen=True)
class Forwarder:
    """Describe one single-call production function."""

    path: Path
    owner: str
    name: str
    line: int
    target: str


def tracked_python_paths() -> list[Path]:
    """Return tracked first-party production Python paths."""

    output = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--", "*.py"],
        check=True,
        capture_output=True,
    ).stdout
    return [
        ROOT / relative
        for raw in output.split(b"\0")
        if raw
        for relative in (Path(raw.decode()),)
        if not any(part in SKIPPED_PARTS for part in relative.parts)
    ]


def _forwarding_call(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> ast.Call | None:
    """Return the sole forwarded call after ignoring a leading docstring."""

    body = list(node.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    if len(body) != 1:
        return None
    statement = body[0]
    if isinstance(statement, ast.Return) and isinstance(statement.value, ast.Call):
        return statement.value
    if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
        return statement.value
    return None


def forwarders() -> list[Forwarder]:
    """Return production forwarders with their lexical owner and call target."""

    records: list[Forwarder] = []
    for path in tracked_python_paths():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        relative = path.relative_to(ROOT)
        for top_level in tree.body:
            owner = "<module>"
            nodes: list[ast.AST] = [top_level]
            if isinstance(top_level, ast.ClassDef):
                owner = top_level.name
                nodes = list(top_level.body)
            for node in nodes:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                call = _forwarding_call(node)
                if call is None:
                    continue
                records.append(
                    Forwarder(
                        path=relative,
                        owner=owner,
                        name=node.name,
                        line=node.lineno,
                        target=ast.unparse(call.func),
                    )
                )
    return records


def _display(group: list[Forwarder]) -> None:
    """Print one forwarder group in stable location order."""

    for item in sorted(group, key=lambda value: (str(value.path), value.line)):
        print(f"  {item.path}:{item.line}:{item.owner}.{item.name} -> {item.target}")


def main() -> None:
    """Print same-owner and cross-module forwarding families."""

    records = forwarders()
    owner_groups: dict[tuple[Path, str, str], list[Forwarder]] = defaultdict(list)
    target_groups: dict[str, list[Forwarder]] = defaultdict(list)
    for item in records:
        owner_groups[(item.path, item.owner, item.target)].append(item)
        target_groups[item.target].append(item)

    same_owner = [group for group in owner_groups.values() if len(group) >= 2]
    same_owner.sort(key=lambda group: (-len(group), str(group[0].path), group[0].line))
    print(f"same_owner_forwarding_families={len(same_owner)}")
    for group in same_owner:
        print(f"OWNER target={group[0].target} members={len(group)}")
        _display(group)

    cross_module = [
        group for group in target_groups.values() if len({item.path for item in group}) >= 2
    ]
    cross_module.sort(
        key=lambda group: (-len(group), group[0].target, str(group[0].path), group[0].line)
    )
    print(f"cross_module_forwarding_families={len(cross_module)}")
    for group in cross_module:
        print(f"TARGET target={group[0].target} members={len(group)}")
        _display(group)


if __name__ == "__main__":
    main()

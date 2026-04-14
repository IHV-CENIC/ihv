"""Regression coverage for first-party Python docstrings and shell headers."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path


WORKSPACE_ROOT = Path(__file__).resolve().parents[1]

PYTHON_ROOTS = (
    WORKSPACE_ROOT / "scripts",
    WORKSPACE_ROOT / "mcp" / "src" / "ihv",
    WORKSPACE_ROOT / "mcp" / "scripts",
    WORKSPACE_ROOT / "splat",
    WORKSPACE_ROOT / "tests",
)

SHELL_ROOTS = (
    WORKSPACE_ROOT / "scripts",
    WORKSPACE_ROOT / "mcp" / "scripts",
    WORKSPACE_ROOT / "splat",
)

SKIP_PARTS = {
    ".venv",
    "__pycache__",
    "metadata",
    "tmp",
    "node_modules",
    "3dgrut",
    "_wip",
}


def should_skip(path: Path) -> bool:
    """Return whether the given path falls under a skipped subtree."""

    return any(part in SKIP_PARTS for part in path.parts)


def iter_python_files() -> list[Path]:
    """Return sorted first-party Python files that should keep docstrings."""

    files: set[Path] = set()
    for root in PYTHON_ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if should_skip(path):
                continue
            files.add(path)
    return sorted(files)


def iter_shell_files() -> list[Path]:
    """Return sorted first-party shell scripts that should keep header comments."""

    files: set[Path] = set()
    for root in SHELL_ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*.sh"):
            if should_skip(path):
                continue
            files.add(path)
    return sorted(files)


def audit_python_file(path: Path) -> list[str]:
    """Collect missing Python module, class, and function docstrings for one file."""

    relative_path = path.relative_to(WORKSPACE_ROOT).as_posix()
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    findings: list[str] = []
    if not ast.get_docstring(tree, clean=False):
        findings.append(f"{relative_path}: missing module docstring")

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if ast.get_docstring(node, clean=False):
                continue
            kind = node.__class__.__name__.replace("Def", "").lower()
            findings.append(f"{relative_path}: missing {kind} docstring for {node.name}")
    return findings


def audit_shell_file(path: Path) -> list[str]:
    """Collect missing top-of-file shell header comments for one script."""

    relative_path = path.relative_to(WORKSPACE_ROOT).as_posix()
    lines = path.read_text(encoding="utf-8").splitlines()
    meaningful_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#!/"):
            continue
        if stripped.startswith("set -"):
            continue
        meaningful_lines.append(stripped)
        if len(meaningful_lines) >= 8:
            break

    if not meaningful_lines:
        return [f"{relative_path}: missing shell header comments"]

    header_lines: list[str] = []
    for line in meaningful_lines:
        if line.startswith("#"):
            header_lines.append(line)
            continue
        if header_lines:
            break
        return [f"{relative_path}: missing shell header comments"]

    if not header_lines:
        return [f"{relative_path}: missing shell header comments"]
    return []


def collect_documentation_findings() -> list[str]:
    """Return the current documentation coverage gaps across first-party code."""

    findings: list[str] = []
    for path in iter_python_files():
        findings.extend(audit_python_file(path))
    for path in iter_shell_files():
        findings.extend(audit_shell_file(path))
    return findings


class DocumentationCoverageTests(unittest.TestCase):
    """Guard the repo-wide docstring and shell-header documentation contract."""

    def test_first_party_python_and_shell_docs_remain_current(self) -> None:
        findings = collect_documentation_findings()
        if findings:
            self.fail("\n".join(findings))


if __name__ == "__main__":
    unittest.main()

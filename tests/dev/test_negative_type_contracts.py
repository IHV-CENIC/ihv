"""Retain negative type contracts without including invalid fixtures in normal Mypy scans."""

import ast
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/typing_fixtures"


@pytest.mark.parametrize(
    "name,diagnostic",
    [
        ("odm_protocol_writes", "read-only"),
        ("report_option_writes", "read-only"),
        ("influx_client_api", 'has no attribute "missing_notebook_api"'),
    ],
)
def test_negative_contracts(name: str, diagnostic: str, tmp_path: Path) -> None:
    """Reject each forbidden operation while accepting the corresponding valid fixture."""
    source = (FIXTURES / f"{name}.py.fixture").read_text()
    tree = ast.parse(source)
    rejected = [
        node
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Attribute) for t in node.targets)
        )
        or (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "missing_notebook_api"
        )
    ]
    assert rejected
    fixture = tmp_path / f"{name}.py"
    fixture.write_text(source)
    command = [
        sys.executable,
        "-m",
        "mypy",
        "--explicit-package-bases",
        "--follow-imports=silent",
        "--no-error-summary",
        "--no-pretty",
        str(fixture),
    ]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 1, result.stdout + result.stderr
    errors = [line for line in result.stdout.splitlines() if ": error:" in line]
    assert len(errors) == len(rejected), result.stdout + result.stderr
    assert all(diagnostic in line for line in errors), result.stdout
    lines = source.splitlines(keepends=True)
    for node in sorted(rejected, key=lambda item: item.lineno, reverse=True):
        indent = lines[node.lineno - 1][
            : len(lines[node.lineno - 1]) - len(lines[node.lineno - 1].lstrip())
        ]
        lines[node.lineno - 1 : node.end_lineno] = [indent + "pass\n"]
    fixture.write_text("".join(lines))
    valid = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert valid.returncode == 0, valid.stdout + valid.stderr

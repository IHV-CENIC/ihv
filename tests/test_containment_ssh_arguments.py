"""Pin containment SSH options and isolated filename imports without operational execution."""

import ast
from pathlib import Path
import subprocess
import sys

import pytest

from security.operations.credential_containment.ssh_arguments import SSH_ARGUMENTS


ROOT = Path(__file__).resolve().parents[1]
CALLERS = [
    "input-probe.py",
    "health_assurance.py",
    "storage_verification.py",
    "run-archive-rotation.py",
    "remote-inventory-probe.py",
    "rotate-key.py",
    "assurance/run-ledger.py",
]
EXPECTED = [
    "ssh",
    "-b",
    "192.168.2.6",
    "-i",
    "/Users/josephording/.ssh/id_ed25519_ihv_backup",
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=10",
    "ihv@ihv-mac-studio",
]


@pytest.mark.parametrize("caller", CALLERS)
def test_containment_callers_keep_exact_ssh_options(caller):
    """Each caller receives the fixed options in order and can append its command locally."""
    path = ROOT / "security/operations/credential_containment" / caller
    tree = ast.parse(path.read_text())
    assignment = next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "ssh" for t in n.targets)
    )
    value = eval(
        compile(ast.Expression(assignment.value), str(path), "eval"),
        {"_SSH_ARGUMENTS": SSH_ARGUMENTS},
    )
    assert value == EXPECTED
    value.append("remote command")
    assert list(SSH_ARGUMENTS) == EXPECTED


@pytest.mark.parametrize("caller", [name for name in CALLERS if "-" in name])
def test_containment_filename_imports_without_pythonpath(tmp_path, caller):
    """Run only imports and bootstrap code, excluding credential reads and remote actions."""
    path = ROOT / "security/operations/credential_containment" / caller
    tree = ast.parse(path.read_text())
    nodes = [
        node
        for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
        or (isinstance(node, ast.If) and "__package__" in ast.unparse(node.test))
    ]
    program = "__file__ = " + repr(str(path)) + "\n__package__ = None\n"
    program += ast.unparse(ast.Module(body=nodes, type_ignores=[]))
    program += "\nassert _SSH_ARGUMENTS[0] == 'ssh'\n"
    completed = subprocess.run(
        [sys.executable, "-I", "-c", program],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr

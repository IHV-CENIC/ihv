"""Check source loading in containment scripts without executing their operational bodies."""

import ast
from pathlib import Path
import shlex

import pytest


ROOT = Path(__file__).resolve().parents[2]
CASES = [
    (
        "security/operations/credential_containment/run-archive-rotation.py",
        "remote_code",
        "security/operations/credential_containment/rotate-archive-tokens.py",
    ),
    (
        "security/operations/credential_containment/rotate-key.py",
        "check",
        "security/operations/credential_containment/preflight-storage.py",
    ),
    (
        "security/operations/credential_containment/remote-inventory-probe.py",
        "source",
        "security/operations/credential_containment/consumer-inventory.py",
    ),
    (
        "security/operations/credential_containment/assurance/run-ledger.py",
        "command",
        "security/operations/credential_containment/assurance/live-ledger.py",
    ),
]


@pytest.mark.parametrize("script,variable,source", CASES)
def test_containment_payload_reads_maintained_source(
    tmp_path, monkeypatch, script, variable, source
):
    """Evaluate source loading alone and preserve remote text or parsed inventory."""
    script_path = ROOT / script
    source_text = (ROOT / source).read_text()
    tree = ast.parse(script_path.read_text())
    expression = next(
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == variable for target in node.targets
        )
    )
    monkeypatch.chdir(tmp_path)
    value = eval(
        compile(ast.Expression(expression), script, "eval"),
        {
            "Path": Path,
            "__file__": str(script_path),
            "shlex": shlex,
            "ast": ast,
            "r": Path("tmp/task-credential-containment"),
            "root": Path("tmp/task-credential-containment"),
        },
    )
    if variable == "source":
        assert ast.dump(value) == ast.dump(ast.parse(source_text))
    elif variable == "command":
        assert shlex.split(value)[-1] == source_text
        assert "exec -T chirpstack-local-replay python -c " in value
    else:
        assert value == source_text
    assert not (tmp_path / "tmp").exists()

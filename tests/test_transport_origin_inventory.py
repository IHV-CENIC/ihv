"""Preserve transport inventory queries, traversal, output, and filename imports."""

import json
import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [("inventory.py", "nrp-thingsboard"), ("inventory-cenic.py", "ihv-cenic")]
OLD_IP = "http://67.58.49.53"
OLD_HOST = "http://thingsboard.nrp-nautilus.io"


@pytest.mark.parametrize(("filename", "namespace"), SCRIPTS)
@pytest.mark.parametrize(
    "case", ["nested", "empty", "invalid_json", "missing_items", "command_error"]
)
def test_inventory_preserves_query_and_output(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    filename: str,
    namespace: str,
    case: str,
) -> None:
    """Use synthetic kubectl data to check paths, ordering, precedence, and failures."""

    payload = {
        "items": [
            {
                "kind": "Deployment",
                "metadata": {"name": "app"},
                "spec": {
                    "containers": [
                        {"env": OLD_IP + " " + OLD_HOST},
                        {"safe": "https://thingsboard.nrp-nautilus.io"},
                    ],
                    "command": "prefix " + OLD_HOST,
                    "ignored": [None, 3, False],
                },
                "data": {"unused": OLD_IP},
            },
            {
                "kind": "ConfigMap",
                "metadata": {"name": "config"},
                "data": {
                    "a/b": OLD_IP,
                    "second": [OLD_HOST],
                },
            },
            {
                "kind": "ConfigMap",
                "metadata": {"name": "null-spec"},
                "spec": None,
                "data": {"ignored": OLD_IP},
            },
            {"kind": "ConfigMap", "metadata": {"name": "empty"}},
        ]
    }
    output = json.dumps(payload).encode()
    error: type[Exception] | None = None
    if case == "empty":
        output = b'{"items": []}'
    elif case == "invalid_json":
        output = b"not json"
        error = json.JSONDecodeError
    elif case == "missing_items":
        output = b"{}"
        error = KeyError
    sender = Mock(return_value=output)
    if case == "command_error":
        sender.side_effect = subprocess.CalledProcessError(7, "kubectl")
        error = subprocess.CalledProcessError
    monkeypatch.setattr(subprocess, "check_output", sender)
    script = ROOT / "security/diagnostics/transport_hardening" / filename
    if error:
        with pytest.raises(error):
            runpy.run_path(str(script), run_name="__main__")
    else:
        runpy.run_path(str(script), run_name="__main__")
    sender.assert_called_once_with(
        [
            "kubectl",
            "get",
            "deployments,statefulsets,cronjobs,configmaps",
            "-n",
            namespace,
            "-o",
            "json",
        ]
    )
    suffix = " contains legacy ThingsBoard HTTP origin\n"
    assert capsys.readouterr().out == (
        "Deployment app /containers/0/env"
        + suffix
        + "Deployment app /command"
        + suffix
        + "ConfigMap config /a/b"
        + suffix
        + "ConfigMap config /second/0"
        + suffix
        if case == "nested"
        else ""
    )


@pytest.mark.parametrize(("filename", "namespace"), SCRIPTS)
def test_inventory_filename_imports_without_pythonpath(
    tmp_path: Path,
    filename: str,
    namespace: str,
) -> None:
    """Run each complete entrypoint outside the repository without network access."""

    script = ROOT / "security/diagnostics/transport_hardening" / filename
    program = (
        "import runpy, subprocess; "
        "subprocess.check_output = lambda args: b'{\"items\": []}'; "
        f"runpy.run_path({str(script)!r}, run_name='__main__')"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", program],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""

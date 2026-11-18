"""Validate the existing source hash contract and local ConfigMap renderer."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from k8s.runtime.immutable_code_configmap import build_immutable_code_configmap

ROOT = Path(__file__).resolve().parents[2]


def _sources(directory: Path) -> list[Path]:
    """Write UTF-8, CRLF, and empty inputs for the source identity contract."""
    result = []
    for name, content in (
        ("alpha.py", b"print('a')\r\n"),
        ("beta.py", "π = 3\n".encode()),
        ("empty.py", b""),
    ):
        path = directory / name
        path.write_bytes(content)
        result.append(path)
    return result


def test_collected_data_and_name_preserve_the_legacy_hash(tmp_path):
    """Keep the exact ordered hash while preserving UTF-8 bytes and line endings."""
    result = build_immutable_code_configmap("fixture", "code", _sources(tmp_path))
    assert result == {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {
            "name": "code-401e716227bf9e47c3a3e7d599694150388c54752e3c948ccf7fa6272479672c",
            "namespace": "fixture",
        },
        "immutable": True,
        "data": {"alpha.py": "print('a')\r\n", "beta.py": "π = 3\n", "empty.py": ""},
    }


def test_source_order_still_changes_the_name(tmp_path):
    """Retain the caller's ordering as part of the existing source identity."""
    sources = _sources(tmp_path)
    first = build_immutable_code_configmap("fixture", "code", sources)
    reversed_inputs = build_immutable_code_configmap("fixture", "code", reversed(sources))
    assert first["data"] == reversed_inputs["data"]
    assert first["metadata"]["name"] != reversed_inputs["metadata"]["name"]


def test_duplicate_keys_cannot_replace_an_earlier_source(tmp_path):
    """Reject basename collisions rather than silently omitting one code file."""
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    for directory in (left, right):
        (directory / "same.py").write_text("content")
    with pytest.raises(ValueError, match="Duplicate source key: same.py"):
        build_immutable_code_configmap(
            "fixture", "code", [left / "same.py", right / "same.py"]
        )


def test_empty_source_set_is_rejected():
    """Require code in a code bundle before rendering a deployment object."""
    with pytest.raises(ValueError, match="At least one source file"):
        build_immutable_code_configmap("fixture", "code", [])


def test_missing_source_keeps_its_read_failure(tmp_path):
    """Propagate unreadable-source failures before returning a partial object."""
    with pytest.raises(FileNotFoundError):
        build_immutable_code_configmap("fixture", "code", [tmp_path / "absent.py"])


def test_renderer_cli_runs_outside_the_checkout(tmp_path):
    """Render JSON from the standalone entrypoint without a cluster or package path."""
    sources = _sources(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "k8s/runtime/immutable_code_configmap.py"),
            "--namespace",
            "fixture",
            "--name-prefix",
            "code",
            *map(str, sources),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == build_immutable_code_configmap(
        "fixture", "code", sources
    )

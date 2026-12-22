"""Contracts of the restart that applies the current node exclusion lists in one patch."""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import textwrap

from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "k8s/nodes/restart_with_current_exclusions.sh"
REGISTRY = {"profiles": {"svc": ["a.example", "b.example"]}}
CONSUMERS = {
    "consumers": [
        {"kind": "Deployment", "namespace": "ns", "name": "web", "profiles": ["svc"]}
    ],
    "unchecked": [],
}
LIVE = {
    "kind": "Deployment",
    "metadata": {"namespace": "ns", "name": "web", "uid": "u-1", "resourceVersion": "42"},
    "spec": {
        "template": {
            "metadata": {"annotations": {"keep": "yes"}},
            "spec": {
                "affinity": {
                    "nodeAffinity": {
                        "requiredDuringSchedulingIgnoredDuringExecution": {
                            "nodeSelectorTerms": [
                                {
                                    "matchExpressions": [
                                        {
                                            "key": "kubernetes.io/hostname",
                                            "operator": "NotIn",
                                            "values": ["a.example"],
                                        }
                                    ]
                                }
                            ]
                        }
                    }
                }
            },
        }
    },
}


def _run(
    tmp_path: Path, consumers: object = CONSUMERS
) -> tuple[subprocess.CompletedProcess, Path]:
    calls = tmp_path / "calls.jsonl"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    # The fake answers only the two calls of the script, and records each call.
    write_executable(
        bin_dir / "kubectl",
        textwrap.dedent(
            f"""\
            #!{sys.executable}
            import json, sys
            args = [a for a in sys.argv[1:] if not a.startswith("--request-timeout=")]
            with open({str(calls)!r}, "a") as out:
                out.write(json.dumps(args) + "\\n")
            if args == ["-n", "ns", "get", "deployment/web", "-o", "json"]:
                print({json.dumps(json.dumps(LIVE))})
            elif args[:4] == ["-n", "ns", "patch", "deployment/web"]:
                print("deployment.apps/web patched")
            else:
                sys.exit(9)
            """
        ),
    )
    registry = tmp_path / "registry.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    index = tmp_path / "consumers.json.gz"
    index.write_bytes(gzip.compress(json.dumps(consumers).encode()))
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{Path(sys.executable).parent}{os.pathsep}/usr/bin:/bin",
        "PYTHONPATH": str(ROOT),
        "POD_NAMESPACE": "ns",
        "KUBECTL_RETRY_ATTEMPTS": "1",
        "IHV_NODE_EXCLUSIONS_PATH": str(registry),
        "IHV_NODE_CONSUMERS_PATH": str(index),
    }
    result = subprocess.run(
        ["bash", str(SCRIPT), "deployment/web"], env=env, capture_output=True, text=True
    )
    return result, calls


def test_the_restart_sets_the_current_list_in_the_same_patch(tmp_path: Path) -> None:
    """Send one patch: object tests, the list test and replace, and the restart annotation."""
    result, calls = _run(tmp_path)

    assert result.returncode == 0, result.stderr
    get, patch = [json.loads(line) for line in calls.read_text().splitlines()]
    assert get == ["-n", "ns", "get", "deployment/web", "-o", "json"]
    assert patch[:6] == ["-n", "ns", "patch", "deployment/web", "--type=json", "-p"]
    ops = json.loads(patch[6])
    values = (
        "/spec/template/spec/affinity/nodeAffinity/requiredDuringSchedulingIgnoredDuringExecution"
        "/nodeSelectorTerms/0/matchExpressions/0/values"
    )
    assert ops[:4] == [
        {"op": "test", "path": "/metadata/uid", "value": "u-1"},
        {"op": "test", "path": "/metadata/resourceVersion", "value": "42"},
        {"op": "test", "path": values, "value": ["a.example"]},
        {"op": "replace", "path": values, "value": ["a.example", "b.example"]},
    ]
    (restart,) = ops[4:]
    assert restart["op"] == "add"
    assert restart["path"] == "/spec/template/metadata/annotations"
    assert restart["value"]["keep"] == "yes"
    assert restart["value"]["kubectl.kubernetes.io/restartedAt"].endswith("Z")
    assert "Deployment ns/web: 1 hostname lists set to the registry" in result.stderr


def test_an_unreadable_index_stops_before_the_patch(tmp_path: Path) -> None:
    """Leave the workload unchanged when the published files cannot be read."""
    result, calls = _run(tmp_path, consumers={"unexpected": []})

    assert result.returncode != 0
    assert [json.loads(line)[2] for line in calls.read_text().splitlines()] == ["get"]

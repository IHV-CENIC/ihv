"""Exercise scoped rendering, registry validation, and review deadlines."""

from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import re
import subprocess

import pytest
import yaml

from scripts.cluster_node_exclusions import (
    MANIFEST,
    ROOT,
    load_manifest,
    render,
    review,
    sync,
)


def test_checked_in_outputs_and_all_static_exclusions_are_managed():
    data = load_manifest(MANIFEST)
    assert sync(data, ROOT, write=False) == []
    files = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.yaml", "*.yml"],
        cwd=ROOT,
        text=True,
    ).splitlines()
    for name in files:
        text = (ROOT / name).read_text()
        expressions = re.findall(
            r"key: kubernetes.io/hostname\s+operator: NotIn\s+([^\n]+)", text
        )
        for expression in expressions:
            assert "# node-exclusions:" in expression, name
            assert name in data["targets"]


def test_render_preserves_other_constraints_and_scopes():
    source = """matchExpressions:
  - key: kubernetes.io/hostname
    operator: NotIn
    values: # node-exclusions: cpu
      - old.example
  - key: nvidia.com/gpu.product
    operator: In
    values:
      - NVIDIA-A100
other:
  values: # node-exclusions: gpu
    - gpu.example
"""
    result = render(source, {"cpu": ["new.example"], "gpu": ["gpu.example"]})
    parsed = yaml.safe_load(result)
    assert parsed["matchExpressions"][0]["values"] == ["new.example"]
    assert parsed["matchExpressions"][1]["values"] == ["NVIDIA-A100"]
    assert parsed["other"]["values"] == ["gpu.example"]
    assert render(result, {"cpu": ["new.example"], "gpu": ["gpu.example"]}) == result


def test_empty_affinity_profiles_fail_before_emitting_invalid_kubernetes():
    source = "values: # node-exclusions: p\n  - node.example\n"
    with pytest.raises(ValueError, match="empty profile"):
        render(source, {"p": []})


def test_review_is_due_on_deadline_and_never_mutates_policy():
    data = load_manifest(MANIFEST)
    original = deepcopy(data)
    first = next(iter(data["nodes"]))
    data["nodes"] = {first: {**data["nodes"][first], "review_due": "2026-10-01"}}
    assert review(data, date(2026, 9, 30))["due"] == []
    report = review(data, date(2026, 10, 1))
    assert report["due"][0]["hostname"] == first
    assert report["due"][0]["profiles"]
    assert data["profiles"] == original["profiles"]
    assert review(data, date(2026, 10, 2))["due"]


@pytest.mark.parametrize(
    "fault", ["unknown", "duplicate", "window", "path", "evidence", "empty"]
)
def test_invalid_registry_fails_closed(tmp_path: Path, fault: str):
    data = load_manifest(MANIFEST)
    profile = next(iter(data["profiles"]))
    node = data["profiles"][profile][0]
    if fault == "unknown":
        del data["nodes"][node]
    elif fault == "duplicate":
        data["profiles"][profile].append(node)
    elif fault == "window":
        data["nodes"][node].update(last_reviewed="2026-01-01", review_due="2026-12-31")
    elif fault == "empty":
        data["profiles"]["empty"] = []
    elif fault == "path":
        data["targets"].append("../outside.yaml")
    else:
        data["nodes"][node]["evidence"] = []
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_manifest(path)


def test_check_detects_drift_and_sync_repairs_it(tmp_path: Path):
    target = tmp_path / "pod.yaml"
    target.write_text("values: # node-exclusions: p\n  - stale.example\n")
    data = {"targets": ["pod.yaml"], "profiles": {"p": ["current.example"]}}
    assert sync(data, tmp_path, write=False) == ["pod.yaml"]
    assert "stale.example" in target.read_text()
    assert sync(data, tmp_path, write=True) == ["pod.yaml"]
    assert sync(data, tmp_path, write=False) == []


def test_review_cli_exit_status_and_cronjob_contract():
    result = subprocess.run(
        [
            "python3",
            str(ROOT / "scripts/cluster_node_exclusions.py"),
            "review",
            "--as-of",
            "9999-12-31",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["due"]
    cronjob = yaml.safe_load(
        (ROOT / "dashboard/monitoring/cluster-node-review.yaml").read_text()
    )
    assert cronjob["spec"]["schedule"] == "0 16 * * 1"
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert pod["automountServiceAccountToken"] is False
    assert pod["containers"][0]["command"][4] == "--manifest"

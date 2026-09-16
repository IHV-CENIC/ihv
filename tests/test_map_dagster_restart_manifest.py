"""Contracts for the scheduled Dagster service restart."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "ingestion/dagster/k8s/dagster-restart.yaml"


def _documents() -> list[dict[str, Any]]:
    """Load the object documents from the Dagster restart manifest."""

    return [document for document in yaml.safe_load_all(MANIFEST.read_text()) if document]


def test_restart_job_preserves_replica_counts_and_does_not_retry() -> None:
    """Keep desired counts under controller ownership, including on Job failure."""

    cronjob = next(document for document in _documents() if document["kind"] == "CronJob")
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    assert job_spec["backoffLimit"] == 0
    assert job_spec["activeDeadlineSeconds"] == 2400
    role = next(document for document in _documents() if document["kind"] == "Role")
    assert not any("deployments/scale" in rule["resources"] for rule in role["rules"])


@pytest.mark.parametrize(
    "scenario,expected_code,expected_restarts",
    [
        ("healthy", 0, ["webserver", "daemon"]),
        ("timeout", 1, ["webserver"]),
        ("stopped", 0, ["webserver"]),
        ("invalid_strategy", 1, []),
    ],
)
def test_restart_script_failure_paths(
    tmp_path: Path, scenario: str, expected_code: int, expected_restarts: list[str]
) -> None:
    """Execute the deployed shell with a fake API and inspect its mutation requests."""

    cronjob = next(document for document in _documents() if document["kind"] == "CronJob")
    script = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0][
        "command"
    ][-1]
    fake = tmp_path / "kubectl"
    fake.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, sys\n"
        "a = sys.argv[1:]\n"
        "with open(os.environ['CALL_LOG'], 'a') as f: f.write(json.dumps(a) + '\\n')\n"
        "scenario = os.environ['SCENARIO']\n"
        "if 'get' in a:\n"
        "    daemon = 'map-dagster-daemon' in a\n"
        "    if 'strategy' in a[-1]:\n"
        "        print('RollingUpdate' if daemon and scenario == 'invalid_strategy' "
        "else 'Recreate')\n"
        "    else: print(0 if daemon and scenario == 'stopped' else 1)\n"
        "elif 'rollout' in a and 'status' in a:\n"
        "    sys.exit(1 if scenario == 'timeout' else 0)\n"
        "elif 'rollout' in a and 'restart' in a: pass\n"
        "else: sys.exit('Unexpected mutation: ' + repr(a))\n"
    )
    fake.chmod(0o755)
    log = tmp_path / "calls.jsonl"
    result = subprocess.run(
        ["bash", "-ceu", script],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "SCENARIO": scenario,
            "CALL_LOG": str(log),
        },
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == expected_code, result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert not any("scale" in call or "patch" in call for call in calls)
    restarts = [
        call[-1].removeprefix("deployment/map-dagster-") for call in calls if "restart" in call
    ]
    assert restarts == expected_restarts


def test_restart_service_account_can_patch_deployment_templates() -> None:
    """Give the restart Role the patch verb it needs on Deployments."""

    role = next(document for document in _documents() if document["kind"] == "Role")
    deployment_rule = next(
        rule for rule in role["rules"] if rule["resources"] == ["deployments"]
    )
    assert "patch" in deployment_rule["verbs"]

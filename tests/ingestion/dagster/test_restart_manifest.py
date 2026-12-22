"""Contracts for the scheduled Dagster service restart."""

from __future__ import annotations

import gzip
import json
import os
import subprocess
from pathlib import Path

import pytest

from tests.support.k8s_manifest_support import manifest_resource, pod_spec_of
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "ingestion/deploy/dagster/k8s/dagster-restart.yaml"
# A registry with one profile for both services. The fake's lists match it unless the
# scenario is old_list.
REGISTRY = {"profiles": {"dagster-services": ["a.example", "b.example"]}}
CONSUMERS = {
    "consumers": [
        {
            "kind": "Deployment",
            "namespace": "ihv-cenic",
            "name": name,
            "profiles": ["dagster-services"],
        }
        for name in ("map-dagster-webserver", "map-dagster-daemon")
    ],
    "unchecked": [],
}


def test_restart_job_preserves_replica_counts_and_does_not_retry() -> None:
    """Keep desired counts under controller ownership, including on Job failure."""

    cronjob = manifest_resource(MANIFEST, "CronJob")
    job_spec = cronjob["spec"]["jobTemplate"]["spec"]
    assert job_spec["backoffLimit"] == 0
    assert job_spec["activeDeadlineSeconds"] == 2400
    role = manifest_resource(MANIFEST, "Role")
    assert not any("deployments/scale" in rule["resources"] for rule in role["rules"])


@pytest.mark.parametrize(
    "scenario,expected_code,expected_restarts",
    [
        ("healthy", 0, ["webserver", "daemon"]),
        ("timeout", 1, ["webserver"]),
        ("stopped", 0, ["webserver"]),
        ("invalid_strategy", 1, []),
        ("no_annotations", 0, ["webserver", "daemon"]),
        ("strategy_changed_before_restart", 1, ["webserver"]),
        ("strategy_changed_during_patch", 1, ["webserver"]),
        ("replicas_changed_during_patch", 1, ["webserver"]),
        ("identity_changed_during_patch", 1, ["webserver"]),
        ("version_changed_during_patch", 1, ["webserver"]),
        ("old_list", 0, ["webserver", "daemon"]),
    ],
)
def test_restart_script_failure_paths(
    tmp_path: Path, scenario: str, expected_code: int, expected_restarts: list[str]
) -> None:
    """Execute the deployed shell with a fake API and inspect its mutation requests."""

    cronjob = manifest_resource(MANIFEST, "CronJob")
    script = pod_spec_of(cronjob)["containers"][0]["command"][-1]
    fake = tmp_path / "kubectl"
    write_executable(fake, FAKE_KUBECTL)
    log = tmp_path / "calls.jsonl"
    registry = tmp_path / "registry.json.gz"
    registry.write_bytes(gzip.compress(json.dumps(REGISTRY).encode()))
    consumers = tmp_path / "consumers.json.gz"
    consumers.write_bytes(gzip.compress(json.dumps(CONSUMERS).encode()))
    result = subprocess.run(
        ["bash", "-ceu", script],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "PYTHONPATH": str(ROOT),
            "IHV_NODE_EXCLUSIONS_PATH": str(registry),
            "IHV_NODE_CONSUMERS_PATH": str(consumers),
            "SCENARIO": scenario,
            "CALL_LOG": str(log),
            "ACCEPTED_LOG": str(tmp_path / "accepted.txt"),
            "LIST_LOG": str(tmp_path / "lists.txt"),
        },
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == expected_code, result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert not any("scale" in call or "restart" in call for call in calls)
    accepted = tmp_path / "accepted.txt"
    restarts = accepted.read_text().splitlines() if accepted.exists() else []
    assert restarts == expected_restarts
    lists = tmp_path / "lists.txt"
    replaced = lists.read_text().splitlines() if lists.exists() else []
    assert replaced == (["daemon a.example,b.example"] if scenario == "old_list" else [])


def test_restart_service_account_can_patch_deployment_templates() -> None:
    """Give the restart Role the patch verb it needs on Deployments."""

    role = manifest_resource(MANIFEST, "Role")
    deployment_rule = next(
        rule for rule in role["rules"] if rule["resources"] == ["deployments"]
    )
    assert "patch" in deployment_rule["verbs"]


FAKE_KUBECTL = r"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ['CALL_LOG'], 'a') as output:
    output.write(json.dumps(args) + '\n')
scenario = os.environ['SCENARIO']
daemon = any(arg.endswith('map-dagster-daemon') for arg in args)
name = 'map-dagster-daemon' if daemon else 'map-dagster-webserver'
avoid = 'a.example' if daemon and scenario == 'old_list' else 'a.example,b.example'
state = {'kind': 'Deployment',
         'metadata': {'uid': name + '-uid', 'resourceVersion': '7', 'name': name,
                      'namespace': 'ihv-cenic'},
         'spec': {'strategy': {'type': 'Recreate'}, 'replicas': 1,
                  'template': {'metadata': {'annotations': {'keep': 'yes'}},
                               'spec': {'containers': [{'name': 'app', 'env': [
                                   {'name': 'STEP_AVOID_NODES', 'value': avoid}]}]}}}}
if daemon and scenario == 'stopped':
    state['spec']['replicas'] = 0
if daemon and (scenario == 'invalid_strategy' or
               scenario == 'strategy_changed_before_restart' and args[-1] == 'json'):
    state['spec']['strategy']['type'] = 'RollingUpdate'
if scenario == 'no_annotations':
    del state['spec']['template']['metadata']['annotations']
if 'get' in args:
    if args[-1] == 'json':
        print(json.dumps(state))
    elif 'strategy' in args[-1]:
        print(state['spec']['strategy']['type'])
    else:
        print(state['spec']['replicas'])
elif 'rollout' in args and 'restart' in args:
    with open(os.environ['ACCEPTED_LOG'], 'a') as output:
        output.write(name.removeprefix('map-dagster-') + '\n')
elif 'rollout' in args and 'status' in args:
    sys.exit(1 if scenario == 'timeout' else 0)
elif 'patch' in args:
    assert '--type=json' in args
    patch = json.loads(args[args.index('-p') + 1])
    if daemon and scenario == 'strategy_changed_during_patch':
        state['spec']['strategy']['type'] = 'RollingUpdate'
    if daemon and scenario == 'replicas_changed_during_patch':
        state['spec']['replicas'] = 0
    if daemon and scenario == 'identity_changed_during_patch':
        state['metadata']['uid'] = 'replacement-deployment'
    if daemon and scenario == 'version_changed_during_patch':
        state['metadata']['resourceVersion'] = '8'
    for operation in patch:
        actual = state
        for part in operation['path'].strip('/').split('/'):
            if operation['op'] != 'test' and part == operation['path'].rsplit('/', 1)[1]:
                break
            actual = actual[int(part)] if isinstance(actual, list) else actual[part]
        if operation['op'] == 'test':
            if actual != operation['value']:
                sys.exit(1)
        elif operation['op'] == 'replace':
            assert operation['path'].endswith('/env/0/value')
            with open(os.environ['LIST_LOG'], 'a') as output:
                short = name.removeprefix('map-dagster-')
                output.write(short + ' ' + operation['value'] + '\n')
        else:
            assert operation['op'] == 'add'
            assert operation['path'] == '/spec/template/metadata/annotations'
            annotations = operation['value']
            assert annotations['kubectl.kubernetes.io/restartedAt']
            assert annotations.get('keep') == (None if scenario == 'no_annotations' else 'yes')
    with open(os.environ['ACCEPTED_LOG'], 'a') as output:
        output.write(name.removeprefix('map-dagster-') + '\n')
else:
    sys.exit('Unexpected mutation: ' + repr(args))
"""

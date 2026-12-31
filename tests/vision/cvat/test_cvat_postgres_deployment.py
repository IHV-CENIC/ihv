"""Prevent ordinary CVAT upgrades from dropping TLS or reviving a retired writer."""

import copy

import pytest
from vision.cvat.cvat_postgres_deployment import deployment_mode

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import write_executable


def resources():
    labels = {"app": "postgres"}
    source = {
        "spec": {
            "replicas": 1,
            "selector": {"matchLabels": labels},
            "template": {
                "spec": {
                    "containers": [
                        {"name": "postgresql"},
                        {"name": "tls-reload", "args": ["--hostname", "cvat"]},
                    ]
                }
            },
        },
        "status": {"readyReplicas": 1},
    }
    certificate = {
        "metadata": {"generation": 1},
        "status": {
            "conditions": [{"type": "Ready", "status": "True", "observedGeneration": 1}]
        },
    }
    return [
        source,
        certificate,
        {"status": {"phase": "Bound"}},
        {"spec": {"selector": labels}},
    ]


def test_fresh_install_and_existing_tls_have_distinct_values():
    """Pick bootstrap for a fresh or legacy source and regional for a complete TLS source."""
    assert deployment_mode({}, {}, {}, {}) == "bootstrap"
    assert deployment_mode(*resources()) == "regional"
    legacy = resources()
    pod_spec_of(legacy[0])["containers"].pop()
    legacy[1] = {}
    assert deployment_mode(*legacy) == "bootstrap"


def test_reloader_with_the_retired_tls_only_flag_can_still_upgrade():
    """A live reloader that still passes `--tls-only` must reach the rollout that drops it."""
    live = resources()
    pod_spec_of(live[0])["containers"][1]["args"] = ["--tls-only", "--hostname", "cvat"]
    assert deployment_mode(*live) == "regional"


@pytest.mark.parametrize(
    "change",
    [
        "scaled_down",
        "redirected",
        "missing_certificate",
        "removed_reloader",
        "unbound",
        "stale_certificate",
        "deleted_source",
    ],
)
def test_incomplete_tls_or_retired_writer_fails_closed(change):
    """Stop on partial TLS, an unready source or volume, or a Service on another writer."""
    objects = copy.deepcopy(resources())
    if change == "scaled_down":
        objects[0]["spec"]["replicas"] = 0
    elif change == "redirected":
        objects[3]["spec"]["selector"] = {"cnpg.io/cluster": "promoted-replica"}
    elif change == "missing_certificate":
        objects[1] = {}
    elif change == "removed_reloader":
        pod_spec_of(objects[0])["containers"].pop()
    elif change == "unbound":
        objects[2]["status"]["phase"] = "Pending"
    elif change == "stale_certificate":
        objects[1]["metadata"]["generation"] = 2
    elif change == "deleted_source":
        objects[0] = {}
        objects[1] = {}
    with pytest.raises(RuntimeError):
        deployment_mode(*objects)


def test_legacy_source_cannot_ignore_redirected_writer():
    """Stop on a legacy source when the Service points at another writer."""
    objects = resources()
    pod_spec_of(objects[0])["containers"].pop()
    objects[1] = {}
    objects[3]["spec"]["selector"] = {"cnpg.io/cluster": "promoted-replica"}
    with pytest.raises(RuntimeError, match="another writer"):
        deployment_mode(*objects)


def test_retained_tls_volume_prevents_silent_bootstrap_downgrade():
    """Stop instead of bootstrapping when a source without a reloader keeps its TLS volume."""
    objects = resources()
    pod_spec_of(objects[0])["containers"].pop()
    objects[1] = {}
    pod_spec_of(objects[0])["volumes"] = [{"name": "regional-tls"}]
    with pytest.raises(RuntimeError, match="incomplete"):
        deployment_mode(*objects)


@pytest.mark.parametrize("mode", ["bootstrap", "regional"])
@pytest.mark.parametrize("index", range(4))
def test_deleting_input_is_rejected_in_both_modes(mode, index):
    """Stop in either mode when any input resource is being deleted."""
    objects = resources()
    if mode == "bootstrap":
        pod_spec_of(objects[0])["containers"].pop()
        objects[1] = {}
    objects[index].setdefault("metadata", {})["deletionTimestamp"] = "2026-10-10T00:00:00Z"
    with pytest.raises(RuntimeError, match="is deleting"):
        deployment_mode(*objects)


def test_deletion_check_precedes_legacy_writer_and_tls_selection():
    """Report a deleting source before any writer or TLS check."""
    source = {"metadata": {"deletionTimestamp": "2026-10-10T00:00:00Z"}}
    with pytest.raises(RuntimeError, match="source StatefulSet is deleting"):
        deployment_mode(source, {}, {}, {})


@pytest.mark.parametrize("index", range(4))
def test_deployment_script_stops_before_secret_or_helm_writes(tmp_path, index):
    """Stop the deploy script on a deleting input before any Secret or Helm write."""
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    objects = resources()
    pod_spec_of(objects[0])["containers"].pop()
    objects[1] = {}
    objects[index].setdefault("metadata", {})["deletionTimestamp"] = "2026-10-10T00:00:00Z"
    mapping = dict(zip(["statefulset", "certificate", "pvc", "service"], objects))
    (tmp_path / "resources.json").write_text(json.dumps(mapping))
    commands = tmp_path / "commands.jsonl"
    stub = tmp_path / "kubectl"
    write_executable(
        stub,
        "#!" + sys.executable + "\n"
        "import json, os, sys\n"
        "from pathlib import Path\n"
        "root = Path(os.environ['CVAT_GUARD_FIXTURE'])\n"
        "args = sys.argv[1:]\n"
        "with (root / 'commands.jsonl').open('a') as f: f.write(json.dumps(args) + '\\n')\n"
        "assert 'create' not in args and 'patch' not in args and 'delete' not in args\n"
        "kind = args[args.index('get') + 1]\n"
        "if kind not in ('namespace', 'secret'):\n"
        "    print(json.dumps(json.loads((root / 'resources.json').read_text())[kind]))\n",
    )
    helm = tmp_path / "helm"
    write_executable(helm, "#!/bin/sh\nexit 99\n")
    environment = {
        **os.environ,
        "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "CVAT_GUARD_FIXTURE": str(tmp_path),
        "NAMESPACE": "ihv-cenic",
        "RELEASE": "cvat",
    }
    result = subprocess.run(
        ["bash", str(root / "vision/cvat/scripts/deploy_cvat.sh")],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert "is deleting. Reconcile before deployment." in result.stderr
    assert "bootstrap" not in result.stdout and "regional" not in result.stdout
    calls = [json.loads(line) for line in commands.read_text().splitlines()]
    assert len(calls) == 6
    assert all("get" in call for call in calls)

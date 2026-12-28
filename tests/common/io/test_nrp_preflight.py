"""Offline tenant checks must not confer permission or reveal manifest values."""

import json
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from common.io.nrp_preflight import check_manifest, manifest_warnings


def workload(kind="Job"):
    """Build a minimal rendered workload with unequal but compliant limits."""

    container = {
        "image": "example.invalid/test",
        "resources": {
            "requests": {"cpu": "500m", "memory": "1Gi"},
            "limits": {"cpu": 0.6, "memory": "1.2Gi"},
        },
    }
    pod = {"containers": [container]}
    spec = pod if kind == "Pod" else {"template": {"spec": pod}}
    if kind == "CronJob":
        spec = {"schedule": "0 * * * *", "jobTemplate": {"spec": spec}}
    return {"kind": kind, "spec": spec}, pod, container


@pytest.mark.parametrize("kind", ["Pod", "Job", "CronJob"])
def test_quantity_boundary_and_init_containers(kind):
    """Check both sets of containers and accept the inclusive 20 percent boundary."""

    doc, pod, container = workload(kind)
    assert check_manifest(doc) == []
    pod["initContainers"] = [{"resources": {}}]
    container["resources"]["limits"].update(cpu="601m", memory="1023Mi")
    reasons = " ".join(check_manifest(doc) + manifest_warnings(doc))
    assert "initContainers[0]" in reasons and "requests.memory" in reasons
    assert "containers[0]" in reasons and "cpu" in reasons and "20%" in reasons
    assert "memory" in reasons and "below" in reasons


@pytest.mark.parametrize("quantity", [0, -1, None, True, "NaN", "__CPU__", "1e99999999"])
def test_unresolved_quantities(quantity):
    """Never treat a malformed or unrendered quantity as a compliant value."""

    doc, _, container = workload()
    container["resources"]["requests"]["cpu"] = quantity
    assert "requests.cpu" in " ".join(check_manifest(doc))


def test_small_idle_service():
    """Leave room for a burstable service while rejecting a GPU held by that service."""

    doc, _, container = workload("Deployment")
    limits = container["resources"]["limits"]
    limits.update(cpu=2, memory="4Gi")
    assert not check_manifest(doc)
    limits["nvidia.com/gpu"] = 1
    assert "GPU" in " ".join(check_manifest(doc))


def test_pod_capacity_and_batch_fanout():
    """Sum across containers and enforce equal resources only above 100 simultaneous pods."""

    doc, pod, container = workload("Pod")
    for side in ("limits", "requests"):
        container["resources"][side] = {"cpu": 9, "memory": "16Gi", "nvidia.com/gpu": 1}
    pod["containers"].append(container)
    assert "16" in " ".join(check_manifest(doc))
    doc, _, _ = workload()
    doc["spec"].update(parallelism=100, completions=1000)
    assert not check_manifest(doc)
    doc["spec"]["parallelism"] = 101
    assert "equal" in " ".join(check_manifest(doc))


@pytest.mark.parametrize(
    "args",
    [
        ["sleep", "infinity"],
        ["sh", "-c", "sleep 30"],
        ["sh", "-c", "compute && sleep 30 # leave machine idle"],
        ["sh", "-c", "task; sleep 30"],
        ["/bin/sleep", "30"],
        ["sh", "-c", "exec tail -f /dev/null"],
        ["sh", "-c", "while true; do sleep 60; done"],
    ],
)
def test_jobs_must_finish(args):
    """Reject idle Jobs and CronJobs while retaining interactive Pod use."""

    for kind in ("Job", "CronJob", "Pod"):
        doc, _, container = workload(kind)
        container["command"] = args
        if kind == "Pod":
            assert not check_manifest(doc)
        else:
            assert "finish" in " ".join(check_manifest(doc))
        container["command"] = ["sh", "-c", "sleep 5; exec task"]
        assert not check_manifest(doc)


@pytest.mark.parametrize(
    ("change", "marker"),
    [
        ({"nodeName": "bad"}, "nodeName"),
        ({"priorityClassName": "admin"}, "priorityClassName"),
        ({"tolerations": [{"operator": "Exists"}]}, "toleration"),
        ({"tolerations": [{"key": "nautilus.io/system"}]}, "toleration"),
        ({"tolerations": [{"key": "nautilus.io/issue"}]}, "toleration"),
        ({"tolerations": [{"key": "node-role.kubernetes.io/control-plane"}]}, "toleration"),
        ({"hostPID": True}, "hostPID"),
        ({"volumes": [{"hostPath": {"path": "/"}}]}, "hostPath"),
    ],
)
def test_tenant_scheduling(change, marker):
    """Do not permit direct node assignment, host access or protected taints."""

    doc, pod, _ = workload()
    pod.update(change)
    assert marker in " ".join(check_manifest(doc))


def test_reservation_and_explicit_privilege():
    """A reservation requires entitlement review, separate from hard blockers."""

    doc, pod, container = workload()
    pod["tolerations"] = [{"key": "nautilus.io/reservation", "value": "private"}]
    pod["priorityClassName"] = "opportunistic"
    assert not check_manifest(doc)
    assert "reservation" in " ".join(manifest_warnings(doc))
    container["securityContext"] = {"privileged": True}
    container["env"] = [{"name": "CUDA_VISIBLE_DEVICES", "value": "private"}]
    reasons = " ".join(check_manifest(doc) + manifest_warnings(doc))
    assert "privileged" in reasons and "CUDA_VISIBLE_DEVICES" in reasons
    assert "private" not in reasons


def test_restricted_kinds_and_lists():
    """Inspect List contents and detect otherwise compliant bulk Job creation."""

    entries = [
        {"kind": "DaemonSet"},
        {"kind": "Service", "spec": {"type": "NodePort"}},
        {"kind": "Service", "spec": {"type": "LoadBalancer"}},
    ]
    assert len(check_manifest({"kind": "List", "items": entries})) == 3
    assert not check_manifest({"kind": "Service", "spec": {"type": "ClusterIP"}})
    job, _, _ = workload()
    assert "400" in " ".join(check_manifest({"kind": "List", "items": [job] * 401}))
    assert check_manifest({"kind": "CronJob", "spec": {"jobTemplate": True}})


def test_data_size_and_splitting():
    """Count UTF-8 bytes and detect a payload split across numbered objects."""

    first = {
        "kind": "ConfigMap",
        "metadata": {"name": "secret-pin-001"},
        "data": {"settings": "é" * 70000},
    }
    second = {**first, "metadata": {"name": "secret-pin-002"}}
    assert not check_manifest(first)
    assert "113" in " ".join(manifest_warnings(first))
    assert "split" in " ".join(check_manifest({"kind": "List", "items": [first, second]}))
    first["data"]["settings"] *= 2
    assert "256" in " ".join(check_manifest(first))


@pytest.mark.parametrize(
    ("kind", "field", "key", "value"),
    [
        ("ConfigMap", "data", "app.tgz", "private"),
        ("ConfigMap", "binaryData", "settings", "H4sIAAAAAAAA"),
        ("ConfigMap", "data", "weights.safetensors", "private"),
        ("Secret", "stringData", "src.zip", "private"),
        ("Secret", "data", "k", "private%%%%"),
        ("Secret", "stringData", "helper.py", "print('private')"),
        ("ConfigMap", "data", "Dockerfile", "FROM private"),
        ("ConfigMap", "data", "app", "H4sIAAAAAAAAAAAAAQAA"),
    ],
)
def test_reject_data_storage_without_disclosure(kind, field, key, value):
    """Reject archives, data artifacts and malformed encoded payloads without echo."""

    doc = {"kind": kind, "metadata": {"name": "private"}, field: {key: value}}
    reasons = check_manifest(doc)
    assert reasons and "private" not in " ".join(reasons)


def test_allowed_settings_and_credentials():
    """Short helpers, settings, clear Secret input and encoded credentials remain legal."""

    assert not check_manifest({"kind": "ConfigMap", "data": {"start.sh": "exec service"}})
    assert not check_manifest({"kind": "Secret", "data": {"token": "YWJj"}})
    assert not check_manifest({"kind": "Secret", "stringData": {"token": "private"}})


def test_operational_reader_and_backup():
    """Keep the bounded reader Pod and existing burstable backup storage requests usable."""

    from k8s.jobs.reader_pod import Request, render_pod

    reader = render_pod(Request("test-reader", "test", "aws", "example.invalid/aws", 120))
    assert not check_manifest(reader)
    base = Path(__file__).resolve().parents[3]
    for name in ("alert-audit-api.yaml", "alert-audit-backup.yaml"):
        path = base / "k8s" / "monitoring" / name
        for doc in yaml.safe_load_all(path.read_text()):
            assert not check_manifest(doc)
            if doc["kind"] == "CronJob":
                assert "ephemeral-storage" in " ".join(manifest_warnings(doc))


def test_bare_debug_pod_resources_are_advisory():
    """Keep the existing interactive debugging exception visible to the operator."""

    doc, _, container = workload("Pod")
    container.pop("resources")
    assert not check_manifest(doc)
    assert "requests.cpu" in " ".join(manifest_warnings(doc))


def test_resources_for_bare_pod_init_and_job_lists():
    """Include init phases in Pod capacity and simultaneous Jobs in the batch count."""

    doc, pod, _ = workload("Pod")
    requests = {"cpu": 17, "memory": "1Gi"}
    pod["initContainers"] = [{"resources": {"requests": requests, "limits": requests}}]
    assert "16" in " ".join(check_manifest(doc))
    job, _, _ = workload()
    assert "equal" in " ".join(check_manifest({"kind": "List", "items": [job] * 101}))


def test_parallelism_and_cron_frequency_are_advisory():
    """Flag a short interval and high pod fanout without inventing a hard quota."""

    doc, _, container = workload("CronJob")
    doc["spec"]["schedule"] = "*/5 * * * *"
    doc["spec"]["jobTemplate"]["spec"]["parallelism"] = 201
    container["resources"]["limits"] = container["resources"]["requests"].copy()
    warnings = " ".join(manifest_warnings(doc))
    assert not check_manifest(doc)
    assert "10 minutes" in warnings and "quota" in warnings


@pytest.mark.parametrize(
    ("text", "code", "marker"),
    [
        ("invalid private input", 1, "JSON"),
        ("[{}]", 1, "JSON"),
        (json.dumps({"kind": "ConfigMap", "data": {"k": "private"}}), 0, ""),
        (json.dumps({"kind": "List", "items": [{"kind": "DaemonSet"}]}), 1, "DaemonSet"),
        (json.dumps({"kind": "ConfigMap", "data": {"k": "private" * 17000}}), 0, "113"),
        ("\n".join(json.dumps({"kind": "Role"}, indent=4) for _ in "ab") + "\n", 0, ""),
        (json.dumps({"kind": "Role"}) + json.dumps({"kind": "DaemonSet"}), 1, "DaemonSet"),
        (json.dumps({"kind": "Role"}) + " [{}]", 1, "JSON"),
        (json.dumps({"kind": "Role"}) + " private", 1, "JSON"),
    ],
    ids=[
        "bad-json",
        "array",
        "valid",
        "blocked-list",
        "large-config",
        "kubectl-stream",
        "blocked-stream",
        "stream-array",
        "stream-trailer",
    ],
)
def test_offline_stdin(text, code, marker):
    """Run the dependency-free checker with rendered stdin and no site packages."""

    path = Path(__file__).resolve().parents[3] / "common" / "io" / "nrp_preflight.py"
    run = subprocess.run(
        [sys.executable, "-I", "-S", str(path)],
        input=text,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert run.returncode == code
    assert marker in run.stderr and "private" not in run.stdout + run.stderr

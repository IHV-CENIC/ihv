"""Keep trainer code in a pinned image while preserving the assigned run resources."""

import copy
from datetime import datetime, timezone
import json
import importlib.util
from pathlib import Path
import subprocess
import sys
import time

import pytest
import yaml

from ingestion.kubernetes.splat_training_image import (
    GPU_WORKER_SERVICE_ACCOUNT,
    use_training_runtime_image,
)
from k8s.runtime.k8s_service_account import KubernetesApiError
from tests.support.k8s_manifest_support import pod_spec_of

ROOT = Path(__file__).resolve().parents[3]


IMAGE = "registry.example/ihv/splat-runtime@sha256:" + "a" * 64
HASHES = {"images.bin": {"bytes": 128, "sha256": "b" * 64}}


@pytest.fixture
def legacy_job():
    return {
        "metadata": {"name": "trainer"},
        "spec": {
            "template": {
                "spec": {
                    "nodeSelector": {"kubernetes.io/hostname": "qualified-node"},
                    "volumes": [
                        {"name": "code", "configMap": {"name": "old-worker-code"}},
                        {"name": "work", "persistentVolumeClaim": {"claimName": "scratch"}},
                    ],
                    "containers": [
                        {
                            "name": "train",
                            "image": "old-image",
                            "command": ["bash", "-lc"],
                            "args": ["python3 /qualification/guarded_training.py"],
                            "resources": {
                                "requests": {"cpu": "1", "memory": "4Gi", "nvidia.com/gpu": 1},
                                "limits": {
                                    "cpu": "1200m",
                                    "memory": "4800Mi",
                                    "nvidia.com/gpu": 1,
                                },
                            },
                            "env": [
                                {"name": "SCENE_DIR", "value": "/workspace/new-capture"},
                                {"name": "GPU_IDLE_HARD_SECONDS", "value": "900"},
                                {
                                    "name": "PYTHONPATH",
                                    "value": "/qualification:/cached-wheel",
                                },
                            ],
                            "volumeMounts": [
                                {
                                    "name": "code",
                                    "mountPath": "/qualification",
                                    "readOnly": True,
                                },
                                {"name": "work", "mountPath": "/workspace"},
                            ],
                        }
                    ],
                }
            }
        },
    }


def test_image_worker_needs_no_configmap_and_preserves_the_run_contract(legacy_job):
    """Run the pinned image without a code ConfigMap and keep the run's resources and env."""
    before = copy.deepcopy(legacy_job)
    result = use_training_runtime_image(legacy_job, image=IMAGE, input_model_hashes=HASHES)
    assert legacy_job == before
    pod = pod_spec_of(result)
    container = pod["containers"][0]
    assert container["image"] == IMAGE
    assert not any("configMap" in volume for volume in pod["volumes"])
    assert container["volumeMounts"] == [{"name": "work", "mountPath": "/workspace"}]
    assert container["resources"] == pod_spec_of(before)["containers"][0]["resources"]
    assert pod["nodeSelector"] == {"kubernetes.io/hostname": "qualified-node"}
    env = {row["name"]: row.get("value") for row in container["env"]}
    assert env["SCENE_DIR"] == "/workspace/new-capture"
    assert env["GPU_IDLE_HARD_SECONDS"] == "900"
    assert json.loads(env["SPLAT_INPUT_MODEL_HASHES_JSON"]) == HASHES
    assert "/cached-wheel" in env["PYTHONPATH"].split(":")
    assert container["command"] == ["python3", "/opt/splat/runtime/guarded_training.py"]
    assert "args" not in container


@pytest.mark.parametrize("image", ["registry.example/worker:latest", "worker@sha256:bad"])
def test_mutable_or_invalid_image_is_rejected(legacy_job, image):
    """Reject a training image that lacks a valid SHA-256 digest pin."""
    with pytest.raises(ValueError, match="digest"):
        use_training_runtime_image(legacy_job, image=image, input_model_hashes=HASHES)


def test_model_hash_config_cannot_escape_the_native_model(legacy_job):
    """Reject input model hash names that point outside the native model directory."""
    with pytest.raises(ValueError, match="model"):
        use_training_runtime_image(
            legacy_job, image=IMAGE, input_model_hashes={"../other.bin": HASHES["images.bin"]}
        )


def test_shared_code_volume_is_not_removed_from_an_unqualified_sidecar(legacy_job):
    """Refuse to rewrite a Job whose code volume is shared with another container."""
    pod_spec_of(legacy_job)["containers"].append(
        {"name": "other", "volumeMounts": [{"name": "code", "mountPath": "/other"}]}
    )
    with pytest.raises(ValueError, match="single"):
        use_training_runtime_image(legacy_job, image=IMAGE, input_model_hashes=HASHES)


def test_image_worker_can_read_its_own_scheduling_time(legacy_job):
    """Give the worker its Pod identity and the token of the read-only service account."""
    pod_spec_of(legacy_job)["automountServiceAccountToken"] = False
    pod = pod_spec_of(
        use_training_runtime_image(legacy_job, image=IMAGE, input_model_hashes=HASHES)
    )
    assert pod["serviceAccountName"] == GPU_WORKER_SERVICE_ACCOUNT
    assert pod["automountServiceAccountToken"] is True
    env = {row["name"]: row for row in pod["containers"][0]["env"]}
    for name, field in (
        ("POD_NAME", "metadata.name"),
        ("POD_NAMESPACE", "metadata.namespace"),
    ):
        assert env[name] == {"name": name, "valueFrom": {"fieldRef": {"fieldPath": field}}}


def test_worker_service_account_can_only_get_pods():
    """The worker identity reads Pods by name and cannot list, change, or read Secrets."""
    path = ROOT / "splat/k8s/rbac/gpu-worker.rbac.yaml"
    documents = {doc["kind"]: doc for doc in yaml.safe_load_all(path.read_text())}
    account = documents["ServiceAccount"]["metadata"]
    assert (account["name"], account["namespace"]) == (GPU_WORKER_SERVICE_ACCOUNT, "ihv-cenic")
    role = documents["Role"]
    assert role["rules"] == [{"apiGroups": [""], "resources": ["pods"], "verbs": ["get"]}]
    binding = documents["RoleBinding"]
    assert binding["roleRef"] == {
        "apiGroup": "rbac.authorization.k8s.io",
        "kind": "Role",
        "name": role["metadata"]["name"],
    }
    assert binding["subjects"] == [
        {
            "kind": "ServiceAccount",
            "name": GPU_WORKER_SERVICE_ACCOUNT,
            "namespace": "ihv-cenic",
        }
    ]


@pytest.fixture
def guard():
    """Load the image-owned idle guard as the trainer image runs it."""
    path = ROOT / "splat/images/splat-trainer/runtime/gpu_idle_guard.py"
    spec = importlib.util.spec_from_file_location("image_gpu_idle_guard", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run_idle(guard, tmp_path, *, seconds, startup_idle_seconds, receipt=None, code=0):
    """Run an idle command under the 300/900 policy with a fast poll."""
    with (tmp_path / "log").open("w") as log:
        guard.run_guarded(
            [
                sys.executable,
                "-c",
                f"import sys, time; time.sleep({seconds}); sys.exit({code})",
            ],
            log=log,
            trace=tmp_path / "trace.csv",
            policy={"soft_seconds": 300, "hard_seconds": 900},
            timeout=60,
            poll_seconds=0.05,
            startup_idle_seconds=startup_idle_seconds,
            receipt=receipt,
        )


def test_guard_writes_the_allocation_receipt_with_idle_spans(guard, tmp_path):
    """The receipt keeps the startup wait as the first idle span and the stage resources."""
    receipt = tmp_path / "gpu-allocation.json"
    _run_idle(guard, tmp_path, seconds=0.3, startup_idle_seconds=120, receipt=receipt)
    record = json.loads(receipt.read_text())
    assert record["outcome"] == "completed"
    assert record["gpu_idle"]["startup_idle_seconds"] == 120
    assert record["gpu_idle"]["policy"] == {"soft_seconds": 300, "hard_seconds": 900}
    [span] = record["gpu_idle"]["spans"]
    assert span["start_seconds"] == 0
    assert span["seconds"] >= 120
    assert span["open"] is True
    assert {"cpu_budget", "cpu_seconds", "memory"} <= set(record["resources"])
    assert record["gpu_memory"] == {"peak_used_mib": None, "samples": 0}


def test_guard_records_the_peak_gpu_memory_of_the_trace(guard, tmp_path):
    """The receipt keeps the highest used GPU memory, including the rows of the last poll."""
    trace = tmp_path / "trace.csv"
    trace.write_text(
        "timestamp, uuid, utilization.gpu [%], memory.used [MiB]\n"
        "2026/12/14 01:00:00.000, GPU-1, 0 %, 300 MiB\n"
        "2026/12/14 01:00:02.000, GPU-1, 40 %, [N/A]\n"
    )
    last_row = "2026/12/14 01:00:04.000, GPU-1, 95 %, 7123 MiB\n"
    receipt = tmp_path / "gpu-allocation.json"
    with (tmp_path / "log").open("w") as log:
        guard.run_guarded(
            [
                sys.executable,
                "-c",
                f"open({str(trace)!r}, 'a').write({last_row!r})",
            ],
            log=log,
            trace=trace,
            policy={"soft_seconds": 300, "hard_seconds": 900},
            timeout=60,
            poll_seconds=30,
            receipt=receipt,
        )
    record = json.loads(receipt.read_text())
    assert record["gpu_memory"] == {"peak_used_mib": 7123.0, "samples": 2}


@pytest.mark.parametrize(
    ("seconds", "startup_idle_seconds", "code", "error", "outcome"),
    [
        (30, 900, 0, TimeoutError, "gpu_idle_hard_limit"),
        (0, 0, 3, subprocess.CalledProcessError, "worker_failed"),
    ],
)
def test_guard_keeps_the_receipt_when_the_worker_does_not_complete(
    guard, tmp_path, seconds, startup_idle_seconds, code, error, outcome
):
    """A stopped or failed worker still leaves its idle spans for diagnosis."""
    receipt = tmp_path / "gpu-allocation.json"
    with pytest.raises(error):
        _run_idle(
            guard,
            tmp_path,
            seconds=seconds,
            startup_idle_seconds=startup_idle_seconds,
            receipt=receipt,
            code=code,
        )
    assert json.loads(receipt.read_text())["outcome"] == outcome


def test_guard_stops_at_once_when_the_startup_wait_used_the_hard_limit(guard, tmp_path):
    """A worker that starts 900 seconds after scheduling has no idle time left."""
    started = time.monotonic()
    with pytest.raises(TimeoutError, match="idle hard limit"):
        _run_idle(guard, tmp_path, seconds=30, startup_idle_seconds=900)
    assert time.monotonic() - started < 10


def test_guard_warns_at_once_when_the_startup_wait_passed_the_soft_limit(
    guard, tmp_path, capsys
):
    """The soft warning counts the idle time from scheduling."""
    _run_idle(guard, tmp_path, seconds=0.3, startup_idle_seconds=350)
    warning = json.loads(capsys.readouterr().out.splitlines()[0])
    assert warning["warning"] == "continuous_gpu_idle_soft_limit"
    assert warning["seconds"] >= 350


@pytest.mark.parametrize("startup_idle_seconds", [-1, float("inf"), float("nan")])
def test_guard_rejects_a_startup_wait_that_extends_the_budget(
    guard, tmp_path, startup_idle_seconds
):
    """A negative or nonfinite startup wait cannot grant more idle time."""
    with pytest.raises(ValueError, match="startup"):
        _run_idle(guard, tmp_path, seconds=0, startup_idle_seconds=startup_idle_seconds)


def _condition(kind, at):
    """Return a true Pod condition that changed at ``at`` on December 12."""
    return {"type": kind, "status": "True", "lastTransitionTime": f"2026-12-12T{at}Z"}


def test_startup_wait_comes_from_the_pod_and_is_logged(guard, capsys):
    """The worker logs the scheduling wait and the mount delay, and credits the wait."""
    pod = {
        "status": {
            "conditions": [
                _condition("PodScheduled", "23:00:00"),
                _condition("PodReadyToStartContainers", "23:04:00"),
            ]
        }
    }
    now = datetime(2026, 12, 12, 23, 6, tzinfo=timezone.utc)
    assert guard.measure_startup_idle(lambda: pod, utc_now=lambda: now) == 360
    assert json.loads(capsys.readouterr().out) == {
        "gpu_startup": {
            "state": "soft_limit",
            "waited_seconds": 360.0,
            "mounts_ready_seconds": 240.0,
        }
    }


@pytest.mark.parametrize(
    "failure",
    [
        OSError("no projected token"),
        KubernetesApiError("GET", "/api/v1/namespaces/n/pods/p", 403, "forbidden"),
        KeyError("POD_NAME"),
        ValueError("malformed response"),
        None,
    ],
)
def test_unreadable_startup_keeps_the_python_start_clock(guard, capsys, failure):
    """Without a scheduling time the worker clock starts with Python, as before."""

    def read_pod():
        if failure is not None:
            raise failure
        return {"status": {"conditions": []}}

    assert guard.measure_startup_idle(read_pod) == 0.0
    record = json.loads(capsys.readouterr().out)["gpu_startup"]
    assert record["state"] == "unknown"
    assert record["error"] == (
        "NoSchedulingTime" if failure is None else type(failure).__name__
    )


def test_worker_reads_its_own_pod_by_name(guard):
    """The read uses the downward-API identity and a bounded timeout."""
    calls = []

    class Client:
        def request(self, path, **kwargs):
            calls.append((path, kwargs))
            return {"status": {}}

    environ = {"POD_NAMESPACE": "ihv-cenic", "POD_NAME": "trainer-abc"}
    assert guard.read_own_pod(client_factory=Client, environ=environ) == {"status": {}}
    assert calls == [("/api/v1/namespaces/ihv-cenic/pods/trainer-abc", {"timeout": 10})]


def test_image_guard_enforces_the_shared_gpu_idle_hard_limit_before_start(guard, tmp_path):
    """Reject a guard policy whose GPU idle hard limit is above 900 seconds."""
    with (tmp_path / "log").open("w") as log:
        with pytest.raises(ValueError, match="900"):
            guard.run_guarded(
                [sys.executable, "-c", "pass"],
                log=log,
                trace=tmp_path / "trace.csv",
                policy={"soft_seconds": 300, "hard_seconds": 3600},
                timeout=5,
            )

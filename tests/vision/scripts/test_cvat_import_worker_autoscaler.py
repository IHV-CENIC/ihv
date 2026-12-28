"""Keep the CVAT import worker autoscaler aware of its queue and of active jobs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest
from vision.cvat.scripts.cvat_import_worker_autoscaler import (
    desired_replicas,
    replica_count_from_scale,
)
from vision.cvat.scripts.cvat_import_worker_autoscaler import (
    main as run_import_autoscaler,
)

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import (
    NORTH_AMERICA_EXPRESSION,
    assert_prefers_west_in_north_america,
    manifest_documents,
    pod_spec_of,
)

AUTOSCALER = "vision.cvat.scripts.cvat_import_worker_autoscaler"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _import_worker_autoscaler() -> dict[tuple[str, str], dict[str, Any]]:
    """Load the queue-aware import autoscaler resources by kind and name."""
    manifest = REPO_ROOT / "vision" / "cvat" / "k8s" / "cvat-import-worker-autoscaler.yaml"
    return {
        (document["kind"], document["metadata"]["name"]): document
        for document in manifest_documents(manifest)
    }


def test_cvat_import_autoscaler_is_queue_and_active_job_aware() -> None:
    """Scale the singular import worker without terminating an active RQ job."""
    resources = _import_worker_autoscaler()
    role = resources[("Role", "cvat-import-worker-autoscaler")]
    cronjob = resources[("CronJob", "cvat-import-worker-autoscaler")]
    pod_spec = pod_spec_of(cronjob)
    container = pod_spec["containers"][0]
    source = (
        REPO_ROOT / "vision" / "cvat" / "scripts" / "cvat_import_worker_autoscaler.py"
    ).read_text()

    assert role["rules"] == [
        {
            "apiGroups": ["apps"],
            "resources": ["deployments/scale"],
            "resourceNames": ["cvat-backend-worker-import"],
            "verbs": ["get", "patch"],
        }
    ]
    assert cronjob["spec"]["schedule"] == "* * * * *"
    assert cronjob["spec"]["concurrencyPolicy"] == "Forbid"
    assert cronjob["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 600
    assert pod_spec["serviceAccountName"] == "cvat-import-worker-autoscaler"
    assert {v["name"] for v in pod_spec["volumes"]} == {"failure-code", "failure-temporary"}
    assert not any("persistentVolumeClaim" in v for v in pod_spec["volumes"])
    assert_pinned(container["image"], OUR_REGISTRY + "ihv-operations")
    assert pod_spec["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"][0]["matchExpressions"] == [
        NORTH_AMERICA_EXPRESSION,
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": load_manifest(MANIFEST)["profiles"]["cvat-autoscaler"],
        },
    ]
    # The autoscaler reads no claim, so it prefers us-west inside North America.
    assert_prefers_west_in_north_america(pod_spec)
    assert container["resources"] == {
        "requests": {"cpu": "50m", "memory": "64Mi"},
        "limits": {"cpu": "50m", "memory": "64Mi"},
    }
    assert '"rq:queue:import"' in source
    assert '"rq:wip:import"' in source
    assert '"rq:scheduled:import"' in source
    assert "time.sleep" in source
    # The scale request reads its namespace only from this variable.
    assert {
        "name": "POD_NAMESPACE",
        "valueFrom": {"fieldRef": {"fieldPath": "metadata.namespace"}},
    } in container["env"]

    assert desired_replicas(queued=0, active=0, scheduled=0) == 0
    assert desired_replicas(queued=1, active=0, scheduled=0) == 1
    assert desired_replicas(queued=0, active=1, scheduled=0) == 1
    # CVAT 2.77.0 and later retry a failed import from the RQ scheduled registry. Only a
    # running import worker's scheduler moves that retry back to the queue.
    assert desired_replicas(queued=0, active=0, scheduled=1) == 1
    with pytest.raises(ValueError, match="cannot be negative"):
        desired_replicas(queued=0, active=0, scheduled=-1)
    assert replica_count_from_scale({"spec": {}}) == 0
    assert replica_count_from_scale({"spec": {"replicas": 1}}) == 1


@pytest.mark.parametrize(
    ("counts", "current", "patched"),
    [((1, 0, 0), 0, 1), ((0, 1, 0), 1, None), ((0, 0, 0), 1, 0)],
    ids=["scale-up", "steady", "scale-down"],
)
def test_cvat_import_autoscaler_patches_only_a_changed_scale(
    monkeypatch, capsys, counts: tuple[int, int, int], current: int, patched: int | None
) -> None:
    """Read the scale with the shared client and merge-patch only a different count."""

    requests: list[tuple[str, dict[str, Any]]] = []

    class Client:
        """Record each scale request and return the current replica count."""

        def request(self, path: str, **kwargs: Any) -> dict[str, Any]:
            requests.append((path, kwargs))
            return {"spec": {"replicas": current}}

    monkeypatch.setenv("POD_NAMESPACE", "fixture-ns")
    monkeypatch.setenv("CVAT_IMPORT_IDLE_CONFIRM_SECONDS", "0")
    monkeypatch.delenv("CVAT_IMPORT_DEPLOYMENT", raising=False)
    monkeypatch.setattr(f"{AUTOSCALER}._queue_counts", lambda: counts)
    client_factory = f"{AUTOSCALER}.KubernetesServiceAccountClient.from_environment"
    monkeypatch.setattr(client_factory, Client)

    assert run_import_autoscaler() == 0

    path = "/apis/apps/v1/namespaces/fixture-ns/deployments/cvat-backend-worker-import/scale"
    shared = {"content_type": "application/merge-patch+json", "timeout": 15}
    expected = [(path, {"method": "GET", "payload": None, **shared})]
    if patched is not None:
        expected.append(
            (path, {"method": "PATCH", "payload": {"spec": {"replicas": patched}}, **shared})
        )
    assert requests == expected
    evidence = json.loads(capsys.readouterr().out)
    assert evidence["changed"] is (patched is not None)
    assert evidence["from_replicas"] == current

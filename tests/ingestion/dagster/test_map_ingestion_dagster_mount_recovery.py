"""Exercise bounded recovery of pre-start Kubernetes mount failures."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest


@pytest.fixture
def recovery():
    """Load the SDK-backed recovery owner in the Dagster test environment."""
    pytest.importorskip("dagster_k8s")
    from ingestion.dagster.dagster_k8s_executor import retry_stalled_mount_pods

    return retry_stalled_mount_pods


@pytest.fixture
def client():
    """Represent an unchanged pending pod with an exact-UID mount event."""
    pod = NS(
        metadata=NS(
            name="worker-1",
            uid="uid-1",
            resource_version="123",
            deletion_timestamp=None,
            creation_timestamp=datetime.now(timezone.utc) - timedelta(minutes=6),
            owner_references=[NS(kind="Job", name="report-step", controller=True)],
        ),
        spec=NS(
            containers=[NS(resources=NS(limits={"cpu": "1"}, requests={"cpu": "1"}))],
            init_containers=None,
        ),
        status=NS(
            phase="Pending", conditions=[], container_statuses=[], init_container_statuses=[]
        ),
    )
    client = Mock()
    client.get_pods_in_job.return_value = [pod]
    client.core_api.list_namespaced_event.return_value = NS(items=[NS(reason="FailedMount")])
    return client


def test_mount_failure_retries_with_exact_pod_preconditions(recovery, client):
    """Only the observed pending pod can be removed for a controller-owned retry."""
    assert recovery(client, job_name="report-step", namespace="test") == ["worker-1"]
    kwargs = client.core_api.delete_namespaced_pod.call_args.kwargs
    assert kwargs["name"] == "worker-1"
    assert kwargs["namespace"] == "test"
    assert kwargs["body"].preconditions.uid == "uid-1"
    assert kwargs["body"].preconditions.resource_version == "123"
    assert kwargs["body"].grace_period_seconds is None
    assert client.core_api.list_namespaced_event.call_args.kwargs["field_selector"] == (
        "involvedObject.uid=uid-1"
    )


@pytest.mark.parametrize(
    "change",
    ["young", "running", "terminating", "started", "mounted", "other-owner", "image-pull"],
)
def test_recovery_preserves_other_pods(recovery, client, change):
    """Do not interrupt work, new pods, or failures outside the mount boundary."""
    pod = client.get_pods_in_job.return_value[0]
    if change == "young":
        pod.metadata.creation_timestamp = datetime.now(timezone.utc)
    elif change == "running":
        pod.status.phase = "Running"
    elif change == "terminating":
        pod.metadata.deletion_timestamp = datetime.now(timezone.utc)
    elif change == "started":
        pod.status.init_container_statuses = [
            NS(
                state=NS(running=None, terminated=NS(exit_code=0)),
                restart_count=0,
                last_state=None,
            )
        ]
    elif change == "mounted":
        pod.status.conditions = [NS(type="PodReadyToStartContainers", status="True")]
    elif change == "other-owner":
        pod.metadata.owner_references[0].name = "another-job"
    elif change == "image-pull":
        client.core_api.list_namespaced_event.return_value = NS(items=[NS(reason="Failed")])
    assert recovery(client, job_name="report-step", namespace="test") == []
    client.core_api.delete_namespaced_pod.assert_not_called()


@pytest.mark.parametrize("status", [404, 409])
def test_recovery_tolerates_pod_replacement_races(recovery, client, status):
    """An absent or changed pod must be rechecked by the next health pass."""
    from kubernetes.client.exceptions import ApiException

    client.core_api.delete_namespaced_pod.side_effect = ApiException(status=status)
    assert recovery(client, job_name="report-step", namespace="test") == []


def test_step_health_drives_mount_retry_before_terminal_failure(recovery, client):
    """The executor keeps the step alive while Kubernetes replaces a stalled pod."""
    from ingestion.dagster.dagster_k8s_executor import (
        _check_step_health_after_kubernetes_retries,
    )

    client.get_job_status.return_value = NS(conditions=[], succeeded=0, failed=0)
    handler = Mock()
    handler._api_client = client
    handler._get_step_key.return_value = "extract"
    handler._get_k8s_step_job_name.return_value = "report-step"
    handler._get_container_context.return_value = NS(namespace="test")
    context = Mock()
    result = _check_step_health_after_kubernetes_retries(handler, context)
    assert result.is_healthy
    client.core_api.delete_namespaced_pod.assert_called_once()
    context.get_step_context.return_value.log.warning.assert_called_once()
    client.get_job_status.return_value = NS(
        conditions=[NS(type="Failed", status="True")], succeeded=0, failed=3
    )
    assert not _check_step_health_after_kubernetes_retries(handler, context).is_healthy
    client.core_api.delete_namespaced_pod.assert_called_once()


@pytest.fixture
def release():
    """Load the GPU startup release owner in the Dagster test environment."""
    pytest.importorskip("dagster_k8s")
    from ingestion.dagster.dagster_k8s_executor import release_stalled_gpu_pods

    return release_stalled_gpu_pods


def _gpu_pod(client, *, waited: int, mounted_after: int | None = None, gpus: str = "1"):
    """Give the fixture pod GPUs, a scheduling time ``waited`` seconds ago, and no events."""
    pod = client.get_pods_in_job.return_value[0]
    scheduled = datetime.now(timezone.utc) - timedelta(seconds=waited)
    pod.spec.containers = [NS(resources=NS(limits={"nvidia.com/gpu": gpus}, requests=None))]
    pod.status.conditions = [
        NS(type="PodScheduled", status="True", last_transition_time=scheduled)
    ]
    if mounted_after is not None:
        pod.status.conditions.append(
            NS(
                type="PodReadyToStartContainers",
                status="True",
                last_transition_time=scheduled + timedelta(seconds=mounted_after),
            )
        )
    client.core_api.list_namespaced_event.return_value = NS(items=[])
    return pod


def test_gpu_pod_is_released_at_the_hard_idle_limit(release, client):
    """An image pull after a 40-second mount holds the GPU idle until the 900-second limit."""
    _gpu_pod(client, waited=905, mounted_after=40)
    [released] = release(client, job_name="report-step", namespace="test")
    assert released["pod"] == "worker-1"
    assert 905 <= released["waited_seconds"] < 915
    assert released["mounts_ready_seconds"] == 40
    kwargs = client.core_api.delete_namespaced_pod.call_args.kwargs
    assert kwargs["name"] == "worker-1"
    assert kwargs["body"].preconditions.uid == "uid-1"
    assert kwargs["body"].preconditions.resource_version == "123"


@pytest.mark.parametrize(
    "change", ["soft-limit", "cpu-only", "zero-gpu", "unscheduled", "started", "other-owner"]
)
def test_gpu_release_preserves_other_pods(release, client, change):
    """Keep pods inside the idle budget, without a GPU, unscheduled, started, or foreign."""
    pod = _gpu_pod(client, waited=905)
    if change == "soft-limit":
        _gpu_pod(client, waited=600)
    elif change == "cpu-only":
        pod.spec.containers = [NS(resources=NS(limits={"cpu": "1"}, requests=None))]
    elif change == "zero-gpu":
        _gpu_pod(client, waited=905, gpus="0")
    elif change == "unscheduled":
        pod.status.conditions = []
    elif change == "started":
        pod.status.container_statuses = [
            NS(state=NS(running=NS(), terminated=None), restart_count=0, last_state=None)
        ]
    elif change == "other-owner":
        pod.metadata.owner_references[0].name = "another-job"
    assert release(client, job_name="report-step", namespace="test") == []
    client.core_api.delete_namespaced_pod.assert_not_called()


def test_gpu_release_counts_init_container_time(release, client):
    """A finished init container does not end the idle clock while the main image pulls."""
    pod = _gpu_pod(client, waited=905)
    pod.status.init_container_statuses = [
        NS(
            state=NS(running=None, terminated=NS(exit_code=0)),
            restart_count=0,
            last_state=None,
        )
    ]
    assert [r["pod"] for r in release(client, job_name="report-step", namespace="test")] == [
        "worker-1"
    ]


def _healthy_step_warning(client):
    """Run one health check of a running step and return its single warning call."""
    pytest.importorskip("dagster_k8s")
    from ingestion.dagster.dagster_k8s_executor import (
        _check_step_health_after_kubernetes_retries,
    )

    client.get_job_status.return_value = NS(conditions=[], succeeded=0, failed=0)
    handler = Mock()
    handler._api_client = client
    handler._get_step_key.return_value = "extract"
    handler._get_k8s_step_job_name.return_value = "report-step"
    handler._get_container_context.return_value = NS(namespace="test")
    context = Mock()
    assert _check_step_health_after_kubernetes_retries(handler, context).is_healthy
    client.get_pods_in_job.assert_called_once()
    client.core_api.delete_namespaced_pod.assert_called_once()
    warning = context.get_step_context.return_value.log.warning
    warning.assert_called_once()
    return warning.call_args


def test_step_health_needs_the_job_namespace(client):
    """A step without a namespace fails before any Kubernetes read, as the client would."""
    pytest.importorskip("dagster_k8s")
    from ingestion.dagster.dagster_k8s_executor import (
        _check_step_health_after_kubernetes_retries,
    )

    handler = Mock()
    handler._api_client = client
    handler._get_k8s_step_job_name.return_value = "report-step"
    handler._get_container_context.return_value = NS(namespace=None)
    with pytest.raises(ValueError, match="namespace"):
        _check_step_health_after_kubernetes_retries(handler, Mock())
    client.get_job_status.assert_not_called()


def test_step_health_releases_a_stalled_gpu_pod_once(client):
    """The step log names the released pod and its incomplete mounts. One delete runs."""
    _gpu_pod(client, waited=905)
    client.core_api.list_namespaced_event.return_value = NS(items=[NS(reason="FailedMount")])
    warning = _healthy_step_warning(client)
    assert "worker-1" in warning.args
    assert "mounts incomplete" in warning.args


def test_step_health_records_the_gpu_wait_of_a_mount_retry(client):
    """A GPU pod that the mount retry replaces logs its idle time since scheduling."""
    _gpu_pod(client, waited=320)
    client.core_api.list_namespaced_event.return_value = NS(items=[NS(reason="FailedMount")])
    warning = _healthy_step_warning(client)
    assert "worker-1" in warning.args
    assert " (GPU idle 320 s since scheduling)" in warning.args


def test_step_health_adds_no_gpu_wait_for_a_cpu_mount_retry(client):
    """A CPU pod keeps the plain mount retry message."""
    warning = _healthy_step_warning(client)
    assert "worker-1" in warning.args
    assert not any("GPU" in str(arg) for arg in warning.args)

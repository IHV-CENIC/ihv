"""Tests for the Lease lock that keeps one batch Pod on a shared destination."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any
from urllib.error import URLError

import pytest

from k8s.runtime import lease_lock
from k8s.runtime.k8s_service_account import KubernetesApiError


NAMESPACE = "ihv-cenic"
LEASE = "ihv-s3-to-cephfs-lock"
LEASE_PATH = f"/apis/coordination.k8s.io/v1/namespaces/{NAMESPACE}/leases/{LEASE}"
NOW = dt.datetime(2026, 12, 11, 2, 0, 35, tzinfo=dt.timezone.utc)


class FakeApi:
    """Keep one Lease and some Pods in memory, as the Kubernetes API would."""

    def __init__(
        self, lease: dict[str, Any] | None = None, pods: dict[str, Any] | None = None
    ):
        self.lease = lease
        self.pods = pods or {}
        self.version = 7
        self.calls: list[tuple[str, str]] = []

    def request(self, path: str, *, method: str = "GET", payload=None, **_kwargs) -> Any:
        self.calls.append((method, path))
        if path.startswith(f"/api/v1/namespaces/{NAMESPACE}/pods/"):
            pod = self.pods.get(path.rsplit("/", 1)[1])
            if isinstance(pod, OSError):
                raise pod
            if isinstance(pod, int):
                raise KubernetesApiError(method, path, pod, "rejected")
            if pod is None:
                raise KubernetesApiError(method, path, 404, "not found")
            return pod
        if method == "POST":
            self.lease = {"metadata": {"resourceVersion": str(self.version)}, **payload}
            return self.lease
        if self.lease is None:
            raise KubernetesApiError(method, path, 404, "not found")
        version = self.lease["metadata"]["resourceVersion"]
        if method == "GET":
            return self.lease
        expected = payload["metadata" if method == "PATCH" else "preconditions"][
            "resourceVersion"
        ]
        if expected != version:
            raise KubernetesApiError(method, path, 409, "conflict")
        if method == "DELETE":
            self.lease = None
            return {}
        self.version += 1
        self.lease = {
            "metadata": {"resourceVersion": str(self.version)},
            "spec": {**self.lease["spec"], **payload["spec"]},
        }
        return self.lease


def _held_lease(holder: str, acquired: str = "2026-12-10T02:00:31Z") -> dict[str, Any]:
    """Return the Lease that the lost December 10 sync Pod left behind."""

    return {
        "metadata": {"resourceVersion": "7"},
        "spec": {
            "holderIdentity": holder,
            "leaseDurationSeconds": 90000,
            "acquireTime": acquired,
            "renewTime": acquired,
        },
    }


def _pod(phase: str, sync: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a Pod with one phase and an optional state for its sync container."""

    statuses = [] if sync is None else [{"name": "sync", "state": sync}]
    return {"status": {"phase": phase, "containerStatuses": statuses}}


def _lock(api: FakeApi, holder: str = "sync-retry") -> lease_lock.LeaseLock:
    return lease_lock.LeaseLock(client=api, namespace=NAMESPACE, name=LEASE, holder=holder)


def test_acquire_creates_the_lease_when_none_exists() -> None:
    """Create a Lease with the requesting Pod as its holder."""
    api = FakeApi()

    message = _lock(api).acquire(duration_seconds=90000, now=NOW)

    assert message == "Lease acquired (created)."
    assert api.lease is not None
    assert api.lease["spec"]["holderIdentity"] == "sync-retry"
    assert api.lease["spec"]["leaseDurationSeconds"] == 90000
    assert api.lease["spec"]["acquireTime"] == "2026-12-11T02:00:35.000000Z"


def test_acquire_keeps_out_while_the_holder_pod_runs() -> None:
    """Keep a running Pod's Lease when another Pod tries to take it."""
    api = FakeApi(_held_lease("sync-first"), {"sync-first": _pod("Running")})

    with pytest.raises(lease_lock.LeaseLockError) as raised:
        _lock(api).acquire(duration_seconds=90000, now=NOW)

    assert raised.value.exit_code == lease_lock.EXIT_HELD
    assert str(raised.value) == ("Lease held by sync-first. Its Pod has phase Running.")
    assert api.lease is not None
    assert api.lease["spec"]["holderIdentity"] == "sync-first"


@pytest.mark.parametrize(
    ("pods", "reason"),
    [
        pytest.param({"sync-first": _pod("Failed")}, "its Pod has phase Failed", id="failed"),
        pytest.param(
            {"sync-first": _pod("Succeeded")}, "its Pod has phase Succeeded", id="succeeded"
        ),
        pytest.param({}, "its Pod no longer exists", id="gone"),
    ],
)
def test_acquire_takes_over_the_lease_of_a_pod_that_ended(pods, reason) -> None:
    """A lost sync Pod must not block its retry or the next day's run for 25 hours."""

    api = FakeApi(_held_lease("sync-first"), pods)

    message = _lock(api).acquire(duration_seconds=90000, now=NOW)

    assert message == f"Lease taken over from sync-first: {reason}."
    assert api.lease is not None
    assert api.lease["spec"]["holderIdentity"] == "sync-retry"
    assert api.lease["spec"]["renewTime"] == "2026-12-11T02:00:35.000000Z"


def test_acquire_keeps_out_when_the_holder_pod_cannot_be_read() -> None:
    """Keep the Lease when the API denies access to the holder Pod."""
    api = FakeApi(_held_lease("sync-first"), {"sync-first": 403})

    with pytest.raises(lease_lock.LeaseLockError) as raised:
        _lock(api).acquire(duration_seconds=90000, now=NOW)

    assert raised.value.exit_code == lease_lock.EXIT_HELD
    assert str(raised.value).endswith("Its Pod could not be read: HTTP 403.")


def test_acquire_preserves_an_expired_lease_if_the_pod_could_still_run() -> None:
    """Require evidence that the holder stopped even after the Lease term expires."""
    api = FakeApi(
        _held_lease("sync-old", acquired="2026-12-09T00:00:00Z"),
        {"sync-old": _pod("Unknown")},
    )

    with pytest.raises(lease_lock.LeaseLockError) as raised:
        _lock(api).acquire(duration_seconds=90000, now=NOW)
    assert raised.value.exit_code == lease_lock.EXIT_HELD
    assert api.lease is not None
    assert api.lease["spec"]["holderIdentity"] == "sync-old"


def test_acquire_reports_a_lost_race_for_the_lease() -> None:
    """Reject a takeover if another request changed the Lease after the read."""
    api = FakeApi(_held_lease("sync-first"), {"sync-first": _pod("Failed")})
    original = api.request

    def racing(path, *, method="GET", payload=None, **kwargs):
        if method == "PATCH":
            assert api.lease is not None
            api.lease["metadata"]["resourceVersion"] = "8"
        return original(path, method=method, payload=payload, **kwargs)

    api.request = racing  # type: ignore[method-assign]

    with pytest.raises(lease_lock.LeaseLockError) as raised:
        _lock(api).acquire(duration_seconds=90000, now=NOW)

    assert raised.value.exit_code == lease_lock.EXIT_UPDATE_FAILED


def _status(tmp_path: Path, exit_code: str | None) -> Path:
    status_dir = tmp_path / "lease-status"
    status_dir.mkdir()
    if exit_code is not None:
        (status_dir / "exit-code").write_text(exit_code + "\n", encoding="utf-8")
        (status_dir / "done").touch()
    return status_dir


def test_release_deletes_the_lease_after_the_status_file(tmp_path: Path) -> None:
    """Release promptly when the sync container records success."""
    api = FakeApi(_held_lease("sync-first"))
    lock = _lock(api, holder="sync-first")

    exit_code = lock.wait_for_work_end(
        _status(tmp_path, "0"), "sync", sleep=lambda _: pytest.fail("Unexpected wait")
    )

    assert exit_code == 0
    assert lock.release(exit_code) == "Deleted lease after successful sync."
    assert api.lease is None


def test_release_follows_a_sync_container_that_ended_without_its_status_file(
    tmp_path: Path,
) -> None:
    """A killed sync container must not hold the Lease until the Job deadline."""

    killed = {"terminated": {"exitCode": 137, "reason": "OOMKilled"}}
    api = FakeApi(_held_lease("sync-first"), {"sync-first": _pod("Running", sync=killed)})
    lock = _lock(api, holder="sync-first")
    waits: list[float] = []

    exit_code = lock.wait_for_work_end(_status(tmp_path, None), "sync", sleep=waits.append)

    assert exit_code == 137
    assert waits == []
    assert lock.release(exit_code) == "Deleted lease after sync exit code 137."
    assert api.lease is None


def test_release_waits_while_the_sync_container_runs(tmp_path: Path) -> None:
    """Wait until the running sync container records its exit code."""
    api = FakeApi(_held_lease("sync-first"), {"sync-first": _pod("Running", {"running": {}})})
    lock = _lock(api, holder="sync-first")
    status_dir = _status(tmp_path, None)
    waits: list[float] = []

    def finish_after_two_waits(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 2:
            (status_dir / "exit-code").write_text("7\n", encoding="utf-8")
            (status_dir / "done").touch()

    exit_code = lock.wait_for_work_end(status_dir, "sync", sleep=finish_after_two_waits)

    assert exit_code == 7
    assert waits == [lease_lock.STATUS_POLL_SECONDS] * 2


def test_release_keeps_waiting_after_a_pod_read_timeout(tmp_path: Path) -> None:
    """A short API outage must not stop the release container."""
    api = FakeApi(_held_lease("sync-first"), {"sync-first": URLError("timed out")})
    lock = _lock(api, holder="sync-first")

    def restore_api(_seconds: float) -> None:
        api.pods["sync-first"] = _pod("Running", {"terminated": {"exitCode": 137}})

    exit_code = lock.wait_for_work_end(_status(tmp_path, None), "sync", sleep=restore_api)

    assert exit_code == 137
    assert lock.release(exit_code) == "Deleted lease after sync exit code 137."


def test_release_leaves_a_lease_that_another_pod_took_over() -> None:
    """Keep another Pod's Lease during delayed cleanup by the previous holder."""
    api = FakeApi(_held_lease("sync-retry"))

    message = _lock(api, holder="sync-first").release(1)

    assert message == "Lease now held by sync-retry. Left it in place after sync exit code 1."
    assert api.lease is not None


def test_release_accepts_a_lease_that_is_already_gone() -> None:
    """Treat cleanup as complete when the Lease is already absent."""
    message = _lock(FakeApi(), holder="sync-first").release(0)

    assert message == "Lease already gone after sync exit code 0."

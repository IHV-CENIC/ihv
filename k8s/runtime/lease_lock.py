"""Hold one Kubernetes Lease as the exclusive lock of a batch Pod.

A Pod takes the Lease in an init container before its work starts, and a second container
deletes it after the work ends. The Lease term outlasts the Job deadline. So a Pod that is cut
off from the API server keeps the lock until its kubelet ends the Pod at that deadline.

A Pod that ended cannot do work, so its Lease must not block the Job retry or the next run. A
new Pod takes over a live Lease when the API server reports that the holder Pod has phase
``Failed`` or ``Succeeded``, or that the holder Pod no longer exists. Force deletion can
remove a running Pod from the API, so operators must let the Job controller stop the Pod.

The release container also watches the work container through the API. A killed work container
does not write its status file, and the release must not wait for it until the Job deadline.

Usage::

    python -m k8s.runtime.lease_lock acquire --lease NAME --duration-seconds 90000
    python -m k8s.runtime.lease_lock release --lease NAME --status-dir DIR --container sync
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
import datetime as dt
import os
from pathlib import Path
import sys
import time
from typing import Any, Protocol

from k8s.runtime.k8s_service_account import (
    SERVICE_ACCOUNT_DIRECTORY,
    KubernetesApiError,
    KubernetesServiceAccountClient,
)


EXIT_CREATE_FAILED = 12
EXIT_READ_FAILED = 13
EXIT_HELD = 14
EXIT_UPDATE_FAILED = 15
EXIT_STATUS_UNREADABLE = 16
EXIT_DELETE_FAILED = 17

ENDED_PHASES = frozenset({"Failed", "Succeeded"})
STATUS_POLL_SECONDS = 5.0
# Status-file polls between two reads of the work container state, about 30 seconds.
POLLS_PER_POD_READ = 6


class ApiClient(Protocol):
    """Send one request to the Kubernetes API, as KubernetesServiceAccountClient does."""

    def request(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: Mapping[str, Any] | None = None,
        content_type: str | None = None,
    ) -> Any:
        """Return the decoded response, or raise KubernetesApiError."""


class LeaseLockError(RuntimeError):
    """Stop a lease step with the exit code that tells its cause.

    Attributes:
        exit_code: Process exit code for the container.
    """

    def __init__(self, exit_code: int, message: str) -> None:
        """Keep the exit code with the message.

        Args:
            exit_code: Process exit code for the container.
            message: Reason for the stop.
        """

        super().__init__(message)
        self.exit_code = exit_code


def _iso(value: dt.datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse_time(raw: object) -> dt.datetime | None:
    if not raw:
        return None
    try:
        value = dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc)


@dataclass(frozen=True)
class LeaseLock:
    """Take and give back one Lease for one Pod.

    Attributes:
        client: Kubernetes API client.
        namespace: Namespace of the Lease and the Pods.
        name: Lease name.
        holder: Name of this Pod, which is the Lease holder identity.
    """

    client: ApiClient
    namespace: str
    name: str
    holder: str

    @property
    def _lease_path(self) -> str:
        return f"/apis/coordination.k8s.io/v1/namespaces/{self.namespace}/leases/{self.name}"

    def _pod(self, name: str) -> dict[str, Any]:
        return self.client.request(f"/api/v1/namespaces/{self.namespace}/pods/{name}")

    def acquire(self, duration_seconds: int, now: dt.datetime) -> str:
        """Take the Lease, or stop while a Pod that can still work holds it.

        Args:
            duration_seconds: Lease term to set.
            now: Current time in UTC.

        Returns:
            A line that tells how this Pod got the Lease.

        Raises:
            LeaseLockError: If the Lease is held, or the API refuses a request.
        """

        stamp = _iso(now)
        try:
            lease = self.client.request(self._lease_path)
        except KubernetesApiError as exc:
            if exc.status_code != 404:
                raise LeaseLockError(
                    EXIT_READ_FAILED, f"Failed reading lease: HTTP {exc.status_code}"
                ) from exc
            return self._create(duration_seconds, stamp)

        spec = lease.get("spec", {})
        current = str(spec.get("holderIdentity") or "")
        reference = _parse_time(spec.get("renewTime")) or _parse_time(spec.get("acquireTime"))
        term = int(spec.get("leaseDurationSeconds") or duration_seconds)
        until = reference + dt.timedelta(seconds=term) if reference else now
        message = "Lease acquired (patched)."
        if current and current != self.holder and until > now:
            ended, state = self._holder_state(current)
            if not ended:
                raise LeaseLockError(
                    EXIT_HELD,
                    f"Lease held by {current} until {until.isoformat()}, exiting. "
                    f"{state[0].upper()}{state[1:]}.",
                )
            message = f"Lease taken over from {current}: {state}."

        payload = {
            "metadata": {
                "resourceVersion": str(lease.get("metadata", {}).get("resourceVersion"))
            },
            "spec": {
                "holderIdentity": self.holder,
                "leaseDurationSeconds": duration_seconds,
                "acquireTime": stamp,
                "renewTime": stamp,
            },
        }
        try:
            self.client.request(
                self._lease_path,
                method="PATCH",
                payload=payload,
                content_type="application/merge-patch+json",
            )
        except KubernetesApiError as exc:
            raise LeaseLockError(
                EXIT_UPDATE_FAILED, f"Failed updating lease: HTTP {exc.status_code}"
            ) from exc
        return message

    def _create(self, duration_seconds: int, stamp: str) -> str:
        payload = {
            "apiVersion": "coordination.k8s.io/v1",
            "kind": "Lease",
            "metadata": {"name": self.name, "namespace": self.namespace},
            "spec": {
                "holderIdentity": self.holder,
                "leaseDurationSeconds": duration_seconds,
                "acquireTime": stamp,
                "renewTime": stamp,
            },
        }
        try:
            self.client.request(
                f"/apis/coordination.k8s.io/v1/namespaces/{self.namespace}/leases",
                method="POST",
                payload=payload,
                content_type="application/json",
            )
        except KubernetesApiError as exc:
            raise LeaseLockError(
                EXIT_CREATE_FAILED, f"Failed creating lease: HTTP {exc.status_code}"
            ) from exc
        return "Lease acquired (created)."

    def _holder_state(self, holder: str) -> tuple[bool, str]:
        """Return whether the holder Pod ended, and a phrase that tells its state."""

        try:
            pod = self._pod(holder)
        except KubernetesApiError as exc:
            if exc.status_code == 404:
                return True, "its Pod no longer exists"
            return False, f"its Pod could not be read: HTTP {exc.status_code}"
        phase = str(pod.get("status", {}).get("phase") or "Unknown")
        return phase in ENDED_PHASES, f"its Pod has phase {phase}"

    def wait_for_work_end(
        self,
        status_dir: Path,
        container: str,
        *,
        sleep: Callable[[float], object] = time.sleep,
    ) -> int:
        """Wait until the work container ends, and return its exit code.

        The work container writes ``exit-code`` and then ``done`` in ``status_dir``. If the
        container ends without them, the exit code comes from its state in this Pod.

        Args:
            status_dir: Folder that the work container writes its status to.
            container: Name of the work container in this Pod.
            sleep: Wait function, for tests.

        Returns:
            Exit code of the work container.

        Raises:
            LeaseLockError: If the status file does not hold an exit code.
        """

        polls = 0
        while True:
            if (status_dir / "done").exists():
                return self._status_exit_code(status_dir)
            if polls % POLLS_PER_POD_READ == 0:
                ended = self._terminated_exit_code(container)
                if ended is not None:
                    if (status_dir / "done").exists():
                        return self._status_exit_code(status_dir)
                    print(
                        f"Container {container} ended with exit code {ended} "
                        "and wrote no status file."
                    )
                    return ended
            sleep(STATUS_POLL_SECONDS)
            polls += 1

    def _terminated_exit_code(self, container: str) -> int | None:
        try:
            pod = self._pod(self.holder)
        except KubernetesApiError as exc:
            print(
                f"Could not read Pod {self.holder}: HTTP {exc.status_code}.", file=sys.stderr
            )
            return None
        except OSError as exc:
            print(f"Could not read Pod {self.holder}: {exc}.", file=sys.stderr)
            return None
        for status in pod.get("status", {}).get("containerStatuses", []):
            terminated = status.get("state", {}).get("terminated")
            if status.get("name") == container and terminated:
                return int(terminated.get("exitCode", 1))
        return None

    @staticmethod
    def _status_exit_code(status_dir: Path) -> int:
        try:
            return int((status_dir / "exit-code").read_text(encoding="utf-8").strip() or "0")
        except (OSError, ValueError) as exc:
            raise LeaseLockError(
                EXIT_STATUS_UNREADABLE, f"Failed reading sync exit code: {exc}"
            ) from exc

    def release(self, exit_code: int) -> str:
        """Delete the Lease while this Pod holds it.

        Args:
            exit_code: Exit code of the work container, for the log line.

        Returns:
            A line that tells what happened to the Lease.

        Raises:
            LeaseLockError: If the API refuses the read or the delete.
        """

        after = f"sync exit code {exit_code}"
        try:
            lease = self.client.request(self._lease_path)
        except KubernetesApiError as exc:
            if exc.status_code == 404:
                return f"Lease already gone after {after}."
            raise LeaseLockError(
                EXIT_DELETE_FAILED,
                f"Failed reading lease after {after}: HTTP {exc.status_code}",
            ) from exc
        current = str(lease.get("spec", {}).get("holderIdentity") or "")
        if current != self.holder:
            return f"Lease now held by {current}. Left it in place after {after}."
        version = str(lease.get("metadata", {}).get("resourceVersion"))
        try:
            self.client.request(
                self._lease_path,
                method="DELETE",
                payload={"preconditions": {"resourceVersion": version}},
                content_type="application/json",
            )
        except KubernetesApiError as exc:
            if exc.status_code != 404:
                raise LeaseLockError(
                    EXIT_DELETE_FAILED,
                    f"Failed deleting lease after {after}: HTTP {exc.status_code}",
                ) from exc
        if exit_code == 0:
            return "Deleted lease after successful sync."
        return f"Deleted lease after {after}."


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("acquire", "release"))
    parser.add_argument("--lease", required=True, help="Lease name")
    parser.add_argument("--duration-seconds", type=int, default=90000, help="Lease term")
    parser.add_argument("--status-dir", type=Path, help="Status folder of the work container")
    parser.add_argument("--container", default="sync", help="Name of the work container")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one lease step in this Pod.

    Args:
        argv: Command-line arguments without the program name.

    Returns:
        Process exit code.
    """

    args = _parser().parse_args(argv)
    holder = os.environ.get("POD_NAME")
    if not holder:
        print("Set POD_NAME to the name of this Pod.", file=sys.stderr)
        return EXIT_READ_FAILED
    directory = Path(
        os.environ.get("KUBERNETES_SERVICEACCOUNT_DIR", SERVICE_ACCOUNT_DIRECTORY)
    )
    lock = LeaseLock(
        client=KubernetesServiceAccountClient.from_environment(),
        namespace=(directory / "namespace").read_text(encoding="utf-8").strip(),
        name=args.lease,
        holder=holder,
    )
    try:
        if args.step == "acquire":
            print(lock.acquire(args.duration_seconds, dt.datetime.now(dt.timezone.utc)))
        else:
            if args.status_dir is None:
                raise LeaseLockError(EXIT_STATUS_UNREADABLE, "release needs --status-dir")
            print(lock.release(lock.wait_for_work_end(args.status_dir, args.container)))
    except LeaseLockError as exc:
        print(str(exc), file=sys.stderr)
        return exc.exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

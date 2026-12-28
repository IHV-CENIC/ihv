"""Wake each hibernated ThingsBoard mirror, wait until it streams, and hibernate it again.

The South-East and Pacific CloudNativePG copies are hibernated data mirrors. The West primary
holds no slot for them, and it keeps about 42 hours of WAL by its ``wal_keep_size``. The
refresh runs twice a day, so a woken mirror streams again. A mirror that slept longer than the
kept WAL needs a new base backup. Each mirror's readiness probe uses the ``streaming``
strategy, so its Pod is Ready only when it streams from the primary within the configured lag.

A refresh marks the Cluster with ``REFRESH_MARK`` while the mirror is awake. A later run then
finishes a refresh that stopped before it hibernated the mirror. A mirror that is awake with
no mark was woken by someone else, for example for a failover, and the run leaves it alone.

When the primary removed WAL that a timed-out mirror needs, the receipt names the first
missing segment as ``missingSegment``. The catch-up Job, which runs
``storage.recovery.walg.walg_catchup``, fetches it and the next segments from the WAL-G
archive into the hibernated mirror.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
import json
import re
import sys
import time
from typing import Any, Protocol

from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient


NAMESPACE = "nrp-thingsboard"
HIBERNATION = "cnpg.io/hibernation"
REFRESH_MARK = "ihv-cenic/mirror-refresh-started"
SUCCESSFUL_OUTCOMES = frozenset({"refreshed", "skipped"})
REMOVED_SEGMENT = re.compile(r"requested WAL segment ([0-9A-F]{24}) has already been removed")


class ApiClient(Protocol):
    """Send one Kubernetes API request, as ``KubernetesServiceAccountClient`` does."""

    def request(
        self,
        path: str,
        *,
        method: str = ...,
        query: Mapping[str, str] | None = ...,
        payload: Mapping[str, Any] | None = ...,
        response_json: bool = ...,
        content_type: str | None = ...,
    ) -> Any:
        """Return the decoded response of one request."""


@dataclass(frozen=True)
class RefreshSettings:
    """Time limits of one mirror refresh.

    Attributes:
        ready_timeout_seconds: Longest wait for the woken mirror to stream again. A day of WAL
            was about 4.6 GB in December 2026.
        sleep_timeout_seconds: Longest wait for the Pod to go away after the hibernation.
        poll_seconds: Time between two reads of the Pod state.
    """

    ready_timeout_seconds: float = 2700
    sleep_timeout_seconds: float = 300
    poll_seconds: float = 15


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def refresh_mirror(
    client: ApiClient,
    cluster: str,
    settings: RefreshSettings,
    *,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
    now: Callable[[], str] = _utc_now,
) -> dict[str, Any]:
    """Refresh one mirror and return its receipt.

    Args:
        client: Kubernetes API client with get and patch access to the Cluster, list access to
            its Pods, and get access to their logs.
        cluster: Name of the CloudNativePG Cluster in ``NAMESPACE``.
        settings: Time limits of the refresh.
        sleep: Wait function, replaced in tests.
        monotonic: Clock for the time limits, replaced in tests.
        now: Wall clock for the receipt, replaced in tests.

    Returns:
        The receipt. ``outcome`` is ``refreshed``, ``timeout``, or ``skipped``. ``hibernated``
        is the time when the Pod went away, or None when it did not go away in time. After a
        timeout, ``logTail`` holds the last lines of the PostgreSQL log, and
        ``missingSegment`` names the first segment that the primary removed, when the log
        says so.

    Raises:
        KubernetesApiError: The API rejected a request. The mirror is hibernated again first
            when it was woken.
    """

    cluster_path = f"/apis/postgresql.cnpg.io/v1/namespaces/{NAMESPACE}/clusters/{cluster}"
    annotations = client.request(cluster_path)["metadata"].get("annotations") or {}
    if annotations.get(HIBERNATION) != "on" and REFRESH_MARK not in annotations:
        return {
            "cluster": cluster,
            "outcome": "skipped",
            "reason": "the mirror is awake and no refresh woke it",
        }

    def set_annotations(changes: dict[str, str | None]) -> None:
        client.request(
            cluster_path,
            method="PATCH",
            payload={"metadata": {"annotations": changes}},
            content_type="application/merge-patch+json",
        )

    def instance_pods() -> list[dict[str, Any]]:
        return client.request(
            f"/api/v1/namespaces/{NAMESPACE}/pods",
            query={"labelSelector": f"cnpg.io/cluster={cluster},cnpg.io/podRole=instance"},
        )["items"]

    def wait_for(found: Callable[[], Any], timeout: float) -> Any:
        deadline = monotonic() + timeout
        while True:
            result = found()
            if result or monotonic() >= deadline:
                return result
            sleep(settings.poll_seconds)

    def ready_pod() -> dict[str, Any] | None:
        for pod in instance_pods():
            conditions = pod.get("status", {}).get("conditions") or []
            if any(c["type"] == "Ready" and c["status"] == "True" for c in conditions):
                return pod
        return None

    def log_tail() -> list[str]:
        lines: list[str] = []
        for pod in instance_pods():
            name = pod["metadata"]["name"]
            try:
                text = client.request(
                    f"/api/v1/namespaces/{NAMESPACE}/pods/{name}/log",
                    query={"container": "postgres", "tailLines": "200", "limitBytes": "65536"},
                    response_json=False,
                )
            except KubernetesApiError as error:
                # A Pod that never started has no log. Keep the timeout receipt anyway.
                lines.append(f"log of {name} unavailable: {error}")
                continue
            lines.extend(text.splitlines())
        return lines

    receipt: dict[str, Any] = {"cluster": cluster, "outcome": "timeout", "woken": now()}
    started = monotonic()
    try:
        set_annotations({HIBERNATION: "off", REFRESH_MARK: receipt["woken"]})
        pod = wait_for(ready_pod, settings.ready_timeout_seconds)
        if pod is not None:
            receipt.update(
                outcome="refreshed",
                ready=now(),
                secondsToReady=round(monotonic() - started),
                pod=pod["metadata"]["name"],
                node=pod.get("spec", {}).get("nodeName"),
            )
        else:
            # The Pod and its log go away with the hibernation, so keep the end of the log.
            receipt["logTail"] = log_tail()
            removed = REMOVED_SEGMENT.search("\n".join(receipt["logTail"]))
            if removed:
                receipt["missingSegment"] = removed.group(1)
    finally:
        set_annotations({HIBERNATION: "on", REFRESH_MARK: None})
        gone = wait_for(lambda: not instance_pods(), settings.sleep_timeout_seconds)
        receipt["hibernated"] = now() if gone else None
    return receipt


def main(argv: list[str] | None = None) -> int:
    """Refresh each named mirror, print one JSON receipt, and return the exit status.

    Args:
        argv: Command arguments without the program name.

    Returns:
        0 when each mirror was refreshed or skipped and is hibernated again, otherwise 1.
    """

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--cluster",
        action="append",
        required=True,
        help="CloudNativePG Cluster of one hibernated mirror. Give it once for each mirror.",
    )
    parser.add_argument(
        "--ready-timeout-seconds", type=float, default=RefreshSettings.ready_timeout_seconds
    )
    arguments = parser.parse_args(argv)
    settings = RefreshSettings(ready_timeout_seconds=arguments.ready_timeout_seconds)
    client = KubernetesServiceAccountClient.from_environment()
    receipts: list[dict[str, Any]] = []
    for cluster in arguments.cluster:
        try:
            receipts.append(refresh_mirror(client, cluster, settings))
        except Exception as error:  # Record the failure and refresh the next mirror.
            receipts.append(
                {
                    "cluster": cluster,
                    "outcome": "error",
                    "error": f"{type(error).__name__}: {error}",
                }
            )
    print(json.dumps({"receipts": receipts}, indent=2))
    healthy = all(
        receipt["outcome"] in SUCCESSFUL_OUTCOMES
        and (receipt["outcome"] == "skipped" or receipt.get("hibernated"))
        for receipt in receipts
    )
    return 0 if healthy else 1


if __name__ == "__main__":
    sys.exit(main())

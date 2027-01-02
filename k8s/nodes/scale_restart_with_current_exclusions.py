"""Restart a singleton workload that holds a ReadWriteOnce volume, with the current node lists.

A rollout restart starts the new Pod before the old one stops. The new Pod can then wait for
the volume of the old node (``FailedAttachVolume``). This restart scales the workload to 0,
waits until no Pod matches the selector, and waits a grace time for the volume to detach. Then
one JSON patch scales it to 1 and sets each hostname list to the published node exclusion
registry, and the restart waits for a ready Pod.

Usage::

    python3 -m k8s.nodes.scale_restart_with_current_exclusions deployment/hub \\
        --selector app=jupyterhub,component=hub

Inputs: ``POD_NAMESPACE``, the projected service-account token, and the registry claim, as
``k8s.nodes.current_exclusions`` reads it.

Side effects: two patches of the workload: ``spec.replicas`` 0, then one JSON patch with the
hostname lists and ``spec.replicas`` 1. The second patch tests ``metadata.resourceVersion``,
so the API server refuses it when the object changed after we read it.

Exit: 0 after a ready Pod. 1 when a read, a patch, or a wait fails; the message gives the HTTP
status and the whole response body.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Mapping
from dataclasses import dataclass
import os
from pathlib import Path
import sys
import time
from typing import Any, Protocol

from k8s.nodes.cluster_node_exclusions import REGISTRY_PATH_ENV, read_json
from k8s.nodes.current_exclusions import (
    CONSUMERS,
    CONSUMERS_PATH_ENV,
    REGISTRY,
    current_list_ops,
)
from k8s.nodes.live_drift import published_paths
from k8s.runtime.k8s_service_account import KubernetesApiError, KubernetesServiceAccountClient

RESOURCES = {"deployment": "deployments", "statefulset": "statefulsets"}
JSON_PATCH = "application/json-patch+json"
MERGE_PATCH = "application/merge-patch+json"
POLL_SECONDS = 10


class _Client(Protocol):
    def request(
        self,
        path: str,
        *,
        method: str = ...,
        query: Mapping[str, str] | None = ...,
        payload: Any = ...,
        content_type: str | None = ...,
    ) -> Any: ...


class RestartFailed(RuntimeError):
    """A step of the restart failed. The message says which step and why."""


@dataclass(frozen=True)
class Target:
    """The workload to restart.

    Attributes:
        namespace: Namespace of the workload and its Pods.
        kind: ``deployment`` or ``statefulset``.
        name: Name of the workload.
        selector: Label selector of its Pods.
    """

    namespace: str
    kind: str
    name: str
    selector: str

    @property
    def path(self) -> str:
        """Return the API path of the workload."""
        return f"/apis/apps/v1/namespaces/{self.namespace}/{RESOURCES[self.kind]}/{self.name}"


def _call(client: _Client, step: str, path: str, **kwargs: Any) -> Any:
    try:
        return client.request(path, **kwargs)
    except KubernetesApiError as error:
        raise RestartFailed(
            f"{step}: HTTP {error.status_code} for {path}: {error.detail}"
        ) from None


def _pods(client: _Client, target: Target) -> list[dict[str, Any]]:
    body = _call(
        client,
        f"list the Pods of {target.selector}",
        f"/api/v1/namespaces/{target.namespace}/pods",
        query={"labelSelector": target.selector},
    )
    return list(body.get("items", []))


def _ready(pod: Mapping[str, Any]) -> bool:
    conditions = (pod.get("status") or {}).get("conditions") or []
    return any(c.get("type") == "Ready" and c.get("status") == "True" for c in conditions)


def _wait(
    what: str,
    done: Callable[[], bool],
    timeout: float,
    *,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> None:
    deadline = clock() + timeout
    while not done():
        if clock() >= deadline:
            raise RestartFailed(f"Timed out after {timeout:.0f} s waiting {what}.")
        sleep(POLL_SECONDS)


def restart(
    client: _Client,
    target: Target,
    registry: Mapping[str, Any],
    consumers: list[dict[str, Any]],
    *,
    detach_grace: float,
    timeout: float,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    log: Callable[[str], None] = print,
) -> None:
    """Scale the workload to 0 and back to 1, with the current hostname lists.

    Args:
        client: Kubernetes API client.
        target: The workload and the selector of its Pods.
        registry: The published node exclusion registry.
        consumers: The ``consumers`` of the published index.
        detach_grace: Seconds to wait after the last Pod is gone.
        timeout: Seconds for each wait: for the Pods to go, and for a ready Pod.
        sleep: Sleep function, for tests.
        clock: Monotonic clock, for tests.
        log: Progress output.

    Raises:
        RestartFailed: When a read, a patch, or a wait fails.
    """

    label = f"{target.kind}/{target.name}"
    log(f"Scaling {label} to 0 replicas...")
    _call(
        client,
        f"scale {label} to 0",
        target.path,
        method="PATCH",
        payload={"spec": {"replicas": 0}},
        content_type=MERGE_PATCH,
    )
    log(f"Waiting for the Pods of {target.selector} to end...")
    _wait(
        f"for the Pods of {target.selector} to end",
        lambda: not _pods(client, target),
        timeout,
        sleep=sleep,
        clock=clock,
    )
    log(f"Waiting {detach_grace:.0f} s for the ReadWriteOnce volume to detach...")
    sleep(detach_grace)
    live = _call(client, f"read {label}", target.path)
    ops = current_list_ops(live, dict(registry), consumers)
    log(f"Scaling {label} to 1 replica; {len(ops) // 2} hostname lists take the registry...")
    patch = [
        {
            "op": "test",
            "path": "/metadata/resourceVersion",
            "value": live["metadata"]["resourceVersion"],
        },
        *ops,
        {"op": "replace", "path": "/spec/replicas", "value": 1},
    ]
    _call(
        client,
        f"scale {label} to 1",
        target.path,
        method="PATCH",
        payload=patch,
        content_type=JSON_PATCH,
    )
    log(f"Waiting for a ready Pod of {label}...")
    _wait(
        f"for a ready Pod of {label}",
        lambda: any(_ready(pod) for pod in _pods(client, target)),
        timeout,
        sleep=sleep,
        clock=clock,
    )
    log("Safe restart completed.")


def _target(text: str) -> tuple[str, str]:
    kind, _, name = text.partition("/")
    if kind not in RESOURCES or not name:
        raise argparse.ArgumentTypeError(f"give KIND/NAME with KIND in {sorted(RESOURCES)}")
    return kind, name


def main(argv: list[str] | None = None, *, client: _Client | None = None) -> int:
    """Run one restart from the command line."""

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("target", type=_target, help="KIND/NAME, for example deployment/hub")
    parser.add_argument("--selector", required=True, help="label selector of its Pods")
    parser.add_argument("--detach-grace", type=float, default=300.0)
    parser.add_argument("--timeout", type=float, default=900.0)
    parser.add_argument(
        "--registry", type=Path, default=Path(os.environ.get(REGISTRY_PATH_ENV) or REGISTRY)
    )
    parser.add_argument(
        "--consumers", type=Path, default=Path(os.environ.get(CONSUMERS_PATH_ENV) or CONSUMERS)
    )
    args = parser.parse_args(argv)
    kind, name = args.target
    target = Target(os.environ["POD_NAMESPACE"], kind, name, args.selector)
    registry_path, consumers_path = published_paths(args.registry, args.consumers)
    try:
        restart(
            client or KubernetesServiceAccountClient.from_environment(),
            target,
            read_json(registry_path),
            read_json(consumers_path)["consumers"],
            detach_grace=args.detach_grace,
            timeout=args.timeout,
        )
    except RestartFailed as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

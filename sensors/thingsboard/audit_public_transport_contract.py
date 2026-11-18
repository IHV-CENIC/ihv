#!/usr/bin/env python3
"""Audit the live ThingsBoard public transport contract without changing routing."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import socket
import sys
from typing import Any

from sensors.transport import kubectl_transport
from sensors.thingsboard import public_transport_contract
from common.io.json_helpers import run_json_report_command
from common.values.time_helpers import utc_now_iso


DEFAULT_OUTPUT = Path(
    "tmp/tasks/sensors/thingsboard/evidence/thingsboard-public-transport-audit.json"
)
PRODUCTION_POD_SELECTOR = "app=thingsboard-dind-auto"
DOCKER_CONTAINER = "docker-dind"
THINGSBOARD_CONTAINER = "workspace-thingsboard-ce-1"
POSTGRES_CONTAINER = "workspace-postgres-1"


def _kubectl_json(namespace: str, *args: str) -> dict[str, Any]:
    """Run one namespaced kubectl read and require an object-shaped response."""

    payload = json.loads(kubectl_transport.run(["-n", namespace, *args, "-o", "json"]))
    if not isinstance(payload, dict):
        raise ValueError("kubectl response is not a JSON object")
    return payload


def _selected_pod(pods: dict[str, Any]) -> str:
    """Return the sole fully ready production Docker-in-Docker Pod."""

    items = pods.get("items")
    if not isinstance(items, list):
        raise ValueError("production Pod response has no item list")
    ready: list[str] = []
    for pod in items:
        statuses = pod.get("status", {}).get("containerStatuses", [])
        if pod.get("status", {}).get("phase") != "Running" or not statuses:
            continue
        if all(status.get("ready") is True for status in statuses):
            name = pod.get("metadata", {}).get("name")
            if isinstance(name, str) and name:
                ready.append(name)
    if len(ready) != 1:
        raise ValueError(f"expected one fully ready production Pod, found {len(ready)}")
    return ready[0]


def _docker_exec(namespace: str, pod: str, container: str, *args: str) -> str:
    """Execute one read-only command in a nested production container."""

    return kubectl_transport.run(
        [
            "-n",
            namespace,
            "exec",
            pod,
            "-c",
            DOCKER_CONTAINER,
            "--",
            "docker",
            "exec",
            container,
            *args,
        ]
    )


def _port_connectable(host: str, port: int) -> bool:
    """Return whether one public TCP endpoint accepts a connection."""

    try:
        with socket.create_connection((host, port), timeout=5):
            return True
    except OSError:
        return False


def collect_report(namespace: str) -> dict[str, Any]:
    """Collect current production and native transport evidence."""

    production_service = _kubectl_json(
        namespace,
        "get",
        "service",
        public_transport_contract.PRODUCTION_SERVICE,
    )
    native_service = _kubectl_json(
        namespace,
        "get",
        "service",
        public_transport_contract.NATIVE_SERVICE,
    )
    pod = _selected_pod(_kubectl_json(namespace, "get", "pods", "-l", PRODUCTION_POD_SELECTOR))
    proc_net = _docker_exec(
        namespace,
        pod,
        THINGSBOARD_CONTAINER,
        "sh",
        "-c",
        'for name in tcp tcp6 udp udp6; do echo "__${name}__"; cat "/proc/net/${name}"; done',
    )
    count_rows = _docker_exec(
        namespace,
        pod,
        POSTGRES_CONTAINER,
        "psql",
        "-X",
        "-U",
        "postgres",
        "-d",
        "thingsboard",
        "-At",
        "-F",
        "\t",
        "-c",
        "select 'device_profile_transport', transport_type::text, count(*) "
        "from device_profile group by transport_type "
        "union all select 'assigned_device_transport', dp.transport_type::text, count(*) "
        "from device d join device_profile dp on dp.id=d.device_profile_id "
        "group by dp.transport_type "
        "union all select 'device_credentials', credentials_type::text, count(*) "
        "from device_credentials group by credentials_type order by 1, 2;",
    )
    log_matches_text = kubectl_transport.run(
        [
            "-n",
            namespace,
            "exec",
            pod,
            "-c",
            DOCKER_CONTAINER,
            "--",
            "sh",
            "-c",
            "docker logs --since "
            f"{public_transport_contract.LOG_WINDOW_HOURS}h "
            f"{THINGSBOARD_CONTAINER} 2>&1 | "
            "grep -Eic 'lwm2m|mqtt.*(ssl|tls)|(ssl|tls).*mqtt' || true",
        ]
    ).strip()
    ingress = production_service.get("status", {}).get("loadBalancer", {}).get("ingress")
    if not isinstance(ingress, list) or len(ingress) != 1:
        raise ValueError("production Service does not have exactly one public address")
    host = ingress[0].get("ip") or ingress[0].get("hostname")
    if not isinstance(host, str) or not host:
        raise ValueError("production Service public address is missing")
    return public_transport_contract.build_report(
        namespace=namespace,
        production_service=production_service,
        native_service=native_service,
        listeners=public_transport_contract.parse_proc_net_listeners(proc_net),
        counts=public_transport_contract.parse_count_rows(count_rows),
        log_matches=int(log_matches_text),
        mqtt_connectable=_port_connectable(host, 1883),
        mqtt_tls_connectable=_port_connectable(host, 8883),
        audited_at=utc_now_iso(),
    )


def main(argv: list[str] | None = None) -> int:
    """Run the read-only audit and persist its credential-free result."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--namespace", default="nrp-thingsboard")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    def report_exit_code(report: dict[str, Any]) -> int:
        """Require a resolved contract and retain its post-report diagnostic."""

        if report["resolved_contract"]["resolved"]:
            return 0
        print("ThingsBoard public transport contract remains unresolved", file=sys.stderr)
        return 1

    return run_json_report_command(
        lambda: collect_report(args.namespace),
        output_path=args.output,
        failure_prefix="ThingsBoard public transport audit failed",
        handled_errors=(OSError, ValueError, json.JSONDecodeError),
        exit_code=report_exit_code,
    )


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "collect_report",
    "main",
]

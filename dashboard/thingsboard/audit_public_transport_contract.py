#!/usr/bin/env python3
"""Audit the live ThingsBoard public transport contract without changing routing."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import socket
import sys
from typing import Any

from dashboard import kubectl_transport
from scripts.json_helpers import write_json


DEFAULT_OUTPUT = Path(
    "dashboard/thingsboard/reconciliation/thingsboard-public-transport-audit.json"
)
PRODUCTION_SERVICE = "thingsboard-dind-lb"
NATIVE_SERVICE = "thingsboard-native-staging"
PRODUCTION_POD_SELECTOR = "app=thingsboard-dind-auto"
DOCKER_CONTAINER = "docker-dind"
THINGSBOARD_CONTAINER = "workspace-thingsboard-ce-1"
POSTGRES_CONTAINER = "workspace-postgres-1"
LOG_WINDOW_HOURS = 720
RETAINED_PORTS = {
    ("http", 8080, "TCP"),
    ("edge", 7070, "TCP"),
    ("mqtt", 1883, "TCP"),
    ("coap", 5683, "UDP"),
}
OMITTED_PORT_NAMES = {
    "mqtts",
    "coap-dtls",
    "coap-lwm2m",
    "coap-lwm2m-dtls",
    "coap-lwm2m-bootstrap",
    "coap-lwm2m-bootstrap-dtls",
}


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


def parse_proc_net_listeners(source: str) -> dict[str, list[int]]:
    """Parse listening TCP and bound UDP ports from marked ``/proc/net`` tables."""

    protocol: str | None = None
    ports: dict[str, set[int]] = {"tcp": set(), "udp": set()}
    for raw_line in source.splitlines():
        line = raw_line.strip()
        if line in {"__tcp__", "__tcp6__", "__udp__", "__udp6__"}:
            protocol = "tcp" if line.startswith("__tcp") else "udp"
            continue
        fields = line.split()
        if protocol is None or len(fields) < 4 or fields[0] == "sl":
            continue
        expected_state = "0A" if protocol == "tcp" else "07"
        if fields[3] != expected_state or ":" not in fields[1]:
            continue
        ports[protocol].add(int(fields[1].rsplit(":", 1)[1], 16))
    return {name: sorted(values) for name, values in ports.items()}


def parse_count_rows(source: str) -> dict[str, dict[str, int]]:
    """Parse categorized tab-separated count rows returned by PostgreSQL."""

    counts: dict[str, dict[str, int]] = {}
    for line in source.splitlines():
        if not line.strip():
            continue
        category, name, count = line.split("\t")
        counts.setdefault(category, {})[name] = int(count)
    return counts


def normalized_service_ports(service: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the stable public contract fields from one Kubernetes Service."""

    ports = service.get("spec", {}).get("ports")
    if not isinstance(ports, list):
        raise ValueError("Service response has no port list")
    normalized = [
        {
            "name": port["name"],
            "port": int(port["port"]),
            "protocol": port.get("protocol", "TCP"),
            "target_port": port.get("targetPort", port["port"]),
        }
        for port in ports
    ]
    return sorted(normalized, key=lambda port: (port["protocol"], port["port"]))


def _port_set(ports: list[dict[str, Any]]) -> set[tuple[str, int, str]]:
    """Return comparable name, port, and protocol tuples."""

    return {(port["name"], port["port"], port["protocol"]) for port in ports}


def build_report(
    *,
    namespace: str,
    production_service: dict[str, Any],
    native_service: dict[str, Any],
    listeners: dict[str, list[int]],
    counts: dict[str, dict[str, int]],
    log_matches: int,
    mqtt_connectable: bool,
    mqtt_tls_connectable: bool,
    audited_at: str,
) -> dict[str, Any]:
    """Build the credential-free transport contract and its fail-closed decision."""

    production_ports = normalized_service_ports(production_service)
    native_ports = normalized_service_ports(native_service)
    assigned = counts.get("assigned_device_transport", {})
    profile_counts = counts.get("device_profile_transport", {})
    credential_counts = counts.get("device_credentials", {})
    production_port_numbers = {port["port"] for port in production_ports}
    production_listeners = {
        protocol: sorted(production_port_numbers.intersection(ports))
        for protocol, ports in listeners.items()
    }
    omitted = [port for port in production_ports if port["name"] in OMITTED_PORT_NAMES]
    native_contract = _port_set(native_ports)
    mqtt_tls_unused = 8883 not in production_listeners["tcp"] and not mqtt_tls_connectable
    lwm2m_unused = assigned.get("LWM2M", 0) == 0 and log_matches == 0
    resolved = (
        RETAINED_PORTS <= native_contract
        and mqtt_connectable
        and mqtt_tls_unused
        and lwm2m_unused
        and {port["name"] for port in omitted} == OMITTED_PORT_NAMES
    )
    return {
        "schema_version": 1,
        "audited_at_utc": audited_at,
        "namespace": namespace,
        "production": {
            "service": PRODUCTION_SERVICE,
            "external_ip": production_service.get("status", {})
            .get("loadBalancer", {})
            .get("ingress", [{}])[0]
            .get("ip"),
            "configured_ports": production_ports,
            "listening_public_ports": production_listeners,
            "device_profile_transport_counts": profile_counts,
            "assigned_device_transport_counts": assigned,
            "device_credential_type_counts": credential_counts,
            "recent_log_window_hours": LOG_WINDOW_HOURS,
            "mqtt_tls_or_lwm2m_log_matches": log_matches,
            "mqtt_plaintext_connectable": mqtt_connectable,
            "mqtt_tls_connectable": mqtt_tls_connectable,
        },
        "native_staging": {
            "service": NATIVE_SERVICE,
            "configured_ports": native_ports,
        },
        "resolved_contract": {
            "retain": [
                {"name": name, "port": port, "protocol": protocol}
                for name, port, protocol in sorted(RETAINED_PORTS)
            ],
            "omit_at_cutover": omitted,
            "mqtt_tls_required": not mqtt_tls_unused,
            "lwm2m_required": not lwm2m_unused,
            "resolved": resolved,
            "production_routing_mutated": False,
            "recheck_before_cutover": True,
        },
    }


def _port_connectable(host: str, port: int) -> bool:
    """Return whether one public TCP endpoint accepts a connection."""

    try:
        with socket.create_connection((host, port), timeout=5):
            return True
    except OSError:
        return False


def collect_report(namespace: str) -> dict[str, Any]:
    """Collect current production and native transport evidence."""

    production_service = _kubectl_json(namespace, "get", "service", PRODUCTION_SERVICE)
    native_service = _kubectl_json(namespace, "get", "service", NATIVE_SERVICE)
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
            f"docker logs --since {LOG_WINDOW_HOURS}h {THINGSBOARD_CONTAINER} 2>&1 | "
            "grep -Eic 'lwm2m|mqtt.*(ssl|tls)|(ssl|tls).*mqtt' || true",
        ]
    ).strip()
    ingress = production_service.get("status", {}).get("loadBalancer", {}).get("ingress")
    if not isinstance(ingress, list) or len(ingress) != 1:
        raise ValueError("production Service does not have exactly one public address")
    host = ingress[0].get("ip") or ingress[0].get("hostname")
    if not isinstance(host, str) or not host:
        raise ValueError("production Service public address is missing")
    return build_report(
        namespace=namespace,
        production_service=production_service,
        native_service=native_service,
        listeners=parse_proc_net_listeners(proc_net),
        counts=parse_count_rows(count_rows),
        log_matches=int(log_matches_text),
        mqtt_connectable=_port_connectable(host, 1883),
        mqtt_tls_connectable=_port_connectable(host, 8883),
        audited_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    )


def main(argv: list[str] | None = None) -> int:
    """Run the read-only audit and persist its credential-free result."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--namespace", default="nrp-thingsboard")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    try:
        report = collect_report(args.namespace)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"ThingsBoard public transport audit failed: {error}", file=sys.stderr)
        return 1
    write_json(args.output, report, create_parents=True, sort_keys=True)
    print(json.dumps(report, indent=2, sort_keys=True))
    if not report["resolved_contract"]["resolved"]:
        print("ThingsBoard public transport contract remains unresolved", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "build_report",
    "collect_report",
    "main",
    "normalized_service_ports",
    "parse_count_rows",
    "parse_proc_net_listeners",
]

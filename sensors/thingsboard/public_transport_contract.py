"""Define pure ThingsBoard public-transport parsing and cutover decisions."""

from __future__ import annotations

from typing import Any


PRODUCTION_SERVICE = "thingsboard-dind-lb"
NATIVE_SERVICE = "thingsboard-native-staging"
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


def parse_proc_net_listeners(source: str) -> dict[str, list[int]]:
    """Parse listening TCP and bound UDP ports from marked procfs tables.

    Args:
        source: Concatenated ``/proc/net`` tables separated by protocol markers.

    Returns:
        Sorted TCP and UDP port inventories.
    """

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
    """Parse categorized tab-separated PostgreSQL count rows.

    Args:
        source: Newline-separated category, name, and count fields.

    Returns:
        Counts grouped by category and name.
    """

    counts: dict[str, dict[str, int]] = {}
    for line in source.splitlines():
        if not line.strip():
            continue
        category, name, count = line.split("\t")
        counts.setdefault(category, {})[name] = int(count)
    return counts


def normalized_service_ports(service: dict[str, Any]) -> list[dict[str, Any]]:
    """Project one Kubernetes Service to stable public transport fields.

    Args:
        service: Kubernetes Service API object.

    Returns:
        Ports sorted by protocol and public port number.

    Raises:
        ValueError: If the Service does not contain a port list.
    """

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
    """Build a credential-free, fail-closed public transport decision.

    Args:
        namespace: Kubernetes namespace containing both ThingsBoard services.
        production_service: Live production Service API object.
        native_service: Native-staging Service API object.
        listeners: Listening production ports grouped by protocol.
        counts: Device/profile transport and credential counts.
        log_matches: Recent MQTT TLS or LwM2M log-match count.
        mqtt_connectable: Whether plaintext MQTT accepts a public connection.
        mqtt_tls_connectable: Whether MQTT TLS accepts a public connection.
        audited_at: UTC audit timestamp retained in the report.

    Returns:
        Credential-free evidence and the resolved cutover decision.
    """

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


__all__ = [
    "LOG_WINDOW_HOURS",
    "NATIVE_SERVICE",
    "PRODUCTION_SERVICE",
    "build_report",
    "normalized_service_ports",
    "parse_count_rows",
    "parse_proc_net_listeners",
]

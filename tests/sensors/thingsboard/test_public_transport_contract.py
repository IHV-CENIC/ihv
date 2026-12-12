"""Tests for the read-only ThingsBoard public transport audit."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sensors.thingsboard import audit_public_transport_contract
from sensors.thingsboard import public_transport_contract
from sensors.thingsboard.public_transport_contract import (
    build_report,
    parse_count_rows,
    parse_proc_net_listeners,
)


def _service(name: str, ports: list[tuple[str, int, str, str | int]]) -> dict:
    """Build one minimal Kubernetes Service response."""

    return {
        "metadata": {"name": name},
        "spec": {
            "ports": [
                {
                    "name": port_name,
                    "port": port,
                    "protocol": protocol,
                    "targetPort": target_port,
                }
                for port_name, port, protocol, target_port in ports
            ]
        },
        "status": {"loadBalancer": {"ingress": [{"ip": "192.0.2.10"}]}},
    }


def _production_service() -> dict:
    """Build the ten-port legacy public Service contract."""

    return _service(
        "thingsboard-dind-lb",
        [
            ("http", 8080, "TCP", 8080),
            ("rpc", 7070, "TCP", 7070),
            ("mqtt", 1883, "TCP", 1883),
            ("mqtts", 8883, "TCP", 8883),
            ("coap", 5683, "UDP", 5683),
            ("coap-dtls", 5684, "UDP", 5684),
            ("coap-lwm2m", 5685, "UDP", 5685),
            ("coap-lwm2m-dtls", 5686, "UDP", 5686),
            ("coap-lwm2m-bootstrap", 5687, "UDP", 5687),
            ("coap-lwm2m-bootstrap-dtls", 5688, "UDP", 5688),
        ],
    )


def _native_service() -> dict:
    """Build the four-port native gateway contract."""

    return _service(
        "thingsboard-native-staging",
        [
            ("http", 8080, "TCP", "http"),
            ("mqtt", 1883, "TCP", "mqtt"),
            ("edge", 7070, "TCP", "edge"),
            ("coap", 5683, "UDP", "coap"),
        ],
    )


def _counts() -> dict[str, dict[str, int]]:
    """Return a production inventory without LwM2M profiles."""

    return {
        "device_profile_transport": {"DEFAULT": 4},
        "assigned_device_transport": {"DEFAULT": 35},
        "device_credentials": {"ACCESS_TOKEN": 35},
    }


def test_proc_net_and_postgres_rows_are_normalized() -> None:
    """Decode only TCP listeners and bound UDP sockets from stable audit inputs."""

    proc_net = """
__tcp__
sl local_address rem_address st
0: 00000000:075B 00000000:0000 0A
1: 00000000:22B3 00000000:0000 06
__tcp6__
sl local_address rem_address st
0: 00000000000000000000000000000000:1F90 00000000000000000000000000000000:0000 0A
__udp__
sl local_address rem_address st
0: 00000000:1633 00000000:0000 07
"""
    assert parse_proc_net_listeners(proc_net) == {
        "tcp": [1883, 8080],
        "udp": [5683],
    }
    assert (
        parse_count_rows(
            "device_profile_transport\tDEFAULT\t4\n"
            "assigned_device_transport\tDEFAULT\t35\n"
            "device_credentials\tACCESS_TOKEN\t35\n"
        )
        == _counts()
    )
    assert public_transport_contract.__all__ == [
        "LOG_WINDOW_HOURS",
        "NATIVE_SERVICE",
        "PRODUCTION_SERVICE",
        "build_report",
        "normalized_service_ports",
        "parse_count_rows",
        "parse_proc_net_listeners",
    ]
    assert audit_public_transport_contract.__all__ == ["collect_report", "main"]
    for moved_name in (
        "build_report",
        "normalized_service_ports",
        "parse_count_rows",
        "parse_proc_net_listeners",
    ):
        assert not hasattr(audit_public_transport_contract, moved_name)


def test_transport_contract_omits_unused_tls_and_lwm2m_ports() -> None:
    """Resolve the legacy extra ports only when live and inventory evidence agree."""

    report = build_report(
        namespace="nrp-thingsboard",
        production_service=_production_service(),
        native_service=_native_service(),
        listeners={
            "tcp": [1883, 7070, 8080],
            "udp": [5683, 5685, 5686, 5687, 5688],
        },
        counts=_counts(),
        log_matches=0,
        mqtt_connectable=True,
        mqtt_tls_connectable=False,
        audited_at="2026-08-21T08:00:00Z",
    )

    decision = report["resolved_contract"]
    assert decision["resolved"] is True
    assert decision["mqtt_tls_required"] is False
    assert decision["lwm2m_required"] is False
    assert {port["name"] for port in decision["omit_at_cutover"]} == {
        "mqtts",
        "coap-dtls",
        "coap-lwm2m",
        "coap-lwm2m-dtls",
        "coap-lwm2m-bootstrap",
        "coap-lwm2m-bootstrap-dtls",
    }


def test_transport_contract_fails_closed_on_tls_or_lwm2m_evidence() -> None:
    """Require operator review when either omitted protocol has evidence of use."""

    report = build_report(
        namespace="nrp-thingsboard",
        production_service=_production_service(),
        native_service=_native_service(),
        listeners={"tcp": [1883, 7070, 8080, 8883], "udp": [5683]},
        counts={
            **_counts(),
            "assigned_device_transport": {"DEFAULT": 34, "LWM2M": 1},
        },
        log_matches=2,
        mqtt_connectable=True,
        mqtt_tls_connectable=True,
        audited_at="2026-08-21T08:00:00Z",
    )

    assert report["resolved_contract"]["resolved"] is False
    assert report["resolved_contract"]["mqtt_tls_required"] is True
    assert report["resolved_contract"]["lwm2m_required"] is True


def test_live_collector_composes_direct_transport_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Route live read-only evidence through the pure contract owner."""

    observations: list[tuple[object, ...]] = []

    def kubectl_json(namespace: str, *arguments: str) -> dict:
        observations.append(("kubectl-json", namespace, *arguments))
        if arguments[-1] == public_transport_contract.PRODUCTION_SERVICE:
            return _production_service()
        if arguments[-1] == public_transport_contract.NATIVE_SERVICE:
            return _native_service()
        return {
            "items": [
                {
                    "metadata": {"name": "thingsboard-pod"},
                    "status": {
                        "phase": "Running",
                        "containerStatuses": [{"ready": True}],
                    },
                }
            ]
        }

    def docker_exec(
        namespace: str,
        pod: str,
        container: str,
        *arguments: str,
    ) -> str:
        observations.append(("docker-exec", namespace, pod, container, *arguments))
        if container == audit_public_transport_contract.THINGSBOARD_CONTAINER:
            return "__tcp__\n0: 00000000:075B 00000000:0000 0A\n"
        return (
            "device_profile_transport\tDEFAULT\t4\n"
            "assigned_device_transport\tDEFAULT\t35\n"
            "device_credentials\tACCESS_TOKEN\t35\n"
        )

    def port_connectable(host: str, port: int) -> bool:
        observations.append(("connect", host, port))
        return port == 1883

    monkeypatch.setattr(audit_public_transport_contract, "_kubectl_json", kubectl_json)
    monkeypatch.setattr(audit_public_transport_contract, "_docker_exec", docker_exec)
    monkeypatch.setattr(
        audit_public_transport_contract,
        "_port_connectable",
        port_connectable,
    )
    monkeypatch.setattr(
        audit_public_transport_contract.kubectl,
        "run",
        lambda *command, namespace: observations.append(("kubectl-log", *command)) or "0\n",
    )

    report = audit_public_transport_contract.collect_report("nrp-thingsboard")

    assert report["resolved_contract"]["resolved"] is True
    assert report["production"]["listening_public_ports"] == {
        "tcp": [1883],
        "udp": [],
    }
    assert ("connect", "192.0.2.10", 1883) in observations
    assert ("connect", "192.0.2.10", 8883) in observations
    assert any(
        item[0] == "kubectl-log"
        and f"--since {public_transport_contract.LOG_WINDOW_HOURS}h" in str(item)
        for item in observations
    )


def test_checked_in_transport_audit_is_resolved_and_non_mutating() -> None:
    """Retain current live evidence as a credential-free cutover boundary."""

    path = Path(
        "tests/fixtures/operational_evidence/sensors/thingsboard/evidence/thingsboard-public-transport-audit.json"
    )
    report = json.loads(path.read_text(encoding="utf-8"))
    decision = report["resolved_contract"]

    assert decision["resolved"] is True
    assert decision["production_routing_mutated"] is False
    assert decision["recheck_before_cutover"] is True
    assert report["production"]["assigned_device_transport_counts"] == {"DEFAULT": 35}
    assert report["production"]["mqtt_tls_or_lwm2m_log_matches"] == 0

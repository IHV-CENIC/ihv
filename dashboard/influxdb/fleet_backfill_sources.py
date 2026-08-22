"""Discover and read ChirpStack and ThingsBoard fleet backfill sources."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from dashboard.influxdb.fleet_backfill_packets import ChirpStackTarget

if TYPE_CHECKING:
    from dashboard.chirpstack.client import ChirpStackSettings


def discover_chirpstack_targets(settings: ChirpStackSettings) -> list[ChirpStackTarget]:
    """Discover every configured ChirpStack device and application.

    Args:
        settings: Authenticated ChirpStack endpoint, tenant, and metadata.

    Returns:
        Canonical targets sorted by device name.

    Raises:
        grpc.RpcError: If application or device discovery fails.
    """

    import grpc
    from chirpstack_api.api import application_pb2, application_pb2_grpc
    from chirpstack_api.api import device_pb2, device_pb2_grpc

    channel = grpc.insecure_channel(settings.endpoint)
    applications = application_pb2_grpc.ApplicationServiceStub(channel)
    devices = device_pb2_grpc.DeviceServiceStub(channel)
    response = applications.List(
        application_pb2.ListApplicationsRequest(limit=100, tenant_id=settings.tenant_id),
        metadata=settings.metadata,
        timeout=20,
    )
    targets: list[ChirpStackTarget] = []
    for application in response.result:
        listed = devices.List(
            device_pb2.ListDevicesRequest(limit=100, application_id=application.id),
            metadata=settings.metadata,
            timeout=20,
        )
        targets.extend(
            ChirpStackTarget(application.name, item.name, item.dev_eui)
            for item in listed.result
        )
    return sorted(targets, key=lambda item: item.device_name)


def read_thingsboard_devices(connection: Any) -> list[dict[str, str]]:
    """Read ThingsBoard device identities and retained ChirpStack attributes.

    Args:
        connection: Open psycopg-compatible ThingsBoard database connection.

    Returns:
        Device records with IDs, names, and any retained application/device/DevEUI attributes.
    """

    query = """
        SELECT d.id::text, d.name, kd.key,
               COALESCE(a.str_v, a.long_v::text, a.dbl_v::text, a.bool_v::text)
        FROM device d
        LEFT JOIN attribute_kv a ON a.entity_id = d.id
        LEFT JOIN key_dictionary kd
          ON kd.key_id = a.attribute_key
         AND kd.key IN ('application_name', 'device_name', 'dev_eui')
        ORDER BY d.name
    """
    records: dict[str, dict[str, str]] = {}
    with connection.cursor() as cursor:
        cursor.execute(query)
        for device_id, name, key, value in cursor:
            record = records.setdefault(device_id, {"id": device_id, "name": name})
            if key and value is not None:
                record[key] = str(value)
    return list(records.values())


def match_sources(
    targets: Sequence[ChirpStackTarget],
    thingsboard_devices: Sequence[Mapping[str, str]],
) -> tuple[dict[ChirpStackTarget, str], list[str]]:
    """Match ThingsBoard sources to canonical targets, preferring retained DevEUI.

    Args:
        targets: Canonical ChirpStack device identities.
        thingsboard_devices: ThingsBoard identity and retained-attribute records.

    Returns:
        Target-to-ThingsBoard-ID matches and unmatched target device names.
    """

    by_eui = {
        item["dev_eui"].lower(): item for item in thingsboard_devices if item.get("dev_eui")
    }
    by_name = {item["name"]: item for item in thingsboard_devices}
    matches: dict[ChirpStackTarget, str] = {}
    missing: list[str] = []
    for target in targets:
        source = by_eui.get(target.dev_eui.lower()) or by_name.get(target.device_name)
        if source is None:
            source = by_name.get(target.application_name)
        if source is None:
            missing.append(target.device_name)
            continue
        matches[target] = source["id"]
    return matches, missing


def read_telemetry_rows(
    connection: Any,
    *,
    device_id: str,
    key_ids: Sequence[int],
    start_ms: int,
    end_ms: int,
) -> list[tuple[str, int, object, object, object, object]]:
    """Read typed payload, frame-counter, and FPort rows for one source device.

    Args:
        connection: Open psycopg-compatible ThingsBoard database connection.
        device_id: ThingsBoard entity UUID text.
        key_ids: Payload and correlation key IDs selected for the query.
        start_ms: Inclusive Unix-millisecond lower bound.
        end_ms: Inclusive Unix-millisecond upper bound.

    Returns:
        Rows ordered by timestamp and telemetry key.
    """

    query = """
        SELECT kd.key, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
        FROM ts_kv t
        JOIN key_dictionary kd ON kd.key_id = t.key
        WHERE t.entity_id = %s
          AND t.ts >= %s AND t.ts <= %s
          AND t.key = ANY(%s)
        ORDER BY t.ts, kd.key
    """
    with connection.cursor() as cursor:
        cursor.execute(query, (device_id, start_ms, end_ms, list(key_ids)))
        return list(cursor)


def telemetry_key_ids(connection: Any) -> list[int]:
    """Resolve payload and correlation key IDs for bounded source reads.

    Args:
        connection: Open psycopg-compatible ThingsBoard database connection.

    Returns:
        ThingsBoard key IDs for ``data_*``, ``f_cnt``, and ``f_port`` telemetry.
    """

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT key_id
            FROM key_dictionary
            WHERE key LIKE 'data_%%' OR key IN ('f_cnt', 'f_port')
            """
        )
        return [row[0] for row in cursor]

#!/usr/bin/env python3
"""Correlate Influx-derived empty Postgres uplinks with retained ThingsBoard telemetry."""

from __future__ import annotations

from collections import Counter
from datetime import timezone
import json
import os

import psycopg2

from sensors.influxdb.fleet_backfill_packets import source_value_from_columns
from sensors.influxdb.fleet_backfill_sources import read_thingsboard_devices


def required(name: str) -> str:
    """Return one required process environment value."""

    value = os.environ.get(name, "")
    if not value:
        raise ValueError(f"{name} is required")
    return value


def main() -> None:
    """Print a credential-free correlation summary."""

    map_connection = psycopg2.connect(
        host="127.0.0.1",
        port=15433,
        dbname=required("MAP_PG_DATABASE"),
        user=required("MAP_PG_USER"),
        password=required("MAP_PG_PASSWORD"),
        connect_timeout=20,
    )
    tb_connection = psycopg2.connect(
        host="127.0.0.1",
        port=25432,
        dbname="thingsboard",
        user="postgres",
        password=required("TB_PG_PASSWORD"),
        connect_timeout=20,
    )
    try:
        with map_connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT dev_eui, device_name, observed_at, f_cnt, f_port,
                       encode(data, 'hex')
                FROM chirpstack.uplinks
                WHERE object = '{}'::jsonb
                  AND sources @> ARRAY['influxdb']::text[]
                ORDER BY observed_at, dev_eui
                """
            )
            empty_uplinks = list(cursor)

        thingsboard_devices = read_thingsboard_devices(tb_connection)
        by_eui = {
            item["dev_eui"].lower(): item
            for item in thingsboard_devices
            if item.get("dev_eui")
        }
        by_name = {item["name"]: item for item in thingsboard_devices}
        outcomes: Counter[str] = Counter()
        matched_rows: list[dict[str, object]] = []
        unmatched_rows: list[dict[str, object]] = []
        for dev_eui, device_name, observed_at, frame_counter, f_port, raw_hex in empty_uplinks:
            source = by_eui.get(dev_eui.strip().lower()) or by_name.get(device_name)
            if source is None:
                outcomes["missing_thingsboard_device"] += 1
                unmatched_rows.append(
                    {
                        "reason": "missing_thingsboard_device",
                        "dev_eui": dev_eui.strip(),
                        "device_name": device_name,
                        "frame_counter": frame_counter,
                        "influx_observed_at": observed_at.isoformat(),
                        "influx_f_port": f_port,
                        "raw_hex_present": raw_hex is not None,
                    }
                )
                continue
            observed_ms = int(observed_at.astimezone(timezone.utc).timestamp() * 1_000)
            with tb_connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT kd.key, t.ts, t.dbl_v, t.long_v, t.str_v, t.bool_v
                    FROM ts_kv t
                    JOIN key_dictionary kd ON kd.key_id = t.key
                    WHERE t.entity_id = %s
                      AND t.ts BETWEEN %s AND %s
                      AND (kd.key LIKE 'data_%%' OR kd.key IN ('f_cnt', 'f_port'))
                    ORDER BY t.ts, kd.key
                    """,
                    (source["id"], observed_ms - 10_000, observed_ms + 10_000),
                )
                rows = list(cursor)
            grouped: dict[int, dict[str, object]] = {}
            for key, timestamp_ms, *columns in rows:
                value = source_value_from_columns(columns)
                if value is not None:
                    grouped.setdefault(timestamp_ms, {})[key] = value.value
            candidates = [
                (timestamp_ms, values)
                for timestamp_ms, values in grouped.items()
                for counter in [values.get("f_cnt")]
                if isinstance(counter, (str, int, float))
                and int(float(counter)) == frame_counter
            ]
            if not candidates:
                outcomes["no_thingsboard_frame_match"] += 1
                unmatched_rows.append(
                    {
                        "reason": "no_thingsboard_frame_match",
                        "dev_eui": dev_eui.strip(),
                        "device_name": device_name,
                        "frame_counter": frame_counter,
                        "influx_observed_at": observed_at.isoformat(),
                        "influx_f_port": f_port,
                        "raw_hex_present": raw_hex is not None,
                    }
                )
                continue
            if len(candidates) != 1:
                outcomes["ambiguous_thingsboard_frame_match"] += 1
                unmatched_rows.append(
                    {
                        "reason": "ambiguous_thingsboard_frame_match",
                        "dev_eui": dev_eui.strip(),
                        "device_name": device_name,
                        "frame_counter": frame_counter,
                        "influx_observed_at": observed_at.isoformat(),
                        "influx_f_port": f_port,
                        "raw_hex_present": raw_hex is not None,
                    }
                )
                continue
            timestamp_ms, values = candidates[0]
            decoded = {
                key.removeprefix("data_"): value
                for key, value in values.items()
                if key.startswith("data_")
            }
            outcome = "matched_with_decoded_payload" if decoded else "matched_without_payload"
            outcomes[outcome] += 1
            matched_rows.append(
                {
                    "dev_eui": dev_eui.strip(),
                    "device_name": device_name,
                    "frame_counter": frame_counter,
                    "influx_observed_at": observed_at.isoformat(),
                    "thingsboard_observed_at_ms": timestamp_ms,
                    "delta_ms": timestamp_ms - observed_ms,
                    "influx_f_port": f_port,
                    "thingsboard_f_port": values.get("f_port"),
                    "raw_hex_present": raw_hex is not None,
                    "decoded": decoded,
                }
            )
        print(
            json.dumps(
                {
                    "empty_uplink_count": len(empty_uplinks),
                    "outcomes": dict(sorted(outcomes.items())),
                    "matched_rows": matched_rows,
                    "unmatched_rows": unmatched_rows,
                },
                indent=2,
                sort_keys=True,
            )
        )
    finally:
        tb_connection.close()
        map_connection.close()


if __name__ == "__main__":
    main()

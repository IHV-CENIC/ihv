#!/usr/bin/env python3
"""Store bounded SE01 history candidates separately from canonical telemetry."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from typing import Any

from common.io.json_helpers import load_json_object, write_json
from common.values.time_helpers import parse_rfc3339_ns
from sensors.chirpstack.dragino_replay_sinks import (
    CANDIDATE_KEY,
    CANDIDATE_MEASUREMENT,
    CANONICAL_KEYS,
    CONFLICT_WINDOW_MS,
    SinkDecision,
    candidate_slot_ms,
    decide_candidate,
    influx_line,
    thingsboard_batch,
)
from sensors.chirpstack.dragino_se01_replay_plan import RecoveredObservation, plan_se01_replay
from sensors.chirpstack.plan_se01_history_replay import load_archive_csv
from sensors.influxdb.fleet_backfill_influx import DEFAULT_BUCKET, DEFAULT_ORG
from sensors.influxdb.query_transport import stream_flux_csv_rows
from sensors.influxdb.sensor_notebook import DEFAULT_URL
from sensors.influxdb.write_transport import write_bucket_lines
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import device_name, load_device_snapshot
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_window_reads import (
    fetch_complete_timeseries_rows,
)
from sensors.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession


@dataclass(frozen=True)
class InfluxSettings:
    """One Influx endpoint and its separate read and optional write credentials."""

    url: str
    read_token: str
    write_token: str | None
    org: str
    bucket: str


def _utc(ms: int) -> str:
    seconds, remainder_ms = divmod(ms, 1_000)
    value = datetime.fromtimestamp(seconds, tz=UTC) + timedelta(milliseconds=remainder_ms)
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _flux_rows(settings: InfluxSettings, query: str) -> list[dict[str, str]]:
    return list(
        stream_flux_csv_rows(
            settings.url, settings.read_token, settings.org, query, timeout=30
        )
    )


def _influx_measurement_rows(
    item: RecoveredObservation,
    settings: InfluxSettings,
    *,
    start: int,
    end: int,
    measurements: Sequence[str],
    field: str,
) -> dict[str, list[tuple[int, object]]]:
    """Read every series row for one exact measurement set and time window."""

    measurement_test = " or ".join(
        f"r._measurement == {json.dumps(name)}" for name in measurements
    )
    query = f"""from(bucket: {json.dumps(settings.bucket)})
  |> range(start: {_utc(start)}, stop: {_utc(end + 1)})
  |> filter(fn: (r) => r.device_name == {json.dumps(item.device_name)})
  |> filter(fn: (r) => {measurement_test})
  |> filter(fn: (r) => r._field == {json.dumps(field)})
  |> keep(columns: ["_time", "_measurement", "_value"])
  |> group()"""
    rows: dict[str, list[tuple[int, object]]] = {}
    for row in _flux_rows(settings, query):
        _time, timestamp_ns = parse_rfc3339_ns(row["_time"])
        if timestamp_ns % 1_000_000:
            raise ValueError("Influx history candidate has a submillisecond time")
        rows.setdefault(row["_measurement"], []).append(
            (timestamp_ns // 1_000_000, row["_value"])
        )
    return rows


def _influx_candidate_rows(
    item: RecoveredObservation, settings: InfluxSettings
) -> list[tuple[int, object]]:
    slot = candidate_slot_ms(item)
    return _influx_measurement_rows(
        item,
        settings,
        start=slot,
        end=slot,
        measurements=[CANDIDATE_MEASUREMENT],
        field="record",
    ).get(CANDIDATE_MEASUREMENT, [])


def _influx_canonical_rows(
    item: RecoveredObservation, settings: InfluxSettings
) -> dict[str, list[tuple[int, object]]]:
    rows = _influx_measurement_rows(
        item,
        settings,
        start=item.estimated_timestamp_ms - CONFLICT_WINDOW_MS,
        end=item.estimated_timestamp_ms + CONFLICT_WINDOW_MS,
        measurements=[f"device_frmpayload_{key}" for key in CANONICAL_KEYS],
        field="value",
    )
    return {
        measurement.removeprefix("device_frmpayload_"): values
        for measurement, values in rows.items()
    }


def _influx_identity(device: str, settings: InfluxSettings) -> tuple[str, str]:
    query = f"""from(bucket: {json.dumps(settings.bucket)})
  |> range(start: -30d)
  |> filter(fn: (r) => r.device_name == {json.dumps(device)})
  |> filter(fn: (r) => r._measurement == "device_frmpayload_data_water_SOIL")
  |> last()
  |> keep(columns: ["application_name", "dev_eui"])
  |> group()"""
    identities = {
        (row.get("application_name", ""), row.get("dev_eui", ""))
        for row in _flux_rows(settings, query)
    }
    if len(identities) != 1 or not all(next(iter(identities))):
        raise ValueError(f"Expected one live Influx identity for {device}")
    return next(iter(identities))


def _load_verified_plan(
    source: Path, plan_path: Path
) -> tuple[list[RecoveredObservation], str]:
    report = load_json_object(plan_path)
    digest = sha256(source.read_bytes()).hexdigest()
    if report.get("source_sha256") != digest or report.get("schema_version") != 1:
        raise ValueError("Archive digest or replay plan version changed")
    generated = plan_se01_replay(load_archive_csv(source))
    if report.get("candidates") != [asdict(item) for item in generated.candidates]:
        raise ValueError("Replay plan differs from archive-derived candidates")
    if report.get("candidate_count") != len(generated.candidates):
        raise ValueError("Replay plan candidate count differs")
    slots = [(item.device_name, candidate_slot_ms(item)) for item in generated.candidates]
    if len(slots) != len(set(slots)):
        raise ValueError("Two SE01 candidates share one store slot")
    return list(generated.candidates), digest


def _tb_device_ids(
    config: Path, devices: set[str]
) -> tuple[ThingsBoardSession, dict[str, str]]:
    snapshot = load_device_snapshot(config, page_size=100)
    ids: dict[str, str] = {}
    for name in devices:
        matches = [item for item in snapshot.device_infos if device_name(item) == name]
        if len(matches) != 1:
            raise ValueError(f"Expected one ThingsBoard device named {name}")
        entity_id = entity_id_from_item(matches[0])
        if entity_id is None:
            raise ValueError(f"ThingsBoard device {name} has no ID")
        ids[name] = entity_id
    return snapshot.session, ids


def _tb_window_rows(
    session: ThingsBoardSession,
    device_id: str,
    *,
    start: int,
    end: int,
    keys: Sequence[str],
) -> dict[str, list[tuple[int, object]]]:
    payload = fetch_complete_timeseries_rows(
        session, device_id=device_id, keys=keys, start_ts=start, end_ts=end, limit=500
    )
    return {
        key: [(row["ts"], row["value"]) for row in values] for key, values in payload.items()
    }


def _tb_candidate_rows(
    session: ThingsBoardSession, device_id: str, item: RecoveredObservation
) -> list[tuple[int, object]]:
    slot = candidate_slot_ms(item)
    return _tb_window_rows(session, device_id, start=slot, end=slot, keys=[CANDIDATE_KEY]).get(
        CANDIDATE_KEY, []
    )


def _tb_canonical_rows(
    session: ThingsBoardSession, device_id: str, item: RecoveredObservation
) -> dict[str, list[tuple[int, object]]]:
    return _tb_window_rows(
        session,
        device_id,
        start=item.estimated_timestamp_ms - CONFLICT_WINDOW_MS,
        end=item.estimated_timestamp_ms + CONFLICT_WINDOW_MS,
        keys=CANONICAL_KEYS,
    )


def _decision(
    item: RecoveredObservation,
    session: ThingsBoardSession,
    device_id: str,
    settings: InfluxSettings,
) -> tuple[SinkDecision, SinkDecision]:
    tb_candidate = _tb_candidate_rows(session, device_id, item)
    tb_canonical = _tb_canonical_rows(session, device_id, item)
    influx_candidate = _influx_candidate_rows(item, settings)
    influx_canonical = _influx_canonical_rows(item, settings)
    return (
        decide_candidate(item, tb_candidate, canonical_rows=tb_canonical),
        decide_candidate(item, influx_candidate, canonical_rows=influx_canonical),
    )


def reconcile(
    *,
    source: Path,
    plan_path: Path,
    thingsboard_config: Path,
    influx: InfluxSettings,
    apply: bool,
) -> dict[str, Any]:
    """Preflight both stores, then store and read back noncanonical candidates."""

    items, digest = _load_verified_plan(source, plan_path)
    session, device_ids = _tb_device_ids(
        thingsboard_config, {item.device_name for item in items}
    )
    identities = {name: _influx_identity(name, influx) for name in device_ids}
    decisions = [
        (item, *_decision(item, session, device_ids[item.device_name], influx))
        for item in items
    ]
    conflicts = [
        {
            "device": item.device_name,
            "source_event_id": item.source_event_id,
            "source_entry_index": item.source_entry_index,
            "thingsboard": asdict(tb),
            "influx": asdict(influx_decision),
        }
        for item, tb, influx_decision in decisions
        if tb.state == "conflict" or influx_decision.state == "conflict"
    ]
    report: dict[str, Any] = {
        "source_sha256": digest,
        "candidates": len(items),
        "mode": "quarantined_history_candidates",
        "canonical_writes": 0,
        "apply": apply,
        "conflicts": conflicts,
        "thingsboard_missing": sum(tb.state == "write" for _, tb, _ in decisions),
        "influx_missing": sum(
            influx_decision.state == "write" for _, _, influx_decision in decisions
        ),
        "thingsboard_written": 0,
        "influx_written": 0,
        "verified": 0,
    }
    if conflicts or not apply:
        return report
    if not influx.write_token:
        raise ValueError("INFLUXDB_TOKEN is required for --apply")
    for item, _tb, _influx in decisions:
        tb, influx_decision = _decision(item, session, device_ids[item.device_name], influx)
        if tb.state == "conflict" or influx_decision.state == "conflict":
            raise ValueError(
                f"Sink changed during SE01 candidate write: {item.source_event_id}"
            )
        if tb.state == "write":
            _retries, failure = write_batch_with_retries(
                session,
                path=f"/api/plugins/telemetry/DEVICE/{device_ids[item.device_name]}/timeseries/ANY",
                batch=thingsboard_batch(item),
                max_attempts=3,
                retry_delay_seconds=1,
            )
            if failure:
                raise ValueError(f"ThingsBoard candidate write failed: {failure}")
            report["thingsboard_written"] += 1
        if influx_decision.state == "write":
            application_name, dev_eui = identities[item.device_name]
            line = influx_line(item, application_name=application_name, dev_eui=dev_eui)
            write_bucket_lines(
                influx.url,
                token=influx.write_token,
                org=influx.org,
                bucket=influx.bucket,
                payload=(line + "\n").encode(),
                timeout=30,
                description="SE01 noncanonical candidate write",
            )
            report["influx_written"] += 1
        checked_tb, checked_influx = _decision(
            item, session, device_ids[item.device_name], influx
        )
        if checked_tb.state != "skip" or checked_influx.state != "skip":
            raise ValueError(f"SE01 candidate readback failed: {item.source_event_id}")
        report["verified"] += 1
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive-csv", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument(
        "--thingsboard-config", type=Path, default=THINGSBOARD_CREDENTIALS_PATH
    )
    parser.add_argument("--influx-url", default=DEFAULT_URL)
    parser.add_argument("--influx-read-token-env", default="INFLUXDB_READ_TOKEN")
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        read_token = os.environ.get(args.influx_read_token_env, "")
        if not read_token.strip():
            raise ValueError(f"{args.influx_read_token_env} is required for raw history reads")
        result = reconcile(
            source=args.archive_csv,
            plan_path=args.plan,
            thingsboard_config=args.thingsboard_config,
            influx=InfluxSettings(
                args.influx_url,
                read_token,
                os.environ.get("INFLUXDB_TOKEN"),
                args.org,
                args.bucket,
            ),
            apply=args.apply,
        )
    except (OSError, ValueError) as error:
        print(f"SE01 candidate reconciliation failed: {error}", file=sys.stderr)
        return 1
    write_json(args.report, result, create_parents=True, sort_keys=True)
    print(
        f"candidates={result['candidates']} conflicts={len(result['conflicts'])} "
        f"tb_missing={result['thingsboard_missing']} "
        f"influx_missing={result['influx_missing']} verified={result['verified']}"
    )
    return 1 if result["conflicts"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

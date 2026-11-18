"""In-cluster entrypoint for cross-store sensor audits and reviewed repairs."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from typing import Any

import psycopg2
from psycopg2.extras import register_uuid

from sensors.chirpstack.classify_sensor_store_payload_mismatches import (
    classify_sensor_store_payload_mismatches,
)
from sensors.chirpstack.reconcile_postgres_payload_fields import (
    reconcile_postgres_payload_fields,
)
from sensors.chirpstack.reconcile_sensor_store_parity import (
    reconcile_sensor_store_parity,
)
from sensors.chirpstack.reconcile_thingsboard_only_frames import (
    InfluxWriteTarget,
    reconcile_thingsboard_only_frames,
)
from sensors.chirpstack.reconcile_thingsboard_payload_fields import (
    reconcile_thingsboard_payload_fields,
)
from sensors.chirpstack.sensor_store_parity import audit_sensor_store_parity
from sensors.influxdb.sensor_notebook import DEFAULT_BUCKET, DEFAULT_ORG
from ingestion.sensors.repository import SensorRepository
from common.io.file_hashes import sha256_file
from common.config.environment import comma_separated_env, required_raw_env
from k8s.runtime.incluster_runtime import require_incluster_runtime
from common.io.json_helpers import emit_json_report, load_json_object
from common.values.time_helpers import rfc3339_timestamp_ms, utc_now_iso


_DEFAULT_PARITY_REPORT = Path(
    "/workspace/sensors/chirpstack/reconciliation/sensor-store-parity.json"
)
_DEFAULT_THINGSBOARD_CONFIG = Path(
    "/var/run/secrets/ihv/thingsboard-api/thingsboard-credentials.yaml"
)
_ACTIONS = frozenset(
    {
        "audit",
        "payload-mismatch-classification",
        "postgres-only-frames",
        "postgres-payload-fields",
        "thingsboard-only-frames",
        "thingsboard-payload-fields",
    }
)


def _secret_value(name: str) -> str:
    """Read one secret from the environment, or from the file the environment names.

    The file form is what a Kubernetes secret mount provides, and it is preferred over
    putting the value in an environment variable a process listing can show.

    Args:
        name: Environment variable holding the value, or naming the file with ``_FILE``.

    Returns:
        The secret value.

    Raises:
        ValueError: If neither form is set, or the named file is empty.
    """

    value = os.getenv(name, "")
    if value:
        return value
    path = os.getenv(f"{name}_FILE", "")
    if not path:
        raise ValueError(f"{name} or {name}_FILE is required")
    value = Path(path).read_text(encoding="utf-8").strip()
    if not value:
        raise ValueError(f"{name}_FILE is empty")
    return value


def _enabled(name: str) -> bool:
    """Read one strict boolean flag, defaulting to disabled.

    Only ``true`` and ``false`` are accepted, so a misspelled flag cannot silently
    enable a mutation.

    Raises:
        ValueError: If the value is any other text.
    """

    value = os.getenv(name, "false").strip().lower()
    if value not in {"true", "false"}:
        raise ValueError(f"{name} must be true or false")
    return value == "true"


def _selected_devices() -> set[str] | None:
    """Read the optional device selection, where no selection means every device."""

    devices = set(comma_separated_env("RECONCILIATION_DEVICES"))
    return devices or None


def _selected_payload_keys() -> set[str] | None:
    """Read the optional payload-key selection, where none means every key."""

    keys = set(comma_separated_env("RECONCILIATION_PAYLOAD_KEYS"))
    return keys or None


def _required_positive_integer(name: str) -> int:
    """Read one required positive integer setting.

    Raises:
        ValueError: If the value is absent, not an integer, or not positive.
    """

    value = int(required_raw_env(name))
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _require_reviewed_apply(report_path: Path, *, apply: bool) -> None:
    """Require the mounted parity report to be the one an operator approved.

    The approved digest is configured separately from the report, so a report replaced
    after review cannot drive a mutation. A dry run needs no approval.

    Args:
        report_path: Mounted parity report.
        apply: Whether this run will mutate.

    Raises:
        ValueError: If the mounted report does not match the approved digest.
    """

    if not apply:
        return
    expected = required_raw_env("RECONCILIATION_APPROVED_REPORT_SHA256")
    actual = sha256_file(report_path)
    if expected != actual:
        raise ValueError(
            "RECONCILIATION_APPROVED_REPORT_SHA256 does not match the mounted parity report"
        )


def _connect_thingsboard() -> Any:
    """Open the ThingsBoard database connection this job reads from."""

    connection = psycopg2.connect(
        host=os.getenv(
            "TB_PG_HOST",
            "thingsboard-native-postgres-rw.nrp-thingsboard.svc.cluster.local",
        ),
        port=int(os.getenv("TB_PG_PORT", "5432")),
        dbname=os.getenv("TB_PG_DATABASE", "thingsboard"),
        user=os.getenv("TB_PG_USER", "thingsboard"),
        password=_secret_value("TB_PG_PASSWORD"),
        connect_timeout=20,
        application_name="ihv-sensor-store-reconciliation",
    )
    connection.set_session(readonly=True)
    return connection


def _connect_postgres(*, readonly: bool) -> Any:
    """Open the sensor-store connection, read-only unless the run will mutate.

    A planning run connects read-only, so a coding mistake cannot write during a run
    the operator asked to be a preview.

    Args:
        readonly: Whether to refuse writes on this connection.

    Returns:
        The open connection.
    """

    connection = psycopg2.connect(
        host=os.getenv(
            "POSTGRES_HOST",
            "map-postgis.ihv-cenic.svc.cluster.local",
        ),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "ihv-cenic"),
        user=required_raw_env("POSTGRES_USER"),
        password=_secret_value("POSTGRES_PASSWORD"),
        connect_timeout=20,
        application_name="ihv-sensor-store-reconciliation",
    )
    connection.set_session(readonly=readonly)
    return connection


def run_reconciliation_job() -> tuple[dict[str, Any], int]:
    """Run one environment-selected reconciliation action inside Kubernetes."""

    require_incluster_runtime("sensor-store reconciliation")
    action = os.getenv("RECONCILIATION_ACTION", "audit")
    if action not in _ACTIONS:
        raise ValueError(f"unsupported RECONCILIATION_ACTION: {action}")
    apply = _enabled("RECONCILIATION_APPLY")
    if apply and action in {"audit", "payload-mismatch-classification"}:
        raise ValueError(f"RECONCILIATION_APPLY is unsupported for {action}")
    parity_path = Path(os.getenv("PARITY_REPORT_PATH", str(_DEFAULT_PARITY_REPORT)))
    if action != "audit":
        _require_reviewed_apply(parity_path, apply=apply)
    parity_report = load_json_object(parity_path) if action != "audit" else None
    thingsboard_connection = _connect_thingsboard()
    postgres_connection = _connect_postgres(
        readonly=not (
            action in {"thingsboard-only-frames", "thingsboard-payload-fields"} and apply
        )
    )
    repository: SensorRepository | None = None
    try:
        if action == "audit":
            report = audit_sensor_store_parity(
                thingsboard_connection,
                postgres_connection,
                start_ms=rfc3339_timestamp_ms(
                    os.getenv("RECONCILIATION_START", "2026-01-22T00:00:00Z")
                ),
                end_ms=rfc3339_timestamp_ms(os.getenv("RECONCILIATION_END", utc_now_iso())),
                device_names=_selected_devices(),
            )
            complete = (
                report["all_counter_bearing_frames_match"]
                and report["all_decoded_payload_digests_match"]
            )
            return report, 0 if complete else 2
        if parity_report is None:
            raise AssertionError("repair action has no parity report")
        thingsboard_config = Path(
            os.getenv("THINGSBOARD_CONFIG_PATH", str(_DEFAULT_THINGSBOARD_CONFIG))
        )
        if action == "payload-mismatch-classification":
            report = classify_sensor_store_payload_mismatches(
                parity_report=parity_report,
                thingsboard_connection=thingsboard_connection,
                postgres_connection=postgres_connection,
                device_names=_selected_devices(),
            )
            return report, 0
        if action == "postgres-only-frames":
            report = reconcile_sensor_store_parity(
                parity_report=parity_report,
                postgres_connection=postgres_connection,
                thingsboard_connection=thingsboard_connection,
                thingsboard_config=thingsboard_config,
                apply=apply,
            )
            return report, 1 if report["write_failure"] else 0
        if action == "postgres-payload-fields":
            report = reconcile_postgres_payload_fields(
                parity_report=parity_report,
                thingsboard_connection=thingsboard_connection,
                postgres_connection=postgres_connection,
                thingsboard_config=thingsboard_config,
                apply=apply,
            )
            return report, 1 if report["write_failure"] else 0
        if action == "thingsboard-payload-fields":
            report = reconcile_thingsboard_payload_fields(
                parity_report=parity_report,
                thingsboard_connection=thingsboard_connection,
                postgres_connection=postgres_connection,
                device_names=_selected_devices(),
                payload_keys=_selected_payload_keys(),
                apply=apply,
                approved_plan_sha256=(
                    required_raw_env("RECONCILIATION_APPROVED_PLAN_SHA256") if apply else None
                ),
                approved_value_count=(
                    _required_positive_integer("RECONCILIATION_APPROVED_VALUE_COUNT")
                    if apply
                    else None
                ),
            )
            return report, 0
        if apply:
            register_uuid(conn_or_curs=postgres_connection)
            repository = SensorRepository(postgres_connection)
        report = reconcile_thingsboard_only_frames(
            parity_report=parity_report,
            thingsboard_connection=thingsboard_connection,
            repository=repository,
            influx=InfluxWriteTarget(
                url=os.getenv(
                    "INFLUXDB_URL",
                    "http://nrp-thingsboard-influxdb-influxdb2.nrp-thingsboard"
                    ".svc.cluster.local",
                ),
                token=(_secret_value("INFLUXDB_TOKEN") if apply else "dry-run"),
                org=os.getenv("INFLUXDB_ORG", DEFAULT_ORG),
                bucket=os.getenv("INFLUXDB_BUCKET", DEFAULT_BUCKET),
                batch_lines=int(os.getenv("INFLUXDB_BATCH_LINES", "2500")),
            ),
            apply=apply,
            device_names=_selected_devices(),
        )
        return report, 0
    finally:
        if repository is not None:
            repository.close()
        else:
            postgres_connection.close()
        thingsboard_connection.close()


def main() -> int:
    """Run the in-cluster action and emit one credential-free JSON report."""

    try:
        report, exit_code = run_reconciliation_job()
        output = Path(os.getenv("RECONCILIATION_OUTPUT", "/reports/reconciliation.json"))
        emit_json_report(report, output_path=output)
        return exit_code
    except (OSError, RuntimeError, ValueError, psycopg2.Error) as error:
        print(f"Sensor-store reconciliation Job failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["run_reconciliation_job"]

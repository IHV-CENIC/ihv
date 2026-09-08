"""Test shared UTC timestamp rendering and parsing."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import time_helpers


ROOT = Path(__file__).resolve().parents[1]


def test_utc_now_iso_uses_aware_z_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render the current aware UTC time with the repository report suffix."""

    class FixedDateTime(datetime):
        """Provide a deterministic current time for report rendering."""

        @classmethod
        def now(cls, tz: timezone | None = None) -> "FixedDateTime":
            """Return one fixed aware timestamp in the requested timezone."""

            value = cls(2026, 8, 17, 12, 34, 56, 123456, tzinfo=timezone.utc)
            return value if tz is None else value.astimezone(tz)

    monkeypatch.setattr(time_helpers, "datetime", FixedDateTime)

    assert time_helpers.utc_now_iso() == "2026-08-17T12:34:56.123456Z"
    assert time_helpers.utc_now_iso(timespec="seconds") == "2026-08-17T12:34:56Z"
    assert time_helpers.utc_now_iso_offset() == "2026-08-17T12:34:56.123456+00:00"
    assert time_helpers.utc_now_iso_offset(timespec="seconds") == "2026-08-17T12:34:56+00:00"
    assert time_helpers.utc_now_compact() == "20260817T123456Z"


def test_format_aware_rfc3339_preserves_offsets_and_rejects_naive_values() -> None:
    """Share aware formatting without changing a caller's selected timezone or precision."""

    utc = datetime(2026, 8, 17, 12, 34, 56, 123456, tzinfo=timezone.utc)
    local = utc.astimezone(timezone(-timedelta(hours=7)))

    assert time_helpers.format_aware_rfc3339(utc) == "2026-08-17T12:34:56.123456Z"
    assert (
        time_helpers.format_aware_rfc3339(local, timespec="seconds")
        == "2026-08-17T05:34:56-07:00"
    )
    with pytest.raises(ValueError, match="timestamps must include a timezone"):
        time_helpers.format_aware_rfc3339(utc.replace(tzinfo=None))


def test_format_file_mtime_utc_preserves_persisted_offset_form() -> None:
    """Keep indexed and inventoried mtimes byte-compatible with existing records."""

    assert time_helpers.format_file_mtime_utc(0) == "1970-01-01T00:00:00+00:00"
    assert time_helpers.format_file_mtime_utc(0.125) == "1970-01-01T00:00:00.125000+00:00"


def test_current_utc_report_rendering_has_one_shared_owner() -> None:
    """Keep dashboard reports and heartbeats off private current-time expressions."""

    duplicate = 'datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")'
    consumers = (
        "dashboard/influxdb/rotate_operator_read_token.py",
        "dashboard/chirpstack/local_archive/install.py",
        "dashboard/chirpstack/local_archive/watchdog.py",
        "dashboard/thingsboard/audit_public_transport_contract.py",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "utc_now_iso" in source
        assert duplicate not in source


def test_current_utc_offset_rendering_has_one_shared_owner() -> None:
    """Keep persisted cross-code timestamps on their explicit-offset time owner."""

    consumers = (
        "dashboard/chirpstack/local_archive/watchdog.py",
        "dashboard/chirpstack/local_archive/watchdog_checks.py",
        "dashboard/purpleair/atmos41_comparison.py",
        "map/ingestion/direct_odm_batch_approval.py",
        "map/ingestion/sorting_approval.py",
        "mcp/src/ihv/indexing_state.py",
        "scripts/k8s_failure_alert_state.py",
        "scripts/ihv_sorter/reporting_io.py",
        "scripts/ihv_sorter/reporting_payload.py",
        "scripts/ihv_sorter/set_date_cache.py",
        "scripts/ihv_sorter/set_reuse.py",
        "storage/scripts/local_operation_lock.py",
        "yolo/scripts/write_yolo26_cvat_provenance.py",
    )
    duplicate_expressions = (
        "datetime.now(UTC).isoformat()",
        "datetime.now(UTC).replace(microsecond=0).isoformat()",
        "datetime.now(timezone.utc).isoformat()",
        "datetime.now(tz=timezone.utc).isoformat()",
        "dt.datetime.now(dt.timezone.utc).isoformat()",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "utc_now_iso_offset" in source
        assert all(expression not in source for expression in duplicate_expressions)

    assert "def _iso_utc_now(" not in (ROOT / "mcp/src/ihv/indexing_state.py").read_text(
        encoding="utf-8"
    )
    for relative_path in (
        "map/ingestion/direct_odm_batch_approval.py",
        "map/ingestion/sorting_approval.py",
    ):
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert 'utc_now_iso_offset(timespec="seconds")' in source


def test_whole_second_utc_rendering_has_one_shared_owner() -> None:
    """Keep durable whole-second events off workflow-local datetime expressions."""

    consumers = (
        "scripts/k8s_failure_alert_audit.py",
        "scripts/send_k8s_failure_alert.py",
        "map/ingestion/direct_odm_batch_retries.py",
        "map/ingestion/dataset_contracts.py",
        "map/ingestion/note_contracts.py",
        "map/ingestion/local_catalog_dataset_writes.py",
        "map/ingestion/pipeline.py",
        "map/ingestion/catalog_audit.py",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "utc_now_iso" in source
        assert 'timespec="seconds"' in source
        assert "datetime.now(" not in source

    validation_source = (ROOT / "map/ingestion/validation.py").read_text(encoding="utf-8")
    assert "utc_timestamp" not in validation_source


def test_compact_utc_artifact_rendering_has_one_shared_owner() -> None:
    """Keep filename-safe current timestamps off workflow-local implementations."""

    consumers = (
        "scripts/persist_k8s_failure_logs.py",
        "map/ingestion/review_action_alignment.py",
        "dashboard/chirpstack/local_archive/install.py",
        "dashboard/thingsboard/backup_thingsboard_upgrade.py",
        "storage/scripts/reconcile_backup_before_upload.py",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "utc_now_compact" in source
        assert 'strftime("%Y%m%dT%H%M%SZ")' not in source


def test_parse_rfc3339_utc_normalizes_offsets() -> None:
    """Normalize UTC suffixes and non-UTC offsets to the same aware instant."""

    expected = datetime(2026, 8, 17, 12, 34, 56, tzinfo=timezone.utc)
    assert time_helpers.parse_rfc3339_utc("2026-08-17T12:34:56Z") == expected
    assert time_helpers.parse_rfc3339_utc("2026-08-17T05:34:56-07:00") == expected


def test_parse_rfc3339_ns_preserves_fraction_and_normalizes_offsets() -> None:
    """Retain all nine fractional digits while normalizing the aware datetime."""

    expected = datetime(2026, 8, 20, 6, 1, 2, 123456, tzinfo=timezone.utc)
    utc, utc_ns = time_helpers.parse_rfc3339_ns("2026-08-20T06:01:02.123456789Z")
    offset, offset_ns = time_helpers.parse_rfc3339_ns("2026-08-19T23:01:02.123456789-07:00")

    assert utc == offset == expected
    assert utc_ns == offset_ns == 1_787_205_662_123_456_789


@pytest.mark.parametrize(
    "value",
    (
        "2026-08-20T06:01:02",
        "2026-08-20 06:01:02Z",
        "2026-08-20T06:01:02.1234567890Z",
    ),
)
def test_parse_rfc3339_ns_rejects_non_contract_timestamps(value: str) -> None:
    """Reject missing zones, alternate separators, and excess precision."""

    with pytest.raises(ValueError, match="invalid RFC 3339 timestamp"):
        time_helpers.parse_rfc3339_ns(value)


def test_parse_rfc3339_utc_preserves_current_naive_conversion_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep naive ISO parsing delegated to datetime's local-time conversion policy."""

    class LocalDateTime(datetime):
        """Simulate a fixed local offset for naive timestamp normalization."""

        def astimezone(self, tz: timezone | None = None) -> datetime:
            """Treat naive values as a fixed UTC-minus-seven local time."""

            if self.tzinfo is None:
                localized = self.replace(tzinfo=timezone(-timedelta(hours=7)))
                return datetime.astimezone(localized, tz)
            return datetime.astimezone(self, tz)

    monkeypatch.setattr(time_helpers, "datetime", LocalDateTime)

    assert time_helpers.parse_rfc3339_utc("2026-08-17T05:34:56") == datetime(
        2026,
        8,
        17,
        12,
        34,
        56,
        tzinfo=timezone.utc,
    )


def test_parse_aware_rfc3339_utc_requires_timezone_and_normalizes_offsets() -> None:
    """Provide strict aware-UTC parsing for operational time windows."""

    expected = datetime(2026, 8, 17, 12, 34, 56, tzinfo=timezone.utc)
    assert time_helpers.parse_aware_rfc3339_utc("2026-08-17T05:34:56-07:00") == expected
    with pytest.raises(ValueError, match="timestamps must include a timezone"):
        time_helpers.parse_aware_rfc3339_utc("2026-08-17T12:34:56")


def test_rfc3339_timestamp_ms_normalizes_offsets() -> None:
    """Return the same whole-millisecond epoch for equivalent RFC3339 values."""

    expected = 1_776_083_696_123
    assert time_helpers.rfc3339_timestamp_ms("2026-04-13T12:34:56.123456Z") == expected
    assert time_helpers.rfc3339_timestamp_ms("2026-04-13T05:34:56.123456-07:00") == expected


def test_rfc3339_timestamp_ms_requires_timezone() -> None:
    """Reject a local-time interpretation at strict millisecond boundaries."""

    with pytest.raises(ValueError, match="timestamps must include a timezone"):
        time_helpers.rfc3339_timestamp_ms("2026-04-13T12:34:56.123456")


def test_format_unix_timestamp_ms_preserves_requested_report_precision() -> None:
    """Render shared millisecond boundaries without changing legacy auto precision."""

    timestamp_ms = 1_776_083_696_123

    assert time_helpers.format_unix_timestamp_ms(timestamp_ms) == "2026-04-13T12:34:56.123Z"
    assert (
        time_helpers.format_unix_timestamp_ms(timestamp_ms, timespec="auto")
        == "2026-04-13T12:34:56.123000Z"
    )
    assert (
        time_helpers.format_unix_timestamp_ms(timestamp_ms + 0.75, timespec="seconds")
        == "2026-04-13T12:34:56Z"
    )


def test_unix_millisecond_rendering_has_one_shared_owner() -> None:
    """Keep report and query boundaries off workflow-local datetime conversion."""

    consumers = (
        "dashboard/chirpstack/em300_di_audit_thingsboard.py",
        "dashboard/purpleair/verify_historical.py",
        "dashboard/chirpstack/sensor_store_frame_identity.py",
        "dashboard/chirpstack/sensor_store_parity.py",
        "dashboard/chirpstack/history_recovery.py",
        "dashboard/influxdb/dragino_numeric_materialization.py",
        "dashboard/influxdb/fleet_backfill_influx.py",
        "dashboard/influxdb/fleet_backfill_reporting.py",
        "dashboard/influxdb/fleet_backfill_source_planning.py",
        "GIS/scripts/ugcs_route_summary_values.py",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "format_unix_timestamp_ms" in source
        assert "datetime.fromtimestamp" not in source

    history_source = (ROOT / "dashboard/chirpstack/history_recovery.py").read_text(
        encoding="utf-8"
    )
    assert 'timespec="auto"' in history_source
    assert "def format_utc_timestamp_ms(" in history_source
    frame_source = (ROOT / "dashboard/chirpstack/sensor_store_frame_identity.py").read_text(
        encoding="utf-8"
    )
    assert "def format_frame_timestamp(" not in frame_source
    planning_source = (ROOT / "dashboard/influxdb/fleet_backfill_planning.py").read_text(
        encoding="utf-8"
    )
    assert "def flux_timestamp(" not in planning_source


def test_aware_rfc3339_rendering_has_one_shared_owner() -> None:
    """Keep packaged reports and query windows off repeated aware-datetime rendering."""

    consumers = (
        "dashboard/chirpstack/milesight_reliability_rollout.py",
        "dashboard/chirpstack/audit_em500_history_integrity.py",
        "dashboard/chirpstack/verify_em500_local_history.py",
        "dashboard/chirpstack/em500_rf_extension_audit.py",
        "dashboard/chirpstack/audit_em500_rf.py",
        "dashboard/chirpstack/em500_rf_window_analysis.py",
        "dashboard/influxdb/replay_primary_device_window.py",
        "dashboard/chirpstack/local_archive/cutover.py",
        "dashboard/chirpstack/audit_em500_dr2_extension.py",
        "dashboard/chirpstack/probe_em500_status.py",
        "dashboard/chirpstack/local_archive/delivery_contracts.py",
        "map/sensor_ingestion/event_records.py",
        "map/sensor_ingestion/backfill_influx.py",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "format_aware_rfc3339" in source
        assert '.replace("+00:00", "Z")' not in source

    backfill_source = (ROOT / "map/sensor_ingestion/backfill_influx.py").read_text(
        encoding="utf-8"
    )
    assert "def _rfc3339(" not in backfill_source


def test_timezone_qualified_runtime_parsing_has_one_shared_owner() -> None:
    """Keep packaged evidence readers on the strict shared RFC 3339 parser."""

    consumers = (
        "dashboard/purpleair/telemetry_values.py",
        "dashboard/influxdb/dragino_numeric_mutation.py",
        "dashboard/chirpstack/device_event_capture.py",
        "dashboard/chirpstack/em500_rf_extension_audit.py",
        "dashboard/chirpstack/local_archive/watchdog.py",
        "dashboard/chirpstack/local_archive/cutover.py",
        "dashboard/chirpstack/local_archive/nextcloud_temp_audit.py",
        "dashboard/chirpstack/em300_di_audit_contract.py",
    )
    for relative_path in consumers:
        source = (ROOT / relative_path).read_text(encoding="utf-8")
        assert "parse_aware_rfc3339_utc" in source
        assert "datetime.fromisoformat" not in source

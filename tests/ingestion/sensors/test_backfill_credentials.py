"""Raw ingestion backfills require configured credentials with no public fallback."""

import sys

import psycopg2
import pytest

from common.postgres.runtime import PostgresSettings
from ingestion.sensors import backfill_influx, merge_backfill_reports
from ingestion.sensors.backfill_influx import _required_influx_token

_JOB_SETTINGS = PostgresSettings(
    host="writer.example.internal",
    port=6543,
    database="sensor-history",
    user="sensor-writer",
    password="test-password",
)


def _set_job_environment(monkeypatch):
    """Set the ``POSTGRES_*`` variables as the backfill Job sets them."""
    monkeypatch.setenv("POSTGRES_HOST", _JOB_SETTINGS.host)
    monkeypatch.setenv("POSTGRES_PORT", str(_JOB_SETTINGS.port))
    monkeypatch.setenv("POSTGRES_DB", _JOB_SETTINGS.database)
    monkeypatch.setenv("POSTGRES_USER", _JOB_SETTINGS.user)
    monkeypatch.setenv("POSTGRES_PASSWORD", _JOB_SETTINGS.password)


def test_history_backfill_refuses_a_missing_read_token(monkeypatch):
    """Refuse a history backfill when its read token is missing or blank."""
    monkeypatch.delenv("IHV_BACKFILL_TEST_TOKEN", raising=False)
    with pytest.raises(ValueError, match="required for authenticated history backfill"):
        _required_influx_token("IHV_BACKFILL_TEST_TOKEN")
    monkeypatch.setenv("IHV_BACKFILL_TEST_TOKEN", "  ")
    with pytest.raises(ValueError, match="required"):
        _required_influx_token("IHV_BACKFILL_TEST_TOKEN")


def test_history_backfill_uses_only_the_selected_operator_credential(monkeypatch):
    """Read only the selected token variable, not the shared ``INFLUXDB_TOKEN``."""
    monkeypatch.setenv("INFLUXDB_TOKEN", "different-private-test-token")
    monkeypatch.setenv("IHV_BACKFILL_TEST_TOKEN", "operator-test-token")
    assert _required_influx_token("IHV_BACKFILL_TEST_TOKEN") == "operator-test-token"


def test_se01_reconciliation_has_no_implicit_writer_or_public_read_fallback(
    monkeypatch, tmp_path, capsys
):
    """Require ``INFLUXDB_READ_TOKEN`` before network access and never use the writer token."""
    import sys
    from sensors.replay.se01 import reconcile_history as history

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "reconcile",
            "--archive-csv",
            "missing.csv",
            "--plan",
            "missing.json",
            "--report",
            str(tmp_path / "report.json"),
        ],
    )
    monkeypatch.delenv("INFLUXDB_READ_TOKEN", raising=False)
    monkeypatch.setenv("INFLUXDB_TOKEN", "writer-test-token")
    monkeypatch.setattr(
        history, "reconcile", lambda **kwargs: pytest.fail("must reject before network access")
    )
    assert history.main() == 1
    assert "INFLUXDB_READ_TOKEN is required" in capsys.readouterr().err


def test_applied_backfill_connects_with_the_job_environment(monkeypatch):
    """Open the destination that the Job environment names, not an option default."""
    _set_job_environment(monkeypatch)
    opened = []

    class _Repository:
        def check_schema(self):
            """Accept the schema."""

    def from_settings(settings, **timeouts):
        opened.append((settings, timeouts))
        return _Repository()

    monkeypatch.setattr(backfill_influx.SensorRepository, "from_settings", from_settings)

    backfill_influx._open_repository()

    assert opened == [
        (
            _JOB_SETTINGS,
            {
                "connect_timeout_seconds": 5,
                "statement_timeout_ms": 10_000,
                "lock_timeout_ms": 5_000,
            },
        )
    ]


def test_report_merge_connects_with_the_job_environment(monkeypatch, tmp_path, capsys):
    """Reread the database that the Job environment names before the merged report goes out."""
    _set_job_environment(monkeypatch)
    opened = []

    def from_settings(settings):
        opened.append(settings)
        raise psycopg2.OperationalError("test stop")

    merge = merge_backfill_reports
    monkeypatch.setattr(merge, "require_incluster_runtime", lambda _name: None)
    monkeypatch.setattr(
        merge.backfill_reports,
        "merge_report_parts",
        lambda _parts: {
            "window_start": "2026-01-22T00:00:00Z",
            "window_end": "2026-01-23T00:00:00Z",
        },
    )
    monkeypatch.setattr(merge.SensorRepository, "from_settings", from_settings)
    part = tmp_path / "part.json"
    part.write_text("{}", encoding="utf-8")
    output = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["merge", str(part), "--output", str(output)])

    assert merge.main() == 1
    assert opened == [_JOB_SETTINGS]
    assert "test stop" in capsys.readouterr().err
    assert not output.exists()

"""Raw ingestion backfills require configured credentials with no public fallback."""

import pytest

from ingestion.sensors.backfill_influx import _required_influx_token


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
    from sensors.chirpstack import reconcile_dragino_se01_history as history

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

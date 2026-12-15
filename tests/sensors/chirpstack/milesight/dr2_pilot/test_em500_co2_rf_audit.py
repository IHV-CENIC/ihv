"""Protect the EM500-CO2 RF-loss window and DR2 extension audit contracts."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path

import pytest

from sensors.chirpstack.milesight.dr2_pilot import audit_em500_dr2_extension
from sensors.chirpstack.milesight.dr2_pilot import audit_em500_rf
from sensors.chirpstack.milesight.dr2_pilot import em500_dr2_uplink_evidence
from sensors.chirpstack.milesight.dr2_pilot import em500_rf_extension_audit
from sensors.chirpstack.milesight.dr2_pilot import em500_rf_window_analysis
from sensors.chirpstack import retained_uplinks
from sensors.chirpstack.milesight.reliability_policy import TARGETS


def test_frame_counter_audit_counts_only_skipped_counters() -> None:
    """Treat a counter jump as loss without inventing edge-window observations."""

    report = em500_rf_window_analysis.analyze_frame_counters(
        [
            {"ts": 1_000, "value": "10"},
            {"ts": 2_000, "value": "11"},
            {"ts": 5_000, "value": "14"},
        ]
    )

    assert report["received_uplinks"] == 3
    assert report["counter_span_uplinks"] == 5
    assert report["missing_uplinks"] == 2
    assert report["loss_rate"] == pytest.approx(0.4)
    assert report["gaps"][0]["previous_f_cnt"] == 11
    assert report["gaps"][0]["current_f_cnt"] == 14


def test_frame_counter_audit_rejects_resets_or_duplicates() -> None:
    """Do not report a loss rate across a reset or duplicate counter."""

    with pytest.raises(ValueError, match="monotonically"):
        em500_rf_window_analysis.analyze_frame_counters(
            [{"ts": 1_000, "value": "10"}, {"ts": 2_000, "value": "10"}]
        )


def test_dr2_extension_audit_correlates_chirpstack_and_thingsboard() -> None:
    """Use one exact frame and timestamp as the independent 24-hour window boundary."""

    target = next(item for item in TARGETS if item.name.endswith("-6"))
    event = {
        "time": "2026-08-05T18:42:35.100000Z",
        "fCnt": 4037,
        "dr": 2,
        "deviceInfo": {
            "deviceName": target.name,
            "devEui": target.dev_eui,
            "deviceProfileId": "pilot-profile",
        },
        "rxInfo": [{"gatewayId": "gateway-1", "rssi": -112, "snr": -2.5}],
    }
    timestamp_ms = 1_785_955_355_200
    rows = {
        "f_cnt": [{"ts": timestamp_ms, "value": 4037}],
        "dr": [{"ts": timestamp_ms, "value": 2}],
        "rssi": [{"ts": timestamp_ms, "value": -112}],
        "snr": [{"ts": timestamp_ms, "value": -2.5}],
    }

    report = em500_dr2_uplink_evidence.correlate_uplink(
        target=target,
        event=event,
        rows=rows,
        pilot_profile_id="pilot-profile",
        not_before=datetime.fromisoformat("2026-08-05T18:39:49+00:00"),
    )

    assert report["confirmed"] is True
    assert report["dr2_uplink"]["f_cnt"] == 4037
    assert report["evaluation_window"] == {
        "start": "2026-08-05T18:42:35.200000Z",
        "evaluate_after": "2026-08-06T18:42:35.200000Z",
    }

    event["dr"] = 3
    assert (
        em500_dr2_uplink_evidence.correlate_uplink(
            target=target,
            event=event,
            rows=rows,
            pilot_profile_id="pilot-profile",
            not_before=datetime.fromisoformat("2026-08-05T18:39:49+00:00"),
        )["confirmed"]
        is False
    )


def test_dr2_runtime_command_delegates_uplink_evidence_ownership() -> None:
    """Keep retained-event selection and correlation out of fleet orchestration."""

    source = Path(audit_em500_dr2_extension.__file__).read_text(encoding="utf-8")
    evidence_source = Path(em500_dr2_uplink_evidence.__file__).read_text(encoding="utf-8")

    assert audit_em500_dr2_extension.__all__ == ["audit_extension", "main"]
    assert em500_dr2_uplink_evidence.__all__ == ["RF_KEYS", "correlate_uplink"]
    assert retained_uplinks.__all__ == ["latest_retained_uplink"]
    for moved_definition in (
        "def parse_timestamp(",
        "def latest_uplink_after(",
        "def _matching_row(",
        "def correlate_uplink(",
    ):
        assert moved_definition not in source
    assert "def latest_uplink_after(" not in evidence_source
    assert "latest_retained_uplink(" in source
    assert 'ordering="datetime"' in source
    assert "ChirpStack retained no post-assignment uplink" in source
    assert "em500_dr2_uplink_evidence.correlate_uplink(" in source


def test_extension_rf_audit_requires_two_confirmed_device_boundaries(tmp_path: Path) -> None:
    """Load independent unit 6 and 8 windows only from complete runtime proof."""

    proof = tmp_path / "extension.json"
    proof.write_text(
        json.dumps(
            {
                "result": "both-dr2-uplinks-confirmed",
                "devices": [
                    {
                        "device": {"name": "EM500-CO2-915M-6"},
                        "confirmed": True,
                        "evaluation_window": {"start": "2026-08-05T18:42:37.205Z"},
                    },
                    {
                        "device": {"name": "EM500-CO2-915M-8"},
                        "confirmed": True,
                        "evaluation_window": {"start": "2026-08-05T18:50:04.183Z"},
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    assert em500_rf_extension_audit.extension_pilot_starts(proof) == {
        "EM500-CO2-915M-6": datetime.fromisoformat("2026-08-05T18:42:37.205+00:00"),
        "EM500-CO2-915M-8": datetime.fromisoformat("2026-08-05T18:50:04.183+00:00"),
    }

    payload = json.loads(proof.read_text(encoding="utf-8"))
    payload["devices"][1]["confirmed"] = False
    proof.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="missing a confirmed target"):
        em500_rf_extension_audit.extension_pilot_starts(proof)


def test_rf_audit_command_delegates_window_and_extension_ownership() -> None:
    """Keep shared analysis and extension policy out of the command owner."""

    source = Path(audit_em500_rf.__file__).read_text(encoding="utf-8")

    assert audit_em500_rf.__all__ == ["PILOT_STARTED_AT", "audit_rf", "main"]
    for moved_definition in (
        "def analyze_frame_counters(",
        "def _radio_summary(",
        "def collect_rf_window(",
        "def extension_pilot_starts(",
        "def audit_extension_rf(",
    ):
        assert moved_definition not in source
    assert "em500_rf_window_analysis.collect_rf_window(" in source
    assert "em500_rf_extension_audit.audit_extension_rf(" in source

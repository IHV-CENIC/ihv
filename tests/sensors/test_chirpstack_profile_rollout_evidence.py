"""Retained isolated-profile rollout and rollback evidence for Milesight devices."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sensors.chirpstack.em300_di_audit_contract import DEVICE_NAME, DEV_EUI
from sensors.chirpstack.milesight_profile_contracts import MilesightProfileContract
from sensors.chirpstack.sync_em300_di_profile import PROFILE_CONTRACT as EM300_CONTRACT
from sensors.chirpstack.sync_em500_pp_profile import PROFILE_CONTRACT as EM500_CONTRACT
from tests.support.chirpstack_reconciliation_test_support import assert_no_nested_keys


@pytest.mark.parametrize(
    ("evidence_stem", "contract", "assigned_devices"),
    [
        pytest.param(
            "em300-di",
            EM300_CONTRACT,
            [
                {
                    "application_name": EM300_CONTRACT.application_name,
                    "device_name": DEVICE_NAME,
                    "dev_eui": DEV_EUI,
                }
            ],
            id="em300-di",
        ),
        pytest.param(
            "em500-pp",
            EM500_CONTRACT,
            EM500_CONTRACT.expected_assignment(),
            id="em500-pp",
        ),
    ],
)
def test_live_rollout_preserves_exact_isolated_profile_evidence(
    evidence_stem: str,
    contract: MilesightProfileContract,
    assigned_devices: list[dict[str, str]],
) -> None:
    """Keep each reviewed live mutation and rollback boundary durable."""

    evidence_root = Path("tests/fixtures/operational_evidence/sensors/chirpstack/evidence")
    report = json.loads(
        (evidence_root / f"{evidence_stem}-profile-rollout.json").read_text(encoding="utf-8")
    )
    snapshot = json.loads(
        (evidence_root / f"{evidence_stem}-profile-before.json").read_text(encoding="utf-8")
    )

    assert report["operation"] == contract.operation
    assert report["apply"] is True
    assert report["updated"] is True
    assert report["downlink_queue_count"] == 0
    assert report["assigned_devices"] == assigned_devices
    assert report["tenant"] == {
        "id": "68523723-483d-484e-a36b-8ae3ddc3fcd3",
        "name": "Iron Horse Vineyards",
    }
    assert report["official_source"]["sha256"] == contract.decoder_sha256
    assert report["profile"]["uplink_interval_before_seconds"] == 3600
    assert report["profile"]["uplink_interval_after_seconds"] == 600
    assert snapshot["device_profile"]["id"] == report["profile"]["id"]
    assert snapshot["device_profile"]["uplink_interval"] == 3600

    assert_no_nested_keys(report, {"token", "app_key", "nwk_key"})
    assert_no_nested_keys(snapshot, {"token", "app_key", "nwk_key"})

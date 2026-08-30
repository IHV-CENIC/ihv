"""Tests for shared guarded Milesight profile synchronization ownership."""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType
from typing import Any

from chirpstack_api.api import device_profile_pb2
import pytest

from dashboard.chirpstack import (
    sync_em300_di_profile,
    sync_em500_pp_profile,
)
from dashboard.chirpstack.milesight_profile_contracts import (
    DecoderValidator,
    MilesightProfileContract,
)
from dashboard.chirpstack.milesight_profile_decoder import (
    execute_decoder,
    execute_decoder_samples,
    load_pinned_decoder,
)
from dashboard.chirpstack.milesight_profile_sync import prepare_profile


LEGACY_SCRIPT = "function decodeUplink(input) { return {data: {}}; }\n"
PROFILE_CASES = (
    (
        sync_em300_di_profile.PROFILE_CONTRACT,
        sync_em300_di_profile.validate_decoder,
    ),
    (
        sync_em500_pp_profile.PROFILE_CONTRACT,
        sync_em500_pp_profile.validate_decoder,
    ),
)


def _profile_response(
    contract: MilesightProfileContract,
    script: str = LEGACY_SCRIPT,
    *,
    interval: int = 3600,
) -> device_profile_pb2.GetDeviceProfileResponse:
    """Build one complete profile response for shared transaction tests."""

    response = device_profile_pb2.GetDeviceProfileResponse()
    response.device_profile.id = f"{contract.device_label.lower()}-profile-id"
    response.device_profile.name = contract.profile_name
    response.device_profile.payload_codec_runtime = device_profile_pb2.JS
    response.device_profile.payload_codec_script = script
    response.device_profile.uplink_interval = interval
    response.created_at.FromJsonString("2026-02-21T13:00:00Z")
    response.updated_at.FromJsonString("2026-02-21T13:00:00Z")
    return response


class _FakeManager:
    """Retain complete profile updates for shared dry-run and apply tests."""

    def __init__(
        self,
        contract: MilesightProfileContract,
        *,
        script: str = LEGACY_SCRIPT,
        interval: int = 3600,
    ) -> None:
        self.contract = contract
        self.response = _profile_response(contract, script, interval=interval)
        self.updates: list[device_profile_pb2.DeviceProfile] = []
        self.queue_items = 0
        self.assignment = contract.expected_assignment()

    def profile_response(
        self,
        profile_name: str,
    ) -> device_profile_pb2.GetDeviceProfileResponse:
        """Return the mutable fake profile response."""

        assert profile_name == self.contract.profile_name
        return self.response

    def tenant_identity(self) -> dict[str, str]:
        """Return the stable tenant evidence used by both deployed profiles."""

        return {
            "id": "68523723-483d-484e-a36b-8ae3ddc3fcd3",
            "name": "Iron Horse Vineyards",
        }

    def assigned_devices(self, profile_id: str) -> list[dict[str, str]]:
        """Return the configured assignment after checking the requested profile."""

        assert profile_id == self.response.device_profile.id
        return self.assignment

    def queue_count(self, dev_eui: str) -> int:
        """Return the configured fake queue size."""

        assert dev_eui == self.contract.dev_eui
        return self.queue_items

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Persist a complete profile copy and advance its update timestamp."""

        persisted = device_profile_pb2.DeviceProfile()
        persisted.CopyFrom(profile)
        self.updates.append(persisted)
        self.response.device_profile.CopyFrom(persisted)
        self.response.updated_at.FromJsonString("2026-08-09T17:00:00Z")


class _NonPersistingManager(_FakeManager):
    """Record update attempts without changing the subsequent profile readback."""

    def update_profile(self, profile: device_profile_pb2.DeviceProfile) -> None:
        """Retain a copy while deliberately simulating failed persistence."""

        persisted = device_profile_pb2.DeviceProfile()
        persisted.CopyFrom(profile)
        self.updates.append(persisted)


@pytest.mark.parametrize(("contract", "validator"), PROFILE_CASES)
def test_dry_run_reports_codec_and_interval_drift(
    contract: MilesightProfileContract,
    validator: DecoderValidator,
) -> None:
    """Report both discrepancies without changing either live profile by default."""

    manager = _FakeManager(contract)
    report = prepare_profile(manager, contract, validate_decoder=validator, apply=False)

    assert report["operation"] == contract.operation
    assert report["official_sha256"] == contract.decoder_sha256
    assert report["tenant"]["name"] == "Iron Horse Vineyards"
    assert report["codec_already_current"] is False
    assert report["interval_already_current"] is False
    assert report["profile"]["uplink_interval_before_seconds"] == 3600
    assert report["profile"]["uplink_interval_after_seconds"] == 600
    assert report["updated"] is False
    assert manager.updates == []


@pytest.mark.parametrize(("contract", "validator"), PROFILE_CASES)
def test_apply_snapshots_then_persists_exact_contract(
    contract: MilesightProfileContract,
    validator: DecoderValidator,
    tmp_path: Path,
) -> None:
    """Preserve rollback state before synchronizing decoder and cadence metadata."""

    manager = _FakeManager(contract)
    snapshot = tmp_path / f"{contract.device_label.lower()}-before.json"
    report = prepare_profile(
        manager,
        contract,
        validate_decoder=validator,
        apply=True,
        snapshot=snapshot,
    )

    assert report["updated"] is True
    assert len(manager.updates) == 1
    assert manager.updates[0].payload_codec_script == load_pinned_decoder(contract)
    assert manager.updates[0].uplink_interval == contract.uplink_interval_seconds
    saved = json.loads(snapshot.read_text(encoding="utf-8"))
    assert saved["device_profile"]["payload_codec_script"] == LEGACY_SCRIPT
    assert saved["device_profile"]["uplink_interval"] == 3600


@pytest.mark.parametrize(("contract", "validator"), PROFILE_CASES)
def test_mutation_rejects_shared_profile_and_pending_downlink(
    contract: MilesightProfileContract,
    validator: DecoderValidator,
) -> None:
    """Keep mutations isolated and avoid changing profiles during queue work."""

    manager = _FakeManager(contract)
    manager.assignment.append(
        {
            "application_name": "other",
            "device_name": "other",
            "dev_eui": "0000000000000000",
        }
    )
    with pytest.raises(ValueError, match=f"Unexpected devices use {contract.profile_name}"):
        prepare_profile(manager, contract, validate_decoder=validator, apply=False)

    manager = _FakeManager(contract)
    manager.queue_items = 1
    with pytest.raises(
        ValueError,
        match=f"{contract.device_label} downlink queue must be empty",
    ):
        prepare_profile(manager, contract, validate_decoder=validator, apply=False)


@pytest.mark.parametrize(("contract", "_validator"), PROFILE_CASES)
def test_loader_rejects_unreviewed_decoder_content(
    contract: MilesightProfileContract,
    _validator: DecoderValidator,
    tmp_path: Path,
) -> None:
    """Reject candidate decoder content that differs from the reviewed digest."""

    candidate = tmp_path / "candidate.js"
    candidate.write_text("function decodeUplink() {}\n", encoding="utf-8")

    with pytest.raises(
        ValueError,
        match=f"Unexpected {contract.device_label} decoder SHA-256:",
    ):
        load_pinned_decoder(contract, candidate)


def test_decoder_execution_rejects_script_and_output_failures() -> None:
    """Translate JavaScript and invalid-output failures into stable value errors."""

    with pytest.raises(ValueError, match="JavaScript decode failed:"):
        execute_decoder("this is not JavaScript", b"", device_label="test")
    with pytest.raises(ValueError, match="test decoder did not return a data object"):
        execute_decoder(
            "function decodeUplink(input) { return {errors: []}; }",
            b"",
            device_label="test",
        )


def test_decoder_sample_execution_preserves_labels_and_shared_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Project labeled samples through one device and FPort execution contract."""

    calls: list[tuple[str, bytes, str, int]] = []

    def fake_execute_decoder(
        script: str,
        payload: bytes,
        *,
        device_label: str,
        f_port: int,
    ) -> dict[str, Any]:
        calls.append((script, payload, device_label, f_port))
        return {"data": {"payload": payload.hex()}}

    monkeypatch.setattr(
        "dashboard.chirpstack.milesight_profile_decoder.execute_decoder",
        fake_execute_decoder,
    )

    assert execute_decoder_samples(
        "reviewed source",
        {"first": b"\x01", "second": b"\x02"},
        device_label="EM500-PP",
        f_port=42,
    ) == {
        "first": {"payload": "01"},
        "second": {"payload": "02"},
    }
    assert calls == [
        ("reviewed source", b"\x01", "EM500-PP", 42),
        ("reviewed source", b"\x02", "EM500-PP", 42),
    ]


def test_apply_requires_new_snapshot_and_rolls_back_failed_readback(tmp_path: Path) -> None:
    """Reject unsafe snapshot state and restore the original profile after readback drift."""

    contract, validator = PROFILE_CASES[0]
    manager = _FakeManager(contract)
    with pytest.raises(ValueError, match="A snapshot path is required"):
        prepare_profile(manager, contract, validate_decoder=validator, apply=True)

    snapshot = tmp_path / "existing.json"
    snapshot.write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Refusing to overwrite existing snapshot"):
        prepare_profile(
            manager,
            contract,
            validate_decoder=validator,
            apply=True,
            snapshot=snapshot,
        )

    manager = _NonPersistingManager(contract)
    with pytest.raises(ValueError, match="decoder did not persist exactly"):
        prepare_profile(
            manager,
            contract,
            validate_decoder=validator,
            apply=True,
            snapshot=tmp_path / "rollback.json",
        )
    assert len(manager.updates) == 2
    assert manager.updates[-1].payload_codec_script == LEGACY_SCRIPT


@pytest.mark.parametrize(
    ("module", "broken_sample", "replacement", "message"),
    (
        (
            sync_em300_di_profile,
            "milesight_readme",
            {"battery": 0},
            "Milesight README sample did not decode exactly",
        ),
        (
            sync_em300_di_profile,
            "milesight_readme",
            {"battery": 92, "temperature": 30.8, "humidity": 50.5, "history": []},
            "Milesight historical sample did not decode exactly",
        ),
        (
            sync_em300_di_profile,
            "current_conversion",
            {},
            "EM300-DI conversion payload did not decode exactly",
        ),
        (
            sync_em300_di_profile,
            "reset_status",
            {},
            "EM300-DI reboot/status payload did not decode exactly",
        ),
        (
            sync_em500_pp_profile,
            "milesight_readme",
            {},
            "Milesight README sample did not decode exactly",
        ),
        (
            sync_em500_pp_profile,
            "current_pressure",
            {},
            "EM500-PP live pressure payload did not decode exactly",
        ),
        (
            sync_em500_pp_profile,
            "history",
            {},
            "EM500-PP historical sample did not decode exactly",
        ),
        (
            sync_em500_pp_profile,
            "metadata",
            {},
            "EM500-PP metadata sample did not decode exactly",
        ),
        (
            sync_em500_pp_profile,
            "reset_status",
            {},
            "EM500-PP reboot/status payload did not decode exactly",
        ),
    ),
)
def test_device_validators_reject_each_invalid_sample_contract(
    module: ModuleType,
    broken_sample: str,
    replacement: dict[str, object],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep every device-specific sample mismatch fail-closed."""

    outputs = module.validate_decoder(load_pinned_decoder(module.PROFILE_CONTRACT))
    outputs[broken_sample] = replacement
    labels_by_payload = {payload: label for label, payload in module.SAMPLE_PAYLOADS.items()}

    def fake_execute_decoder(
        _script: str,
        payload: bytes,
        **_kwargs: object,
    ) -> dict[str, object]:
        """Return the selected sample set without invoking Node again."""

        return {"data": outputs[labels_by_payload[payload]]}

    monkeypatch.setattr(module._profile_decoder, "execute_decoder", fake_execute_decoder)
    with pytest.raises(ValueError, match=message):
        module.validate_decoder("ignored")

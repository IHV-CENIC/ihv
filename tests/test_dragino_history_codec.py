"""Verify timestamped Dragino profile output against retained frame bytes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sensors.chirpstack.dragino_codec_safety import harden_dragino_codec
from sensors.chirpstack.dragino_history_codec import (
    DRAGINO_HISTORY_DEVICES,
    add_dragino_history_codec,
)
from sensors.chirpstack.history_recovery import decode_se01_history
from sensors.chirpstack.milesight_profile_decoder import execute_decoder
from sensors.chirpstack.sync_dragino_codec_safety import PROFILE_ASSIGNMENTS


_PROFILE_SNAPSHOT = Path(
    "tests/fixtures/operational_evidence/sensors/chirpstack/evidence/dragino-codec-safety-before.json"
)


def _codec(profile_name: str) -> str:
    profiles = json.loads(_PROFILE_SNAPSHOT.read_text(encoding="utf-8"))["device_profiles"]
    guarded, _changes = harden_dragino_codec(
        profile_name, profiles[profile_name]["payload_codec_script"]
    )
    codec, added = add_dragino_history_codec(profile_name, guarded)
    assert added
    assert add_dragino_history_codec(profile_name, codec) == (codec, False)
    return codec


def test_guarded_history_devices_match_configured_assignments() -> None:
    """Keep the seven replay candidates within the reviewed profile assignments."""

    assigned = {
        device_name
        for profiles in PROFILE_ASSIGNMENTS.values()
        for _application, device_name, _eui in profiles
    }
    assert len(DRAGINO_HISTORY_DEVICES) == 7
    assert DRAGINO_HISTORY_DEVICES <= assigned


def test_se01_history_uses_embedded_time_and_canonical_soil_scale() -> None:
    """Keep the source time and match normal FPort 2 conductivity units."""

    payload = bytes.fromhex("05a708600022806abb58f4")
    decoded = execute_decoder(_codec("SE01-LS"), payload, device_label="SE01", f_port=3)
    record = decode_se01_history(payload)[0]

    assert decoded["data"] == {
        "history": [
            {
                "timestamp_ms": record.timestamp_ms,
                "values": {
                    key.removeprefix("data_"): value for key, value in record.values.items()
                },
            }
        ]
    }


@pytest.mark.parametrize(
    ("profile_name", "body_hex", "expected_key"),
    [
        ("SDI-12-LS", "0d3e01f10b092d3539302e342033322e", "data_sum"),
        ("SDI-12-LS", "0d5001f10a092d3633302e31203239", "data_sum"),
        (
            "SDI-12-LS-Apogee",
            "0d5c01f11230092d302e303134342035370d384e380d0a",
            "uv_a_irradiance_w_m2",
        ),
    ],
)
def test_sdi_history_reuses_profile_measurement_keys(
    profile_name: str, body_hex: str, expected_key: str
) -> None:
    """Wrap retained normal responses with a history time and keep profile keys."""

    body = bytes.fromhex(body_hex)
    timestamp = 1_747_270_510
    payload = timestamp.to_bytes(4, "big") + bytes([len(body)]) + body
    codec = _codec(profile_name)

    normal = execute_decoder(codec, body, device_label=profile_name, f_port=2)["data"]
    history = execute_decoder(codec, payload, device_label=profile_name, f_port=3)["data"]

    assert history == {"history": [{"timestamp_ms": timestamp * 1000, "values": normal}]}
    assert expected_key in normal


def test_history_codec_rejects_truncated_entries() -> None:
    """Reject incomplete payloads before an archive could treat them as observations."""

    for profile, payload in [
        ("SE01-LS", b"\x05\xa7"),
        ("SDI-12-LS", b"\x68\x25\x3b\x6e\x10\x0d"),
    ]:
        with pytest.raises(ValueError, match="JavaScript decode failed"):
            execute_decoder(_codec(profile), payload, device_label=profile, f_port=3)


@pytest.mark.parametrize(
    ("profile_name", "entry"),
    [
        ("SE01-LS", bytes.fromhex("05a708600022806abb58f4")),
        (
            "SDI-12-LS",
            (1_747_270_510).to_bytes(4, "big")
            + bytes.fromhex("100d3e01f10b092d3539302e342033322e"),
        ),
    ],
)
def test_history_codec_preserves_every_entry(profile_name: str, entry: bytes) -> None:
    """Keep two entries and their order in one history frame."""

    decoded = execute_decoder(
        _codec(profile_name), entry + entry, device_label=profile_name, f_port=3
    )["data"]["history"]

    assert len(decoded) == 2
    assert decoded[0] == decoded[1]

"""Keep gateway-receipt MQTT durability separate from application publication."""

from __future__ import annotations

import tomllib

import pytest

from sensors.chirpstack.local_archive.config_edit import patch_gateway_backend_config


def test_gateway_backend_session_preserves_radio_and_transport_configuration() -> None:
    """Change only backend delivery policy in one region and remain idempotent."""
    source = """# Radio settings must survive the delivery repair.
[[regions]]
id="us915_0"
[regions.network]
rx1_delay=1
[regions.gateway.backend.mqtt]
server="tcp://fixture-broker:1883"
qos=0
clean_session=false
client_id=""
share_name="chirpstack"
keep_alive_interval="30s"
[regions.gateway.backend.mqtt.extra]
fixture=true
"""
    updated = patch_gateway_backend_config(
        source, client_id="ihv-gateway-us915-0", share_name="ihv-local-gateway"
    )
    expected = tomllib.loads(source)
    expected["regions"][0]["gateway"]["backend"]["mqtt"].update(
        qos=1,
        clean_session=False,
        client_id="ihv-gateway-us915-0",
        share_name="ihv-local-gateway",
    )
    assert tomllib.loads(updated) == expected
    assert updated.startswith("# Radio settings must survive")
    assert (
        patch_gateway_backend_config(
            updated, client_id="ihv-gateway-us915-0", share_name="ihv-local-gateway"
        )
        == updated
    )


@pytest.mark.parametrize("value", ["", "bad\nname", 'bad"name', "bad/name", "x" * 65])
def test_gateway_backend_rejects_unsafe_identity(value: str) -> None:
    """Reject identities that could corrupt TOML or MQTT subscription syntax."""
    with pytest.raises(ValueError, match="identity"):
        patch_gateway_backend_config(
            '[[regions]]\nid="us915_0"\n[regions.gateway.backend.mqtt]\n',
            client_id=value,
            share_name="fixture-group",
        )
    with pytest.raises(ValueError, match="identity"):
        patch_gateway_backend_config(
            '[[regions]]\nid="us915_0"\n[regions.gateway.backend.mqtt]\n',
            client_id="fixture-client",
            share_name=value,
        )


def test_gateway_backend_rejects_ambiguous_region_file() -> None:
    """Do not apply one identity to several regions."""
    with pytest.raises(ValueError, match="one region"):
        patch_gateway_backend_config(
            '[[regions]]\nid="us915_0"\n[regions.gateway.backend.mqtt]\n'
            '[[regions]]\nid="us915_1"\n[regions.gateway.backend.mqtt]\n',
            client_id="fixture-client",
            share_name="fixture-group",
        )

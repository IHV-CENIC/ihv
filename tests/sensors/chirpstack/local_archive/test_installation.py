"""Validate ChirpStack local-archive configuration edits and installation runtime."""

from __future__ import annotations

from pathlib import Path
import re
import tomllib

import pytest

from dev.tools.source_closure import unstaged_imports
from sensors.chirpstack.local_archive import (
    cutover as archive_cutover,
    install as archive_install,
    installation_config,
    installation_runtime,
)
from sensors.chirpstack.local_archive.config_edit import (
    patch_chirpstack_config,
    patch_gateway_bridge_config,
    patch_mosquitto_config,
)
from sensors.chirpstack.local_archive.installation_config import (
    CORE_GRANTS_SQL,
    InstallationPaths,
    environment_text,
    postgres_role_sql,
)
from sensors.chirpstack.local_archive.replay import ReplaySettings
from tests.support.chirpstack_local_archive_support import REPO_ROOT
from tests.support.image_pin_support import assert_pinned, from_images
from tests.support.python_pin_support import file_pins


def test_config_edits_are_idempotent_and_keep_replay_disabled_by_default() -> None:
    """Add the PostgreSQL integration and durable MQTT settings once, and leave replay off."""

    source = """
[integration]
  enabled=[
    "mqtt",
  ]

  [integration.mqtt]
    qos=0
    clean_session=true
    client_id=""
    server="tcp://mosquitto:1883/"
""".lstrip()

    patched = patch_chirpstack_config(source)

    assert patch_chirpstack_config(patched) == patched
    parsed = tomllib.loads(patched.replace("$LOCAL_ARCHIVE_POSTGRES_PASSWORD", "secret"))
    assert parsed["integration"]["enabled"] == ["mqtt", "postgresql"]
    assert parsed["integration"]["mqtt"]["qos"] == 1
    assert parsed["integration"]["mqtt"]["clean_session"] is False
    assert parsed["integration"]["postgresql"]["dsn"].endswith(
        "/chirpstack_integration?sslmode=disable"
    )
    settings = ReplaySettings.from_env(
        {
            "ARCHIVE_POSTGRES_DSN": "postgresql://archive",
            "CHIRPSTACK_CORE_POSTGRES_DSN": "postgresql://core",
        }
    )
    assert settings.enabled is False


def test_mosquitto_config_enables_one_persistent_queue_contract() -> None:
    """Turn on broker persistence and the archive bridge once, with QoS 0 messages queued."""

    source = "listener 1883\nallow_anonymous true\npersistence false\n"

    patched = patch_mosquitto_config(source)

    assert patch_mosquitto_config(patched) == patched
    assert patched.count("persistence true") == 1
    assert patched.count("persistence_location /mosquitto/data/") == 1
    assert "max_queued_messages 1000000" in patched
    assert "queue_qos0_messages true" in patched
    assert "upgrade_outgoing_qos true" in patched
    assert patched.count("connection ihv-local-archive") == 1
    assert "address mosquitto-archive:1883" in patched
    assert "topic application/+/device/+/event/up out 1" in patched
    assert "topic +/gateway/+/event/up out 1" in patched
    assert "cleansession false" in patched


def test_gateway_bridge_config_explicitly_owns_qos_and_persistent_identity() -> None:
    """Set the gateway bridge to QoS 1 and a persistent session, and bound the client ID."""

    source = """
[integration.mqtt.auth.generic]
servers=["tcp://mosquitto:1883"]
""".lstrip()

    patched = patch_gateway_bridge_config(source, client_id="ihv-gateway-udp")

    assert patch_gateway_bridge_config(patched, client_id="ihv-gateway-udp") == patched
    generic = tomllib.loads(patched)["integration"]["mqtt"]["auth"]["generic"]
    assert generic["qos"] == 1
    assert generic["clean_session"] is False
    assert generic["client_id"] == "ihv-gateway-udp"
    with pytest.raises(ValueError, match="1-23"):
        patch_gateway_bridge_config(source, client_id="x" * 24)


def test_runtime_bundle_pins_dependencies_and_hardens_both_publishers() -> None:
    """Pin the runtime dependencies and keep both publishers read-only."""

    root = REPO_ROOT / "sensors/chirpstack/local_archive"
    compose = (root / "docker-compose.local-archive.yml").read_text()
    dockerfile = (root / "Dockerfile").read_text()
    dockerignore = (root / "Dockerfile.dockerignore").read_text()
    broker_dockerfile = (root / "Dockerfile.mosquitto-archive").read_text()
    archive_broker = (root / "mosquitto-archive.conf").read_text()

    pins = file_pins("sensors/chirpstack/local_archive/requirements.txt")
    assert {"paho-mqtt", "psycopg2-binary"} <= pins.keys()
    assert all(pins.values()), pins
    assert "chirpstack-local-archive:" in compose
    assert "chirpstack-local-replay:" in compose
    assert "mosquitto-archive:" in compose
    assert "INTEGRATION__MQTT__AUTH__GENERIC__QOS" not in compose
    assert "mosquittodata:/mosquitto/data" in compose
    assert "mosquittoarchivedata:/mosquitto/data" in compose
    assert "Dockerfile.mosquitto-archive" in compose
    assert "mosquitto-archive.conf:/mosquitto/config/mosquitto.conf" not in compose
    ((broker_image, _),) = from_images(broker_dockerfile)
    assert_pinned(broker_image, "eclipse-mosquitto", "2")
    assert "COPY --chown=mosquitto:mosquitto mosquitto-archive.conf" in broker_dockerfile
    assert "persistence true" in archive_broker
    assert "queue_qos0_messages true" in archive_broker
    assert "listener 1883" in archive_broker
    assert "read_only: true" in compose
    assert "USER archiveworker" in dockerfile
    for dependency in (
        "sensors/transport/http_transport.py",
        "sensors/chirpstack/dragino_history_codec.py",
        "sensors/chirpstack/sensor_telemetry_safety.py",
        "common/config/environment.py",
        "common/io/json_helpers.py",
        "common/values/numeric_values.py",
        "common/values/time_helpers.py",
    ):
        assert dependency in dockerfile
        assert f"!{dependency}" in dockerignore


def test_archive_image_copies_every_module_that_its_code_imports() -> None:
    """Keep the archive image closed under imports, without the Mac watchdog modules."""

    dockerfile = (REPO_ROOT / "sensors/chirpstack/local_archive/Dockerfile").read_text()
    copied = [
        source
        for source in re.findall(r"^COPY (\S+) /workspace/", dockerfile, re.MULTILINE)
        if source.endswith((".py", "/"))
    ]

    assert "sensors/chirpstack/local_archive/" in copied
    assert unstaged_imports(REPO_ROOT, copied) == set()


def test_installer_uses_a_separate_database_and_leaves_replay_off() -> None:
    """Install into a separate database with least-privilege grants, and leave replay off."""

    rendered = environment_text("abc123")
    role_sql = postgres_role_sql("abc123")

    assert "postgres/chirpstack_integration?sslmode=disable" in rendered
    assert "postgres/chirpstack?sslmode=disable" in rendered
    assert "ARCHIVE_REPLAY_ENABLED=false" in rendered
    assert "ARCHIVE_REPLAY_ENABLED=true" in environment_text("abc123", replay_enabled=True)
    assert "MQTT_HOST=mosquitto-archive" in rendered
    assert "create database chirpstack_integration" in role_sql
    assert "grant connect on database chirpstack" in role_sql
    assert "grant select (dev_eui, application_id, variables)" in CORE_GRANTS_SQL
    assert "created_at, updated_at, configuration" in CORE_GRANTS_SQL
    assert "device_keys" not in CORE_GRANTS_SQL
    assert archive_install.__all__ == ["install"]
    assert not hasattr(archive_install, "InstallationPaths")
    assert not hasattr(archive_install, "environment_text")
    assert (
        InstallationPaths.__module__ == "sensors.chirpstack.local_archive.installation_config"
    )
    assert installation_config.__all__ == [
        "CORE_GRANTS_SQL",
        "DEFAULT_BACKUP_ROOT",
        "DEFAULT_COMPOSE_DIR",
        "InstallationPaths",
        "environment_text",
        "postgres_role_sql",
        "read_environment",
        "replace_environment_value",
    ]
    assert installation_runtime.__all__ == [
        "read_archive_status",
        "run_compose",
        "run_postgres_sql",
        "verify_gateway_qos_config",
        "wait_for_live_receipts",
        "wait_for_mqtt_bridge",
        "wait_for_mqtt_subscription",
    ]
    for name in (
        "_compose",
        "_run_psql",
        "_run",
        "_verify_gateway_qos_config",
        "_status",
        "_wait_for_live_receipts",
        "_wait_for_mqtt_bridge",
        "_wait_for_mqtt_subscription",
    ):
        assert not hasattr(archive_install, name)
    assert not hasattr(archive_cutover, "compose_command")
    assert not hasattr(archive_cutover, "run_compose")


def test_archive_environment_reader_refuses_an_unclear_or_open_file(tmp_path: Path) -> None:
    """Read each key once from an owner-only file, and say when no file exists yet."""

    environment = tmp_path / ".env.local-archive"
    assert installation_config.read_environment(environment) is None

    environment.write_text(
        "LOCAL_ARCHIVE_POSTGRES_PASSWORD=abc123\nARCHIVE_THINGSBOARD_API_KEY=k\n"
    )
    environment.chmod(0o600)
    assert installation_config.read_environment(environment) == {
        "LOCAL_ARCHIVE_POSTGRES_PASSWORD": "abc123",
        "ARCHIVE_THINGSBOARD_API_KEY": "k",
    }

    environment.write_text("ARCHIVE_THINGSBOARD_API_KEY=a\nARCHIVE_THINGSBOARD_API_KEY=b\n")
    with pytest.raises(ValueError, match="repeats ARCHIVE_THINGSBOARD_API_KEY"):
        installation_config.read_environment(environment)

    environment.chmod(0o644)
    with pytest.raises(PermissionError, match="not owner-only"):
        installation_config.read_environment(environment)


def test_replace_environment_value_needs_exactly_one_line(tmp_path: Path) -> None:
    """Change no file that holds the switch twice or not at all."""

    environment = tmp_path / ".env.local-archive"
    for text in (
        "OTHER=value\n",
        "ARCHIVE_REPLAY_ENABLED=false\nARCHIVE_REPLAY_ENABLED=true\n",
    ):
        environment.write_text(text)
        environment.chmod(0o600)
        with pytest.raises(ValueError, match="one ARCHIVE_REPLAY_ENABLED line"):
            installation_config.replace_environment_value(
                environment, "ARCHIVE_REPLAY_ENABLED", "true"
            )
        assert environment.read_text() == text

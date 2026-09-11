"""Tests for shared operational environment-value parsing."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path

import pytest

from common import environment
from common.environment import (
    FALSY_ENV_VALUES,
    TRUTHY_ENV_VALUES,
    bool_env,
    bounded_int_env,
    comma_separated_env,
    int_env,
    parse_bool,
    parse_csv,
    parse_csv_ints,
    parse_float,
    parse_int,
    parse_positive_int,
    positive_float_env,
    positive_int_env,
    required_raw_env,
    required_text_env,
    text_env,
)


def test_raw_environment_parsers_preserve_mcp_value_contracts() -> None:
    """Share MCP raw-value parsing without changing token or fallback behavior."""

    assert TRUTHY_ENV_VALUES == {"1", "true", "yes", "on"}
    assert FALSY_ENV_VALUES == {"0", "false", "no", "off"}
    assert parse_bool(None, default=True) is True
    assert parse_bool("unknown", default=True) is True
    assert parse_bool(" YES ", default=False) is True
    assert parse_bool(" off ", default=True) is False
    assert parse_int(None, default=12) == 12
    assert parse_int("42", default=12) == 42
    assert parse_int("2.9", default=12, allow_float=True) == 2
    assert parse_float(None, default=0.35) == 0.35
    assert parse_float(" 0.5 ", default=0.35) == 0.5
    assert parse_csv(" node-a,, node-b ") == ("node-a", "node-b")
    assert parse_csv("node-b,node-a,node-b", deduplicate=True) == ("node-b", "node-a")
    assert parse_positive_int(" 4 ") == 4
    for raw_value in (None, "", "0", "-1", "1.5", "invalid"):
        assert parse_positive_int(raw_value) is None
    assert parse_csv_ints("0, 2, -1, invalid, 3.0") == (0, 2)
    assert parse_csv_ints(None) is None
    with pytest.raises(ValueError):
        parse_int("", default=12)
    with pytest.raises(ValueError):
        parse_float("", default=0.35)


def test_mcp_configuration_uses_repository_environment_parsers() -> None:
    """Retire the MCP-local parser module after migrating every direct consumer."""

    from ihv import embedding_config, mcp_server_config, qdrant_transport

    assert find_spec("ihv.env_helpers") is None
    assert embedding_config._parse_bool is environment.parse_bool
    assert embedding_config._parse_csv_ints is environment.parse_csv_ints
    assert embedding_config._parse_positive_int is environment.parse_positive_int
    assert mcp_server_config._parse_bool is environment.parse_bool
    assert mcp_server_config._parse_csv is environment.parse_csv
    assert mcp_server_config._parse_float is environment.parse_float
    assert mcp_server_config._parse_int is environment.parse_int
    assert qdrant_transport._parse_int is environment.parse_int


def test_comma_separated_env_normalizes_defaults_and_explicit_values() -> None:
    """Share list defaults, trimming, empty removal, and stable optional de-duplication."""

    assert comma_separated_env("NODES", ("node-a", "node-b"), {}) == (
        "node-a",
        "node-b",
    )
    assert comma_separated_env("NODES", ("fallback",), {"NODES": "  "}) == ()
    assert comma_separated_env(
        "NODES",
        ("fallback",),
        {"NODES": "  "},
        blank_as_missing=True,
    ) == ("fallback",)
    assert comma_separated_env("NODES", environ={"NODES": " node-a,,node-b "}) == (
        "node-a",
        "node-b",
    )
    assert comma_separated_env(
        "NODES",
        environ={"NODES": "node-b,node-a,node-b"},
        deduplicate=True,
    ) == ("node-b", "node-a")


def test_runtime_list_settings_use_the_shared_environment_owner() -> None:
    """Keep repository runtimes and their isolated images on the shared list parser."""

    consumers = (
        Path("k8s/prometheus_alert_email_bridge.py"),
        Path("map/field_capture/settings.py"),
        Path("ingestion/dagster/dagster_step_config.py"),
        Path("sensors/chirpstack/local_archive/mqtt_archive.py"),
        Path("sensors/chirpstack/local_archive/replay.py"),
        Path("sensors/chirpstack/sensor_store_reconciliation_job.py"),
    )
    for path in consumers:
        source = path.read_text(encoding="utf-8")
        assert "comma_separated_env" in source
        assert '.split(",")' not in source

    for path in (
        Path("ingestion/dagster/k8s/Dockerfile.dagster"),
        Path("map/k8s/Dockerfile.field-capture"),
        Path("map/k8s/Dockerfile.field-capture-stt"),
        Path("ingestion/sensors/k8s/Dockerfile.sensor-ingestion"),
    ):
        assert "common/environment.py" in path.read_text(encoding="utf-8")


def test_text_env_strips_explicit_values_and_preserves_default_selection() -> None:
    """Keep blank-as-missing text behavior in one shared operational owner."""

    assert text_env("ENDPOINT", "https://default.example", {}) == "https://default.example"
    assert text_env("ENDPOINT", "fallback", {"ENDPOINT": " value "}) == "value"
    assert text_env("ENDPOINT", "fallback", {"ENDPOINT": "   "}) == "fallback"


def test_bool_and_integer_env_preserve_map_runtime_selection_policy() -> None:
    """Share absent, blank, explicit, and invalid map-setting behavior."""

    assert bool_env("ENABLED", True, {}) is True
    assert bool_env("ENABLED", True, {"ENABLED": " YES "}) is True
    assert bool_env("ENABLED", True, {"ENABLED": "disabled"}) is False
    assert bool_env("ENABLED", True, {"ENABLED": " "}) is False
    assert int_env("LIMIT", 12, {}) == 12
    assert int_env("LIMIT", 12, {"LIMIT": " "}) == 12
    assert int_env("LIMIT", 12, {"LIMIT": " 42 "}) == 42
    with pytest.raises(ValueError):
        int_env("LIMIT", 12, {"LIMIT": "invalid"})


def test_bounded_int_env_preserves_caller_exception_types() -> None:
    """Share inclusive integer bounds without erasing public configuration errors."""

    class ConfigurationError(ValueError):
        """Represent one caller-owned configuration failure."""

    assert (
        bounded_int_env(
            "PORT",
            default=5432,
            minimum=1,
            maximum=65535,
            environ={},
            error_type=ConfigurationError,
        )
        == 5432
    )
    with pytest.raises(ConfigurationError, match="PORT must be an integer"):
        bounded_int_env(
            "PORT",
            default=5432,
            minimum=1,
            maximum=65535,
            environ={"PORT": "invalid"},
            error_type=ConfigurationError,
        )
    with pytest.raises(ConfigurationError, match="PORT must be between 1 and 65535"):
        bounded_int_env(
            "PORT",
            default=5432,
            minimum=1,
            maximum=65535,
            environ={"PORT": "0"},
            error_type=ConfigurationError,
        )


def test_required_text_env_rejects_missing_values_after_default_selection() -> None:
    """Require nonempty text only after applying the caller's explicit default."""

    assert required_text_env("TOKEN", "default-token", {}) == "default-token"
    assert required_text_env("TOKEN", environ={"TOKEN": " secret "}) == "secret"
    with pytest.raises(ValueError, match="TOKEN is required"):
        required_text_env("TOKEN", environ={"TOKEN": " "})

    class ConfigurationError(ValueError):
        """Represent one caller-owned configuration failure."""

    with pytest.raises(ConfigurationError, match="TOKEN is required"):
        required_text_env(
            "TOKEN",
            environ={"TOKEN": " "},
            error_type=ConfigurationError,
        )


def test_required_raw_env_preserves_exact_nonempty_values() -> None:
    """Keep credential bytes unchanged while sharing missing-value validation."""

    assert required_raw_env("TOKEN", {"TOKEN": " secret "}) == " secret "
    assert required_raw_env("TOKEN", {"TOKEN": " "}) == " "
    for environ in ({}, {"TOKEN": ""}):
        with pytest.raises(ValueError, match="TOKEN is required"):
            required_raw_env("TOKEN", environ)


def test_exact_environment_consumers_use_the_shared_owner() -> None:
    """Retire command-local secret and DSN requirement helpers."""

    consumers = (
        Path("sensors/chirpstack/application_integration_command.py"),
        Path("sensors/chirpstack/local_archive/mqtt_archive.py"),
        Path("sensors/chirpstack/local_archive/status.py"),
        Path("sensors/chirpstack/sensor_store_reconciliation_job.py"),
        Path("sensors/influxdb/backfill_thingsboard_fleet.py"),
        Path("sensors/influxdb/rebuild_dragino_numeric_history.py"),
        Path("sensors/influxdb/replay_primary_device_window.py"),
        Path("ingestion/sensors/merge_backfill_reports.py"),
    )
    for path in consumers:
        source = path.read_text(encoding="utf-8")
        assert "required_raw_env" in source

    assert "def required_integration_secret(" not in consumers[0].read_text(encoding="utf-8")
    assert "def _required_environment(" not in consumers[3].read_text(encoding="utf-8")


def test_positive_float_env_uses_default_and_explicit_values() -> None:
    """Parse absent and explicit positive settings through one shared owner."""

    assert positive_float_env("TIMEOUT_SECONDS", 20, {}) == 20.0
    assert positive_float_env("TIMEOUT_SECONDS", 20, {"TIMEOUT_SECONDS": "2.5"}) == 2.5
    assert positive_float_env("TIMEOUT_SECONDS", 20, {"TIMEOUT_SECONDS": "0.5"}) == 0.5


@pytest.mark.parametrize("value", ["", "0", "-0.5", "not-a-number"])
def test_positive_float_env_rejects_invalid_values(value: str) -> None:
    """Retain conversion and positive-bound failures for invalid settings."""

    with pytest.raises(ValueError):
        positive_float_env("TIMEOUT_SECONDS", 20, {"TIMEOUT_SECONDS": value})


def test_positive_numeric_env_can_treat_blank_values_as_missing() -> None:
    """Retain Prometheus settings' historical blank-as-default selection policy."""

    assert (
        positive_float_env(
            "TIMEOUT_SECONDS",
            20,
            {"TIMEOUT_SECONDS": " "},
            blank_as_missing=True,
        )
        == 20.0
    )
    assert (
        positive_int_env(
            "ATTEMPTS",
            3,
            {"ATTEMPTS": " "},
            blank_as_missing=True,
        )
        == 3
    )


def test_positive_int_env_uses_default_and_rejects_invalid_values() -> None:
    """Parse positive integer settings without accepting blank or nonpositive values."""

    assert positive_int_env("ATTEMPTS", 3, {}) == 3
    assert positive_int_env("ATTEMPTS", 3, {"ATTEMPTS": " 5 "}) == 5
    for value in ("", "0", "-1", "not-an-integer"):
        with pytest.raises(ValueError):
            positive_int_env("ATTEMPTS", 3, {"ATTEMPTS": value})


@pytest.mark.parametrize("value", ["", "0", "-1", "not-an-integer"])
def test_positive_int_env_can_restore_bounded_defaults(value: str) -> None:
    """Preserve guarded-client defaults for unsafe positive-integer overrides."""

    assert (
        positive_int_env(
            "ATTEMPTS",
            3,
            {"ATTEMPTS": value},
            invalid_as_default=True,
        )
        == 3
    )


def test_monitoring_entrypoints_do_not_retain_private_environment_parsers() -> None:
    """Keep monitoring consumers on direct imports from the shared environment owner."""

    from sensors.chirpstack.local_archive import watchdog
    from sensors.chirpstack import chirpstack_archive_deadman
    from k8s import (
        external_cluster_monitor,
        prometheus_alert_email_bridge,
        prometheus_alert_query,
    )

    retired_names = {
        watchdog: ("_positive_int", "_required_environment"),
        chirpstack_archive_deadman: ("_setting",),
        external_cluster_monitor: ("_positive_int_setting", "_setting"),
        prometheus_alert_email_bridge: ("_setting",),
        prometheus_alert_query: (
            "_positive_float_setting",
            "_positive_int_setting",
            "_setting",
        ),
    }
    for module, names in retired_names.items():
        for name in names:
            assert not hasattr(module, name)

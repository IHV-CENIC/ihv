"""Tests for shared operational environment-value parsing."""

from __future__ import annotations

import pytest

from scripts.environment import (
    positive_float_env,
    positive_int_env,
    required_text_env,
    text_env,
)


def test_text_env_strips_explicit_values_and_preserves_default_selection() -> None:
    """Keep blank-as-missing text behavior in one shared operational owner."""

    assert text_env("ENDPOINT", "https://default.example", {}) == "https://default.example"
    assert text_env("ENDPOINT", "fallback", {"ENDPOINT": " value "}) == "value"
    assert text_env("ENDPOINT", "fallback", {"ENDPOINT": "   "}) == "fallback"


def test_required_text_env_rejects_missing_values_after_default_selection() -> None:
    """Require nonempty text only after applying the caller's explicit default."""

    assert required_text_env("TOKEN", "default-token", {}) == "default-token"
    assert required_text_env("TOKEN", environ={"TOKEN": " secret "}) == "secret"
    with pytest.raises(ValueError, match="TOKEN is required"):
        required_text_env("TOKEN", environ={"TOKEN": " "})


def test_positive_float_env_uses_default_and_explicit_values() -> None:
    """Parse absent and explicit positive settings through one shared owner."""

    assert positive_float_env("TIMEOUT_SECONDS", 20, {}) == 20.0
    assert positive_float_env("TIMEOUT_SECONDS", 20, {"TIMEOUT_SECONDS": "2.5"}) == 2.5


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


def test_monitoring_entrypoints_do_not_retain_private_environment_parsers() -> None:
    """Keep monitoring consumers on direct imports from the shared environment owner."""

    from dashboard.chirpstack.local_archive import watchdog
    from scripts import (
        chirpstack_archive_deadman,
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

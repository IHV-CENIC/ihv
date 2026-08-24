"""Tests for shared operational environment-value parsing."""

from __future__ import annotations

import pytest

from scripts.environment import positive_float_env


def test_positive_float_env_uses_default_and_explicit_values() -> None:
    """Parse absent and explicit positive settings through one shared owner."""

    assert positive_float_env("TIMEOUT_SECONDS", 20, {}) == 20.0
    assert positive_float_env("TIMEOUT_SECONDS", 20, {"TIMEOUT_SECONDS": "2.5"}) == 2.5


@pytest.mark.parametrize("value", ["0", "-0.5", "not-a-number"])
def test_positive_float_env_rejects_invalid_values(value: str) -> None:
    """Retain conversion and positive-bound failures for invalid settings."""

    with pytest.raises(ValueError):
        positive_float_env("TIMEOUT_SECONDS", 20, {"TIMEOUT_SECONDS": value})

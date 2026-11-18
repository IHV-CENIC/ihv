"""Tests for shared ChirpStack reconciliation evidence assertions."""

from __future__ import annotations

import pytest

from tests.support.chirpstack_reconciliation_test_support import assert_no_nested_keys


def test_assert_no_nested_keys_finds_keys_in_nested_lists_and_mappings() -> None:
    """Report every forbidden key found below the reconciliation root."""

    report = {
        "devices": [
            {"identity": {"token": "redacted"}},
            {"configuration": {"app_key": "redacted"}},
        ]
    }

    with pytest.raises(
        AssertionError,
        match=r"unexpected nested keys: \['app_key', 'token'\]",
    ):
        assert_no_nested_keys(report, {"app_key", "password", "token"})


def test_assert_no_nested_keys_accepts_credential_free_values() -> None:
    """Allow nested reports and scalar values when forbidden fields are absent."""

    assert_no_nested_keys({"devices": [{"name": "EM500-PP"}]}, {"token"})
    assert_no_nested_keys(None, {"token"})

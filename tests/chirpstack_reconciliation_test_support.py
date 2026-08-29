"""Shared assertions for credential-free ChirpStack reconciliation evidence."""

from __future__ import annotations

from collections.abc import Collection


def assert_no_nested_keys(value: object, forbidden_keys: Collection[str]) -> None:
    """Assert that a JSON-like reconciliation value omits every forbidden key.

    Args:
        value: Nested dictionaries, lists, and scalar values from reconciliation JSON.
        forbidden_keys: Credential or secret-bearing keys that must be absent.
    """

    matches = _nested_json_keys(value).intersection(forbidden_keys)
    assert not matches, f"unexpected nested keys: {sorted(matches)}"


def _nested_json_keys(value: object) -> set[str]:
    """Collect string keys recursively from one JSON-like value."""

    if isinstance(value, dict):
        return {key for key in value if isinstance(key, str)} | {
            key for item in value.values() for key in _nested_json_keys(item)
        }
    if isinstance(value, list):
        return {key for item in value for key in _nested_json_keys(item)}
    return set()


__all__ = ["assert_no_nested_keys"]

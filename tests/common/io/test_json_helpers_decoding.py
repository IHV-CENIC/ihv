"""Tests for the shared JSON decoding, cloning, and validation helpers."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

import pytest

from common.io.json_helpers import (
    clone_json_object,
    mapping_or_empty,
    required_json_container,
    required_json_text,
)


def test_mapping_or_empty_preserves_mappings_and_rejects_other_shapes() -> None:
    """Keep tolerant decoded-object traversal non-copying and shape-safe."""

    mapping = MappingProxyType({"block_id": "H4"})

    assert mapping_or_empty(mapping) is mapping
    for value in (None, [], "not an object", 0, False):
        assert mapping_or_empty(value) == {}


def test_clone_json_object_detaches_and_normalizes_json_values() -> None:
    """Clone nested objects without retaining mutable aliases or Python-only containers."""

    payload = {"records": [{"coordinates": (1, 2)}]}

    cloned = clone_json_object(payload)

    assert cloned == {"records": [{"coordinates": [1, 2]}]}
    cloned["records"][0]["coordinates"].append(3)
    assert payload == {"records": [{"coordinates": (1, 2)}]}


def test_clone_json_object_rejects_non_json_values() -> None:
    """Reject values that could not cross the durable JSON report boundary."""

    with pytest.raises(TypeError, match="not JSON serializable"):
        clone_json_object({"invalid": object()})


def test_required_json_text_strips_and_validates_decoded_values() -> None:
    """Share one strict non-empty text contract across JSON consumers."""

    assert required_json_text("  vineyard  ", "name") == "vineyard"
    for value in (None, 3, "", " \t"):
        with pytest.raises(ValueError, match="name must be a non-empty string"):
            required_json_text(value, "name")


def test_required_json_text_preserves_caller_specific_diagnostics() -> None:
    """Let domain owners retain their public validation message."""

    with pytest.raises(ValueError, match="^payload title is required$"):
        required_json_text(
            " ",
            "title",
            error_message="payload title is required",
        )


def test_required_json_containers_validate_and_preserve_decoded_values() -> None:
    """Share strict object and list shape contracts without copying values."""

    object_payload = {"status": "ready"}
    list_payload = ["temperature"]

    assert required_json_container(object_payload, "payload", dict) is object_payload
    assert required_json_container(list_payload, "records", list) is list_payload
    for value in (None, [], "object"):
        with pytest.raises(ValueError, match="payload must be an object"):
            required_json_container(value, "payload", dict)
    for value in (None, {}, "list"):
        with pytest.raises(ValueError, match="records must be a list"):
            required_json_container(value, "records", list)
    invalid_container_type: Any = tuple
    with pytest.raises(TypeError, match="container_type must be dict or list"):
        required_json_container({}, "payload", invalid_container_type)


def test_required_json_containers_preserve_caller_specific_diagnostics() -> None:
    """Let domain owners retain exact object and list validation errors."""

    with pytest.raises(ValueError, match="^response object is required$"):
        required_json_container(
            [],
            "response",
            dict,
            error_message="response object is required",
        )
    with pytest.raises(ValueError, match="^response rows are required$"):
        required_json_container(
            {},
            "rows",
            list,
            error_message="response rows are required",
        )

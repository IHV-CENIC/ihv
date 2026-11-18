"""Tests for review-action existing-destination copy decisions."""

from __future__ import annotations

from ingestion.review.review_action_s3_destinations import (
    destination_matches_source,
    existing_destination_copy_state,
    operation_size,
)


def test_destination_matches_source_requires_size_match() -> None:
    """Destination reuse should reject objects with different byte sizes."""

    assert not destination_matches_source(
        {"ContentLength": 100, "ETag": '"etag-source"'},
        {"ContentLength": 101, "ETag": '"etag-source"'},
        expected_etag="etag-source",
    )


def test_existing_destination_copy_state_accepts_already_moved_source() -> None:
    """A missing source can still be idempotent when the destination matches metadata."""

    assert existing_destination_copy_state(
        None,
        {"ContentLength": 100, "ETag": '"etag-source"'},
        expected_etag="etag-source",
        expected_size=100,
        allow_size_only_destination=False,
    ) == {"destination_state": "already_copied", "source_present": False}


def test_existing_destination_copy_state_uses_source_metadata_when_present() -> None:
    """A present source should match destination metadata before reuse is accepted."""

    assert existing_destination_copy_state(
        {"ContentLength": 100, "ETag": '"etag-source"'},
        {"ContentLength": 100, "ETag": '"etag-source"'},
        expected_etag="etag-source",
        expected_size=100,
        allow_size_only_destination=False,
    ) == {"destination_state": "already_copied", "source_present": True}


def test_destination_matches_multipart_copy_by_size() -> None:
    """Managed multipart copies can have a different destination ETag."""

    assert destination_matches_source(
        {"ContentLength": 100, "ETag": '"etag-source-10"'},
        {"ContentLength": 100, "ETag": '"different-copy-etag-4"'},
        expected_etag="etag-source-10",
    )


def test_destination_matches_just_copied_destination_multipart_etag() -> None:
    """Managed copies may produce a multipart destination ETag from a single-part source."""

    assert destination_matches_source(
        {"ContentLength": 100, "ETag": '"etag-source"'},
        {"ContentLength": 100, "ETag": '"different-copy-etag-4"'},
        expected_etag="etag-source",
        allow_destination_multipart_etag=True,
    )


def test_destination_rejects_preexisting_destination_multipart_etag() -> None:
    """Pre-existing same-size multipart destinations still need explicit duplicate approval."""

    assert not destination_matches_source(
        {"ContentLength": 100, "ETag": '"etag-source"'},
        {"ContentLength": 100, "ETag": '"different-copy-etag-4"'},
        expected_etag="etag-source",
    )


def test_existing_destination_copy_state_accepts_multipart_after_source_move() -> None:
    """A moved multipart source can be verified by recorded size when ETags differ."""

    assert existing_destination_copy_state(
        None,
        {"ContentLength": 100, "ETag": '"different-copy-etag-4"'},
        expected_etag="etag-source-10",
        expected_size=100,
        allow_size_only_destination=False,
    ) == {"destination_state": "already_copied", "source_present": False}


def test_existing_destination_copy_state_accepts_destination_multipart_after_source_move() -> (
    None
):
    """A completed managed copy can be idempotent after deleting the single-part source."""

    assert existing_destination_copy_state(
        None,
        {"ContentLength": 100, "ETag": '"different-copy-etag-4"'},
        expected_etag="etag-source",
        expected_size=100,
        allow_size_only_destination=False,
    ) == {"destination_state": "already_copied", "source_present": False}


def test_existing_destination_copy_state_allows_duplicate_size_match() -> None:
    """Duplicate-source moves may clear a source when the destination has the expected size."""

    assert existing_destination_copy_state(
        {"ContentLength": 100, "ETag": '"etag-source"'},
        {"ContentLength": 100, "ETag": '"different-etag"'},
        expected_etag="etag-source",
        expected_size=100,
        allow_size_only_destination=True,
    ) == {"destination_state": "existing_same_size_destination", "source_present": True}


def test_existing_destination_copy_state_rejects_unsafe_destination() -> None:
    """Unsafe existing destinations should fall through so the caller reports a conflict."""

    assert (
        existing_destination_copy_state(
            {"ContentLength": 100, "ETag": '"etag-source"'},
            {"ContentLength": 100, "ETag": '"different-etag"'},
            expected_etag="etag-source",
            expected_size=100,
            allow_size_only_destination=False,
        )
        is None
    )


def test_operation_size_parses_only_usable_values() -> None:
    """Approval operation sizes should be optional and tolerate invalid payload values."""

    assert operation_size({"size": "42"}) == 42
    assert operation_size({"size": ""}) is None
    assert operation_size({"size": "not-a-number"}) is None

"""Regression tests for the shared dedicated InfluxDB bucket-authorization type."""

from __future__ import annotations

import pytest

from sensors.influxdb.management.bucket_authorization import BucketAuthorization


READER = BucketAuthorization(description="reader", action="read")
WRITER = BucketAuthorization(description="writer", action="write", exact=False)


def _authorization(
    description: str,
    *permissions: tuple[str, str],
    status: str = "active",
    authorization_id: str = "auth-1",
) -> dict[str, object]:
    """Return one decoded authorization with the given bucket permissions."""

    return {
        "description": description,
        "id": authorization_id,
        "permissions": [
            {"action": action, "resource": {"id": bucket, "type": "buckets"}}
            for action, bucket in permissions
        ],
        "status": status,
    }


def test_request_payload_grants_only_the_one_bucket_permission() -> None:
    """Create no broader permission than the dedicated authorization names."""

    assert READER.request_payload(org_id="org-1", bucket_id="bucket-1") == {
        "description": "reader",
        "orgID": "org-1",
        "permissions": [
            {
                "action": "read",
                "resource": {"id": "bucket-1", "type": "buckets"},
            }
        ],
    }


def test_grants_keeps_contained_and_exact_scope_policies_apart() -> None:
    """Share permission traversal without widening an exact authorization."""

    both = _authorization("any", ("write", "bucket-1"), ("read", "bucket-1"))

    assert WRITER.grants(both, bucket_id="bucket-1")
    assert not WRITER.grants(both, bucket_id="another-bucket")
    assert not READER.grants(both, bucket_id="bucket-1")
    assert READER.grants(_authorization("any", ("read", "bucket-1")), bucket_id="bucket-1")
    assert not READER.grants({"permissions": "read"}, bucket_id="bucket-1")


def test_active_matches_skip_other_descriptions_and_inactive_copies() -> None:
    """Select only active authorizations that carry this exact description."""

    authorizations = [
        "not an authorization",
        _authorization("other", ("write", "bucket-9"), authorization_id="other"),
        _authorization(
            "reader", ("read", "bucket-1"), status="inactive", authorization_id="old"
        ),
        _authorization("reader", ("read", "bucket-1"), authorization_id="current"),
    ]

    matches = list(READER.active_matches(authorizations, bucket_id="bucket-1"))

    assert [match["id"] for match in matches] == ["current"]


def test_active_matches_reject_a_missing_list_and_a_wider_scope() -> None:
    """Fail closed instead of reusing or rotating an ambiguously scoped authorization."""

    with pytest.raises(ValueError, match="has no authorization list"):
        list(READER.active_matches({}, bucket_id="bucket-1"))
    wider = _authorization("reader", ("read", "bucket-1"), ("write", "bucket-1"))
    with pytest.raises(
        ValueError, match="Existing InfluxDB authorization 'reader' has unexpected"
    ):
        list(READER.active_matches([wider], bucket_id="bucket-1"))


def test_active_matches_check_each_copy_only_when_the_caller_reaches_it() -> None:
    """Let a first-match caller reuse a valid token before a later broken copy."""

    authorizations = [
        _authorization("writer", ("write", "bucket-1"), authorization_id="first"),
        _authorization("writer", authorization_id="broken"),
    ]
    matches = WRITER.active_matches(authorizations, bucket_id="bucket-1")

    assert next(matches)["id"] == "first"
    with pytest.raises(ValueError, match="unexpected permissions"):
        next(matches)


def test_require_created_scope_rejects_a_created_authorization_with_another_scope() -> None:
    """Refuse a token that InfluxDB created with a scope other than the request."""

    READER.require_created_scope(
        _authorization("reader", ("read", "bucket-1")), bucket_id="bucket-1"
    )
    with pytest.raises(
        ValueError, match="Created InfluxDB authorization 'reader' has unexpected"
    ):
        READER.require_created_scope(
            _authorization("reader", ("read", "bucket-2")), bucket_id="bucket-1"
        )

"""Keep persistent-client audit pagination equivalent to the AWS CLI transport."""

from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone

import boto3
from botocore.stub import Stubber
import pytest

from storage.recovery import audit_studio_s3_deletions as audit


@pytest.mark.parametrize("transport", ["awscli", "sdk"])
def test_version_markers_are_preserved_across_pages(monkeypatch, transport: str) -> None:
    """The next request must retain both version-history pagination markers."""
    pages = [
        {"IsTruncated": True, "NextKeyMarker": "prefix/key", "NextVersionIdMarker": "version"},
        {"IsTruncated": False},
    ]
    client = boto3.client(
        "s3",
        endpoint_url="http://127.0.0.1:9",
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    calls = []

    def request(command):
        calls.append(command)
        return pages[len(calls) - 1]

    monkeypatch.setattr(audit, "run_aws_json", request)
    with closing(client), Stubber(client) as stubber:
        first = {"Bucket": "test-bucket", "Prefix": "prefix/", "MaxKeys": 1000}
        stubber.add_response("list_object_versions", pages[0], first)
        stubber.add_response(
            "list_object_versions",
            pages[1],
            {
                **first,
                "KeyMarker": "prefix/key",
                "VersionIdMarker": "version",
            },
        )
        audit.scan_prefix(
            aws="aws",
            bucket="test-bucket",
            endpoint_url="http://127.0.0.1:9",
            prefix="prefix/",
            cutoff=datetime(2026, 1, 1, tzinfo=timezone.utc),
            before=None,
            progress_pages=50,
            current_by_fingerprint=defaultdict(list),
            deletion_records=[],
            client=client if transport == "sdk" else None,
        )
        if transport == "sdk":
            stubber.assert_no_pending_responses()
            assert not calls
        else:
            assert len(calls) == 2
            assert "--key-marker=prefix/key" in calls[1]
            assert "--version-id-marker=version" in calls[1]


def test_split_version_history_classifies_equally_for_both_transports(monkeypatch) -> None:
    """A delete marker and its prior version can arrive on separate listing pages."""

    results = []
    for transport in ("awscli", "sdk"):

        def timestamp(day):
            """Use each transport's actual timestamp representation."""

            value = datetime(2026, 1, day, tzinfo=timezone.utc)
            return value if transport == "sdk" else value.isoformat()

        pages = [
            {
                "IsTruncated": True,
                "NextKeyMarker": "prefix/deleted",
                "NextVersionIdMarker": "delete",
                "DeleteMarkers": [
                    {
                        "Key": "prefix/deleted",
                        "VersionId": "delete",
                        "IsLatest": True,
                        "LastModified": timestamp(3),
                    }
                ],
            },
            {
                "IsTruncated": False,
                "Versions": [
                    {
                        "Key": "prefix/deleted",
                        "VersionId": "prior",
                        "IsLatest": False,
                        "LastModified": timestamp(2),
                        "Size": 7,
                        "ETag": '"abc"',
                    },
                    {
                        "Key": "prefix/live",
                        "VersionId": "current",
                        "IsLatest": True,
                        "LastModified": timestamp(4),
                        "Size": 7,
                        "ETag": '"abc"',
                    },
                ],
            },
        ]
        iterator = iter(pages)
        monkeypatch.setattr(audit, "run_aws_json", lambda command: next(iterator))
        client = boto3.client(
            "s3",
            endpoint_url="http://127.0.0.1:9",
            region_name="us-east-1",
            aws_access_key_id="test",
            aws_secret_access_key="test",
        )
        current = defaultdict(list)
        deletions = []
        with closing(client), Stubber(client) as stubber:
            first = {"Bucket": "test-bucket", "Prefix": "prefix/", "MaxKeys": 1000}
            stubber.add_response("list_object_versions", pages[0], first)
            stubber.add_response(
                "list_object_versions",
                pages[1],
                {
                    **first,
                    "KeyMarker": "prefix/deleted",
                    "VersionIdMarker": "delete",
                },
            )
            counts = audit.scan_prefix(
                aws="aws",
                bucket="test-bucket",
                endpoint_url="http://127.0.0.1:9",
                prefix="prefix/",
                cutoff=datetime(2026, 1, 1, tzinfo=timezone.utc),
                before=None,
                progress_pages=0,
                current_by_fingerprint=current,
                deletion_records=deletions,
                client=client if transport == "sdk" else None,
            )
            if transport == "sdk":
                stubber.assert_no_pending_responses()
        assert counts == {"pages": 2, "keys": 2, "events": 3}
        assert len(deletions) == 1
        assert deletions[0]["prior_version"]["version_id"] == "prior"
        assert current[(7, "abc")][0]["version_id"] == "current"
        classified, candidates = audit.classify_deletions(deletions, current)
        results.append((classified[0]["classification"], len(candidates)))
    assert results[0] == results[1]


def test_multiple_markers_use_strictly_earlier_versions_across_pages(monkeypatch) -> None:
    """Ignore versions at the deletion time and keep the first equal-time version."""

    def event(day, version):
        """Build an object version or marker in a read-only listing."""
        return {
            "Key": "p/file",
            "VersionId": version,
            "LastModified": f"2026-01-{day:02}T00:00:00Z",
        }

    pages = iter(
        [
            {
                "IsTruncated": True,
                "NextKeyMarker": "p/file",
                "NextVersionIdMarker": "first",
                "DeleteMarkers": [event(5, "delete-5")],
                "Versions": [event(4, "first")],
            },
            {
                "IsTruncated": True,
                "NextKeyMarker": "p/file",
                "NextVersionIdMarker": "second",
                "DeleteMarkers": [event(4, "delete-4")],
                "Versions": [event(4, "second")],
            },
            {"Versions": [event(2, "early")], "DeleteMarkers": [event(2, "delete-2")]},
        ]
    )
    monkeypatch.setattr(audit, "run_aws_json", lambda _: next(pages))
    records = []
    counts = audit.scan_prefix(
        aws="aws",
        bucket="bucket",
        endpoint_url="test",
        prefix="p/",
        cutoff=datetime(2026, 1, 1, tzinfo=timezone.utc),
        before=None,
        progress_pages=0,
        current_by_fingerprint=defaultdict(list),
        deletion_records=records,
    )
    assert counts == {"pages": 3, "keys": 1, "events": 6}
    assert [
        (r["delete_marker_version_id"], (r["prior_version"] or {}).get("version_id"))
        for r in records
    ] == [("delete-5", "first"), ("delete-4", "early"), ("delete-2", None)]


def test_repeated_content_keeps_three_examples_and_excludes_every_self_match() -> None:
    """Repeated listings must not inflate self matches or hide a real deletion."""
    matches = [{"key": name} for name in ("a", "b", "a", "c", "d", "e")]
    deleted = [
        {"key": key, "prior_version": {"size": 5, "etag": etag}, "deleted_at": stamp}
        for key, etag, stamp in [
            ("a", "same", "1"),
            ("missing", "same", "1"),
            ("lost", "unique", "2"),
            ("lost", "unique", "1"),
            ("._hidden", "unique", "1"),
        ]
    ]
    rows, candidates = audit.classify_deletions(deleted, {(5, "same"): matches})
    assert [r["classification"] for r in rows] == [
        "already_live",
        "moved_or_duplicate",
        "true_deletion",
        "true_deletion",
        "appledouble",
    ]
    assert [r["current_match_count"] for r in rows] == [4, 6, 0, 0, 0]
    assert [item["key"] for item in rows[0]["current_matches"]] == ["b", "c", "d"]
    assert rows[1]["current_matches"] == matches[:3]
    assert candidates == [rows[2]]

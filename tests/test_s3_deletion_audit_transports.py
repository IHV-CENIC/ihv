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

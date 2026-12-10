"""Tests for boto3-only review-action S3 execution and rollback behavior."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any

from botocore.exceptions import ClientError

from ingestion.review import review_action_s3_operations as s3_operations
from ingestion.review.review_action_copy_requests import run_copy_tagging_request
from ingestion.review.review_action_rollback_requests import run_rollback_request


def _single_operation_approval(
    source_key: str,
    destination_key: str,
    *,
    set_id: str = "m3m-2026-03-25-dji-001",
    size: int | None = None,
    source_etag: str = "etag-jpg",
) -> dict[str, object]:
    """Build the smallest approved copy-operation payload for an execution test.

    Args:
        source_key: S3 key that the operation should copy from unsorted storage.
        destination_key: S3 key that the operation should copy into sorted storage.
        set_id: Review candidate identifier attached to the operation.
        size: Optional source size used by same-size duplicate and rerun checks.
        source_etag: Source ETag recorded in the approval payload.

    Returns:
        Approval payload accepted by :func:`run_copy_tagging_request`.
    """

    operation: dict[str, object] = {
        "source_key": source_key,
        "source_etag": source_etag,
        "destination_key": destination_key,
        "copy_tags": {"ihv:sorting-status": "approved"},
    }
    if size is not None:
        operation["size"] = size
    return {
        "approval_candidates": [
            {
                "set_id": set_id,
                "approval": {"status": "approved"},
                "destination": {"bucket": "ihv-cenic"},
                "copy_operations": [operation],
            }
        ]
    }


class _FakeManagedCopyClient:
    """Small boto3-like S3 client double for guarded review-action operations."""

    def __init__(self, objects: dict[str, dict[str, object]]) -> None:
        """Store independent object-head payloads keyed by S3 key."""

        self.objects = {key: dict(payload) for key, payload in objects.items()}
        self.copy_calls: list[dict[str, object]] = []
        self.put_calls: list[dict[str, object]] = []
        self.deleted_keys: list[str] = []
        self.tags: dict[str, list[dict[str, str]]] = {}
        self.ignore_tag_writes = False

    def head_object(
        self, *, Bucket: str, Key: str, IfMatch: str | None = None
    ) -> dict[str, object]:
        """Return the configured object head or a boto3-style missing-key error."""

        del Bucket
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        result = dict(self.objects[Key])
        if IfMatch is not None and result["ETag"] != IfMatch:
            raise ClientError({"Error": {"Code": "412"}}, "HeadObject")
        return result

    def list_objects_v2(self, *, Bucket, Prefix, MaxKeys):
        """Retain fractional LIST timestamps for exact-key identity receipts."""
        return {
            "Contents": [
                {
                    "Key": key,
                    "Size": value["ContentLength"],
                    "ETag": value["ETag"],
                    "LastModified": value["LastModified"],
                }
                for key, value in sorted(self.objects.items())
                if key.startswith(Prefix)
            ][:MaxKeys]
        }

    def copy(
        self,
        *,
        CopySource: dict[str, str],
        Bucket: str,
        Key: str,
        ExtraArgs: dict[str, str],
    ) -> None:
        """Record a managed copy and expose a multipart-style destination ETag."""

        self.copy_calls.append(
            {
                "CopySource": dict(CopySource),
                "Bucket": Bucket,
                "Key": Key,
                "ExtraArgs": dict(ExtraArgs),
            }
        )
        self.objects[Key] = {
            **self.objects[CopySource["Key"]],
            "ETag": '"managed-copy-etag-4"',
        }

    def put_object_tagging(self, *, Bucket: str, Key: str, Tagging: dict) -> None:
        """Store explicit tags independently of the copy request."""

        if not self.ignore_tag_writes:
            self.tags[Key] = Tagging["TagSet"]

    def get_object_tagging(self, *, Bucket: str, Key: str) -> dict:
        """Read back the tags that storage actually retained."""

        return {"TagSet": self.tags.get(Key, [])}

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        """Record a delete and remove the configured object."""

        del Bucket
        self.deleted_keys.append(Key)
        self.objects.pop(Key, None)

    def put_object(
        self,
        *,
        Bucket: str,
        Key: str,
        Body: bytes,
        ContentType: str,
    ) -> None:
        """Store one generated marker body and its head metadata."""

        self.put_calls.append(
            {
                "Bucket": Bucket,
                "Key": Key,
                "Body": Body,
                "ContentType": ContentType,
            }
        )
        self.objects[Key] = {
            "BodyBytes": Body,
            "ContentLength": len(Body),
            "ETag": '"marker-etag"',
        }

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        """Return a readable body for one generated marker."""

        del Bucket
        return {"Body": BytesIO(bytes(self.objects[Key].get("BodyBytes") or b""))}


def _source_payload(
    etag: str = "etag-jpg",
    size: int = 20,
) -> dict[str, object]:
    """Build the object-head payload used for a review-action source object."""

    return {
        "ETag": f'"{etag}"',
        "ContentLength": size,
        "LastModified": datetime(2026, 1, 1, tzinfo=timezone.utc),
    }


def _use_client(
    monkeypatch: Any,
    client: _FakeManagedCopyClient,
) -> list[str | None]:
    """Patch the sole review-action S3 owner and return captured endpoint values."""

    endpoints: list[str | None] = []

    def client_factory(_profile: object, endpoint_url: str | None) -> _FakeManagedCopyClient:
        """Record the endpoint sent to the client owner and return the test client."""

        endpoints.append(endpoint_url)
        return client

    monkeypatch.setattr(s3_operations, "s3_client", client_factory)
    return endpoints


def test_copy_tagging_execution_uses_boto3_preflights(monkeypatch) -> None:
    """Executing copy/tagging should verify copies and delete accepted sources."""

    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV/SORTED/BLOCKS/H4/file.JPG"
    client = _FakeManagedCopyClient({source_key: _source_payload()})
    endpoints = _use_client(monkeypatch, client)

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        endpoint_url="https://s3.example.test",
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["moved_operation_count"] == 1
    assert endpoints == ["https://s3.example.test", "https://s3.example.test"]
    assert client.copy_calls == [
        {
            "CopySource": {"Bucket": "ihv-cenic", "Key": source_key},
            "Bucket": "ihv-cenic",
            "Key": destination_key,
            "ExtraArgs": {
                "CopySourceIfMatch": '"etag-jpg"',
                "TaggingDirective": "REPLACE",
                "Tagging": "ihv%3Asorting-status=approved",
            },
        }
    ]
    assert client.deleted_keys == [source_key]
    assert client.tags[destination_key] == [{"Key": "ihv:sorting-status", "Value": "approved"}]
    assert result["operations"][0]["status"] == "moved"


def test_split_lineage_marker_is_verified_before_media_moves(monkeypatch) -> None:
    """Generated split markers must succeed before approved source deletion can begin."""

    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_001/image.JPG"
    destination_key = "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/image.JPG"
    marker_key = (
        "IHV/SORTED/BLOCKS/H4/2026-03-25/m3m/DJI_001/_SPLIT SET - from set M3M__DJI_001_.txt"
    )
    client = _FakeManagedCopyClient({source_key: _source_payload()})
    _use_client(monkeypatch, client)
    approval = _single_operation_approval(source_key, destination_key)
    approval["approval_candidates"][0]["generated_objects"] = [
        {
            "content": "relation: split\nsource_set: M3M/DJI_001\n",
            "content_type": "text/plain; charset=utf-8",
            "destination_key": marker_key,
            "relation_type": "split",
        }
    ]

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )

    assert result["generated_objects"] == [
        {
            "set_id": "m3m-2026-03-25-dji-001",
            "destination_key": marker_key,
            "relation_type": "split",
            "status": "written",
        }
    ]
    assert result["summary"]["written_generated_object_count"] == 1
    assert client.put_calls[0]["Key"] == marker_key
    assert client.deleted_keys == [source_key]


def test_copy_tagging_treats_matching_destination_as_move_ready(monkeypatch) -> None:
    """Reruns should delete a source when a prior apply copied a matching destination."""

    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV/SORTED/BLOCKS/H4/file.JPG"
    client = _FakeManagedCopyClient(
        {
            source_key: _source_payload(),
            destination_key: _source_payload(),
        }
    )
    _use_client(monkeypatch, client)

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )

    assert result["summary"]["moved_operation_count"] == 1
    assert client.copy_calls == []
    assert client.deleted_keys == [source_key]


def test_copy_tagging_is_idempotent_after_source_move(monkeypatch) -> None:
    """Reruns should report success when a verified destination outlives its source."""

    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV/SORTED/BLOCKS/H4/file.JPG"
    client = _FakeManagedCopyClient({destination_key: _source_payload()})
    _use_client(monkeypatch, client)

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key, size=20),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["source_already_absent_operation_count"] == 1
    assert result["operations"][0]["source_delete_status"] == "already_absent"
    assert client.deleted_keys == []


def test_copy_tagging_deletes_duplicate_source_after_all_destinations(monkeypatch) -> None:
    """One source should be deleted after every selected destination has been copied."""

    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    first_destination = "IHV/SORTED/BLOCKS/H4/file.JPG"
    second_destination = "IHV/SORTED/BLOCKS/H5/file.JPG"
    client = _FakeManagedCopyClient({source_key: _source_payload()})
    _use_client(monkeypatch, client)
    approval = {
        "approval_candidates": [
            _single_operation_approval(
                source_key,
                first_destination,
                set_id="m3m-2026-03-25-dji-001-split-h4",
            )["approval_candidates"][0],
            _single_operation_approval(
                source_key,
                second_destination,
                set_id="m3m-2026-03-25-dji-001-split-h5",
            )["approval_candidates"][0],
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )

    assert result["summary"]["moved_operation_count"] == 2
    assert [call["Key"] for call in client.copy_calls] == [
        first_destination,
        second_destination,
    ]
    assert client.deleted_keys == [source_key]


def test_copy_tagging_deletes_same_size_duplicate_destination_sources(monkeypatch) -> None:
    """Same-size duplicate sources may safely reuse an already-created destination."""

    primary_source = "IHV_UPLOAD/_unsorted/Mini/2026-1-8/DCIM/DJI_001/file.MP4"
    duplicate_source = "IHV_UPLOAD/_unsorted/Mini/2026-01-08/DCIM/DJI_001/file.MP4"
    destination_key = "IHV/SORTED/BLOCKS/I/2026-01-08/mini/DJI_001/file.MP4"
    client = _FakeManagedCopyClient(
        {
            primary_source: _source_payload("etag-primary", 100),
            duplicate_source: _source_payload("etag-duplicate", 100),
            destination_key: _source_payload("etag-primary", 100),
        }
    )
    _use_client(monkeypatch, client)
    approval = {
        "approval_candidates": [
            _single_operation_approval(
                primary_source,
                destination_key,
                set_id="mini-primary",
                size=100,
                source_etag="etag-primary",
            )["approval_candidates"][0],
            _single_operation_approval(
                duplicate_source,
                destination_key,
                set_id="mini-duplicate",
                size=100,
                source_etag="etag-duplicate",
            )["approval_candidates"][0],
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )

    assert result["summary"]["moved_operation_count"] == 2
    assert result["summary"]["source_deleted_operation_count"] == 2
    assert client.copy_calls == []
    assert set(client.deleted_keys) == {primary_source, duplicate_source}
    assert any(
        item.get("destination_state") == "existing_same_size_destination"
        for item in result["operations"]
    )


def test_rollback_execution_verifies_source_and_deletes_destination(monkeypatch) -> None:
    """Rollback should verify the approved source ETag before deleting its destination."""

    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV_UPLOAD/unsafe-sorted-destination/file.JPG"
    client = _FakeManagedCopyClient(
        {
            source_key: _source_payload(),
            destination_key: _source_payload("dest-etag"),
        }
    )
    _use_client(monkeypatch, client)
    rollback = {
        "rollback_operations": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "destination_uri": f"s3://ihv-cenic/{destination_key}",
                "destination_key": destination_key,
                "source_key": source_key,
                "source_etag": "etag-jpg",
            }
        ]
    }

    result = run_rollback_request(
        rollback,
        trigger_rollback=True,
        execute_rollback=True,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["operations"][0]["status"] == "deleted"
    assert client.deleted_keys == [destination_key]


def test_tag_readback_failure_keeps_source_and_retry_repairs_destination(monkeypatch) -> None:
    """Missing copied tags cannot lead to source deletion, and retries repair prior copies."""
    source = "IHV_UPLOAD/_unsorted/image.JPG"
    destination = "IHV/SORTED/BLOCKS/B-North/2026-09-13/m3m/set/image.JPG"
    client = _FakeManagedCopyClient({source: _source_payload("source-etag-4")})
    client.ignore_tag_writes = True
    _use_client(monkeypatch, client)
    approval = _single_operation_approval(
        source, destination, source_etag="source-etag-4", size=20
    )
    result = run_copy_tagging_request(
        approval, trigger_copy_tagging=True, execute_copy_tagging=True
    )
    assert result["summary"]["failed_operation_count"] == 1
    assert "destination tag mismatch" in result["operations"][0]["error"]
    assert client.deleted_keys == []
    assert source in client.objects and destination in client.objects
    client.ignore_tag_writes = False
    result = run_copy_tagging_request(
        approval, trigger_copy_tagging=True, execute_copy_tagging=True
    )
    assert result["summary"]["moved_operation_count"] == 1
    assert len(client.copy_calls) == 1
    assert client.tags[destination] == [{"Key": "ihv:sorting-status", "Value": "approved"}]
    assert client.deleted_keys == [source]


def test_replaced_destination_cannot_receive_verified_copy_receipt(monkeypatch):
    """A replacement between copy verification and receipt capture keeps the source."""
    source = "IHV_UPLOAD/_unsorted/source.jpg"
    destination = "IHV/SORTED/BLOCKS/H4/destination.jpg"
    client = _FakeManagedCopyClient({source: _source_payload()})
    original_list = client.list_objects_v2

    def replaced_before_list(**kwargs):
        if kwargs["Prefix"] == destination:
            client.objects[destination]["ETag"] = '"unrelated-replacement"'
        return original_list(**kwargs)

    monkeypatch.setattr(client, "list_objects_v2", replaced_before_list)
    _use_client(monkeypatch, client)
    result = run_copy_tagging_request(
        _single_operation_approval(source, destination),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )
    row = result["operations"][0]
    assert row["status"] == "failed"
    assert "destination changed before copy receipt" in row["error"]
    assert "verified_copy" not in row
    assert source in client.objects

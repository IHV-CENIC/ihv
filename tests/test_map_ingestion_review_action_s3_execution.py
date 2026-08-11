"""Tests for boto3-only review-action S3 execution and rollback behavior."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import boto3
from botocore.exceptions import ClientError

from map.ingestion import review_action_s3_config
from map.ingestion import review_action_s3_transport as s3_transport
from map.ingestion.review_action_copy_requests import run_copy_tagging_request
from map.ingestion.review_action_rollback_requests import run_rollback_request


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

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        """Return the configured object head or a boto3-style missing-key error."""

        del Bucket
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return dict(self.objects[Key])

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

    return {"ETag": f'"{etag}"', "ContentLength": size}


def _use_client(
    monkeypatch: Any,
    client: _FakeManagedCopyClient,
) -> list[str | None]:
    """Patch the sole review-action S3 owner and return captured endpoint values."""

    endpoints: list[str | None] = []

    def client_factory(endpoint_url: str | None) -> _FakeManagedCopyClient:
        """Record the endpoint sent to the client owner and return the test client."""

        endpoints.append(endpoint_url)
        return client

    monkeypatch.setattr(s3_transport, "review_action_s3_client", client_factory)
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
                "TaggingDirective": "REPLACE",
                "Tagging": "ihv%3Asorting-status=approved",
            },
        }
    ]
    assert client.deleted_keys == [source_key]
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


def test_review_action_s3_client_uses_bounded_timeout_config(monkeypatch) -> None:
    """Review-action boto3 clients should not inherit unbounded retry defaults."""

    captured: dict[str, object] = {}

    def fake_client(service_name: str, **kwargs: object) -> object:
        """Capture boto3 client configuration without creating a network client."""

        captured["service_name"] = service_name
        captured.update(kwargs)
        return object()

    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT", "7")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_READ_TIMEOUT", "180")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_RETRY_MODE", "standard")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS", "96")
    monkeypatch.setattr(s3_transport._THREAD_LOCAL, "s3_clients", {}, raising=False)
    monkeypatch.setattr(boto3, "client", fake_client)

    s3_transport.review_action_s3_client("https://s3.example.test")

    config = captured["config"]
    assert captured["service_name"] == "s3"
    assert captured["endpoint_url"] == "https://s3.example.test"
    assert config.connect_timeout == 7
    assert config.read_timeout == 180
    assert config.retries["max_attempts"] == 3
    assert config.retries["mode"] == "standard"
    assert config.max_pool_connections == 96
    assert config.s3["addressing_style"] == "path"

    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT", "0")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_READ_TIMEOUT", "not-a-number")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS", "-1")
    monkeypatch.delenv("MAP_REVIEW_ACTION_S3_RETRY_MODE")
    fallback_config = review_action_s3_config.python_s3_config()
    assert fallback_config.connect_timeout == 5
    assert fallback_config.read_timeout == 300
    assert fallback_config.retries["max_attempts"] == 5
    assert fallback_config.retries["mode"] == "adaptive"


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

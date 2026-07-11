"""Tests for review-action S3 execution and rollback behavior."""

from __future__ import annotations

import subprocess

from botocore.exceptions import ClientError

import map.ingestion.review_action_python_s3 as python_s3
from map.ingestion import review_action_s3_config
from map.ingestion.review_action_execution_reports import (
    run_copy_tagging_request,
    run_rollback_request,
)


def _single_operation_approval(
    source_key: str,
    destination_key: str,
    *,
    set_id: str = "m3m-2026-03-25-dji-001",
    size: int | None = None,
    source_etag: str = "etag-jpg",
) -> dict:
    """Build a minimal approved copy-operation payload for execution tests.

    Args:
        source_key: S3 key that the operation should copy from unsorted storage.
        destination_key: S3 key that the operation should copy into sorted storage.
        set_id: Review candidate identifier attached to the operation.
        size: Optional source size used by same-size duplicate and rerun checks.
        source_etag: Source ETag recorded in the approval payload.

    Returns:
        Approval payload accepted by ``run_copy_tagging_request``.
    """

    operation = {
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


def test_copy_tagging_execution_uses_s3_preflights(monkeypatch) -> None:
    """Executing copy/tagging should verify copies and delete accepted sources."""

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.example.test")
    calls: list[list[str]] = []
    copied_destinations: set[str] = set()
    deleted_sources: set[str] = set()
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG"

    def runner(args):
        """Record AWS CLI calls and fake copy/tagging preflight responses."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            if key in copied_destinations:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    '{"ETag": "etag-jpg", "ContentLength": 20}',
                    "",
                )
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "copy-object" in args:
            copied_destinations.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["moved_operation_count"] == 1
    assert any(
        "--endpoint-url" in call and "https://s3.example.test" in call for call in calls
    )
    assert any("copy-object" in call for call in calls)
    assert any("delete-object" in call and source_key in call for call in calls)
    assert result["operations"][0]["status"] == "moved"


def test_python_copy_tagging_uses_managed_copy(monkeypatch) -> None:
    """The boto3 runtime should use managed copy so large objects can multipart-copy."""

    monkeypatch.delenv("MAP_REVIEW_ACTION_S3_RUNTIME", raising=False)
    source_key = "IHV_UPLOAD/_unsorted/I360/VID_20251217_132916_00_019.insv"
    destination_key = (
        "IHV_UPLOAD/_sorted_data/BLOCKS/H4/2025-12-17/i360/"
        "20251217_132916_019/VID_20251217_132916_00_019.insv"
    )
    client = _FakeManagedCopyClient(source_key, source_etag="etag-jpg-10")
    monkeypatch.setattr(
        python_s3,
        "python_s3_client",
        lambda endpoint_url: client,
    )

    result = run_copy_tagging_request(
        _single_operation_approval(
            source_key,
            destination_key,
            size=20,
            source_etag="etag-jpg-10",
        ),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
    )

    assert result["summary"]["moved_operation_count"] == 1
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
    assert client.copy_object_calls == 0
    assert client.deleted_sources == [source_key]


def test_python_s3_client_uses_bounded_timeout_config(monkeypatch) -> None:
    """Review-action boto3 clients should not inherit unbounded retry defaults."""

    captured: dict[str, object] = {}

    def fake_client(service_name: str, **kwargs: object) -> object:
        captured["service_name"] = service_name
        captured.update(kwargs)
        return object()

    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT", "7")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_READ_TIMEOUT", "180")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_RETRY_MODE", "standard")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS", "96")
    monkeypatch.setattr(python_s3._THREAD_LOCAL, "s3_clients", {}, raising=False)

    import boto3

    monkeypatch.setattr(boto3, "client", fake_client)

    python_s3.python_s3_client("https://s3.example.test")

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


def test_copy_tagging_execution_treats_matching_destination_as_move_ready() -> None:
    """Reruns should delete the source when an earlier apply already copied it."""

    calls: list[list[str]] = []
    deleted_sources: set[str] = set()
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG"

    def runner(args):
        """Record AWS CLI calls and fake an existing matching destination."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    result = run_copy_tagging_request(
        _single_operation_approval(source_key, destination_key),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["moved_operation_count"] == 1
    assert not any("copy-object" in call for call in calls)
    assert any("delete-object" in call and source_key in call for call in calls)


def test_copy_tagging_execution_is_idempotent_after_source_move() -> None:
    """Reruns should succeed when the source is gone but the destination matches."""

    calls: list[list[str]] = []
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"

    def runner(args):
        """Record AWS CLI calls and fake an already-moved source object."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        return subprocess.CompletedProcess(args, 0, "{}", "")

    result = run_copy_tagging_request(
        _single_operation_approval(
            source_key,
            "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
            size=20,
        ),
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert result["summary"]["source_already_absent_operation_count"] == 1
    assert result["operations"][0]["source_delete_status"] == "already_absent"
    assert not any("delete-object" in call for call in calls)


def test_copy_tagging_deletes_duplicate_source_after_all_destinations() -> None:
    """Split-style duplicate source keys should be deleted once after every copy."""

    calls: list[list[str]] = []
    copied_destinations: set[str] = set()
    deleted_sources: set[str] = set()
    source_key = "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/DJI_20260325150238_0001_D.JPG"

    def runner(args):
        """Record AWS CLI calls for a duplicate-source move group."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key == source_key:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-jpg", "ContentLength": 20}',
                "",
            )
        if "head-object" in args:
            if key in copied_destinations:
                return subprocess.CompletedProcess(
                    args,
                    0,
                    '{"ETag": "etag-jpg", "ContentLength": 20}',
                    "",
                )
            return subprocess.CompletedProcess(args, 1, "", "not found")
        if "copy-object" in args:
            copied_destinations.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    approval = {
        "approval_candidates": [
            _single_operation_approval(
                source_key,
                "IHV_UPLOAD/_sorted_data/BLOCKS/H4/file.JPG",
                set_id="m3m-2026-03-25-dji-001-split-h4",
            )["approval_candidates"][0],
            _single_operation_approval(
                source_key,
                "IHV_UPLOAD/_sorted_data/BLOCKS/H5/file.JPG",
                set_id="m3m-2026-03-25-dji-001-split-h5",
            )["approval_candidates"][0],
        ]
    }

    result = run_copy_tagging_request(
        approval,
        trigger_copy_tagging=True,
        execute_copy_tagging=True,
        runner=runner,
    )

    copy_indexes = [index for index, call in enumerate(calls) if "copy-object" in call]
    delete_indexes = [index for index, call in enumerate(calls) if "delete-object" in call]
    assert result["summary"]["moved_operation_count"] == 2
    assert len(copy_indexes) == 2
    assert len(delete_indexes) == 1
    assert delete_indexes[0] > max(copy_indexes)


def test_copy_tagging_deletes_same_size_duplicate_destination_source() -> None:
    """Duplicate source folders can share one sorted destination with the same size."""

    calls: list[list[str]] = []
    deleted_sources: set[str] = set()
    primary_source = "IHV_UPLOAD/_unsorted/Mini/2026-1-8/DCIM/DJI_001/file.MP4"
    duplicate_source = "IHV_UPLOAD/_unsorted/Mini/2026-01-08/DCIM/DJI_001/file.MP4"
    destination_key = "IHV_UPLOAD/_sorted_data/BLOCKS/I/2026-01-08/mini/DJI_001/file.MP4"

    def runner(args):
        """Record AWS CLI calls for duplicate source folders targeting one destination."""

        calls.append(list(args))
        key = args[args.index("--key") + 1]
        if "head-object" in args and key in {primary_source, duplicate_source}:
            if key in deleted_sources:
                return subprocess.CompletedProcess(args, 1, "", "not found")
            etag = "etag-primary" if key == primary_source else "etag-duplicate"
            return subprocess.CompletedProcess(
                args,
                0,
                f'{{"ETag": "{etag}", "ContentLength": 100}}',
                "",
            )
        if "head-object" in args:
            return subprocess.CompletedProcess(
                args,
                0,
                '{"ETag": "etag-primary", "ContentLength": 100}',
                "",
            )
        if "delete-object" in args:
            deleted_sources.add(key)
            return subprocess.CompletedProcess(args, 0, "{}", "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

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
        runner=runner,
    )

    assert result["summary"]["moved_operation_count"] == 2
    assert result["summary"]["source_deleted_operation_count"] == 2
    assert {item["source_key"] for item in result["operations"]} == {
        primary_source,
        duplicate_source,
    }
    assert any(
        item.get("destination_state") == "existing_same_size_destination"
        for item in result["operations"]
    )
    assert any("delete-object" in call and duplicate_source in call for call in calls)


def test_rollback_execution_verifies_source_and_deletes_destination() -> None:
    """Executing rollback should verify source ETag before deleting destination copies."""

    calls: list[list[str]] = []

    def runner(args):
        """Record AWS CLI calls and fake rollback preflight responses."""

        calls.append(list(args))
        if "head-object" in args and "_unsorted/" in args[-1]:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "etag-jpg"}', "")
        if "head-object" in args:
            return subprocess.CompletedProcess(args, 0, '{"ETag": "dest-etag"}', "")
        return subprocess.CompletedProcess(args, 0, "{}", "")

    rollback = {
        "rollback_operations": [
            {
                "set_id": "m3m-2026-03-25-dji-001",
                "destination_uri": "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/file.JPG",
                "destination_key": "IHV_UPLOAD/_sorted_data/file.JPG",
                "source_key": (
                    "IHV_UPLOAD/_unsorted/M3M/DJI_202603251450_001/"
                    "DJI_20260325150238_0001_D.JPG"
                ),
                "source_etag": "etag-jpg",
            }
        ]
    }

    result = run_rollback_request(
        rollback,
        trigger_rollback=True,
        execute_rollback=True,
        runner=runner,
    )

    assert result["summary"]["executed_operation_count"] == 1
    assert any("delete-object" in call for call in calls)


class _FakeManagedCopyClient:
    """Small boto3-like S3 client for managed-copy execution tests."""

    def __init__(self, source_key: str, *, source_etag: str = "etag-jpg") -> None:
        self.objects = {
            source_key: {
                "ETag": f'"{source_etag}"',
                "ContentLength": 20,
            }
        }
        self.copy_calls: list[dict[str, object]] = []
        self.copy_object_calls = 0
        self.deleted_sources: list[str] = []

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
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

    def copy_object(self, **_kwargs: object) -> None:
        self.copy_object_calls += 1
        raise AssertionError("copy_object should not be used by the boto3 runtime")

    def delete_object(self, *, Bucket: str, Key: str) -> None:
        self.deleted_sources.append(Key)
        self.objects.pop(Key, None)

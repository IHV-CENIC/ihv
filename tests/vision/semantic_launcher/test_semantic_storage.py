"""Keep the optional record read and the checked upload of the launcher in one owner."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from vision.cvat.semantic_launcher import storage


class _Bucket:
    """Answer reads from stored bytes and record each upload."""

    def __init__(self, objects: dict[str, bytes], stored_length: int | None = None) -> None:
        self.objects = objects
        self.stored_length = stored_length
        self.uploads: list[tuple[str, dict[str, object]]] = []

    def get_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        if Key not in self.objects:
            code = "AccessDenied" if Key.startswith("private/") else "NoSuchKey"
            raise ClientError({"Error": {"Code": code}}, "GetObject")
        return {"Body": BytesIO(self.objects[Key])}

    def upload_file(self, path: str, bucket: str, key: str, **extra: object) -> None:
        self.objects[key] = Path(path).read_bytes()
        self.uploads.append((key, extra))

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, int]:
        length = len(self.objects[Key])
        return {"ContentLength": length if self.stored_length is None else self.stored_length}


def test_an_optional_record_is_none_only_when_the_object_is_missing() -> None:
    """Treat a missing record as absent, and stop on any other S3 error."""

    bucket = _Bucket({"run/manifest.json": b'{"streams": []}'})

    assert storage.read_optional_json(bucket, "run/manifest.json") == {"streams": []}
    assert storage.read_optional_json(bucket, "run/missing.json") is None
    with pytest.raises(ClientError):
        storage.read_optional_json(bucket, "private/manifest.json")


def test_a_checked_upload_returns_the_local_record(tmp_path: Path) -> None:
    """Publish the bytes, set a media type only when given, and return the local digest."""

    path = tmp_path / "segment.mp4"
    path.write_bytes(b"video")
    bucket = _Bucket({})

    assert storage.upload_checked(bucket, path, "run/a.mp4", content_type="video/mp4") == {
        "key": "run/a.mp4",
        "bytes": 5,
        "sha256": hashlib.sha256(b"video").hexdigest(),
    }
    storage.upload_checked(bucket, path, "run/b.zst")
    assert bucket.uploads == [
        ("run/a.mp4", {"ExtraArgs": {"ContentType": "video/mp4"}}),
        ("run/b.zst", {}),
    ]


def test_a_checked_upload_refuses_a_stored_object_of_another_length(tmp_path: Path) -> None:
    """Stop before any marker names an object whose stored length differs."""

    path = tmp_path / "dirt.zst"
    path.write_bytes(b"mask")

    with pytest.raises(ValueError, match="different byte count: run/dirt.zst"):
        storage.upload_checked(_Bucket({}, stored_length=3), path, "run/dirt.zst")

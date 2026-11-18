"""Server-owned S3 presigning and confirmation helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePath
from uuid import UUID
from typing import Any, Mapping, Protocol, TYPE_CHECKING

from map.field_capture.settings import S3Settings
from storage.s3.s3_client import S3ClientRuntime as _S3ClientRuntime
from storage.s3.s3_client import build_s3_client as _build_s3_client

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


class UploadValidationError(ValueError):
    """Raised when a requested upload cannot safely receive a presigned URL."""


@dataclass(frozen=True)
class PresignedUpload:
    """One short-lived PUT URL and the immutable object identity it targets."""

    url: str
    bucket: str
    object_key: str
    expires_in_seconds: int
    headers: dict[str, str]


class _MediaS3Client(Protocol):
    """S3 operations consumed by private media storage."""

    def generate_presigned_url(
        self, ClientMethod: str, *, Params: Mapping[str, Any], ExpiresIn: int, HttpMethod: str
    ) -> str:
        """Return a signed URL for one S3 operation."""
        ...

    def head_object(self, *, Bucket: str, Key: str) -> Mapping[str, Any]:
        """Return stored object metadata."""
        ...

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        """Download an object to a local filename."""
        ...


class S3Presigner:
    """Generate constrained S3 PUT URLs; callers never choose a raw object key."""

    def __init__(self, settings: S3Settings, client: _MediaS3Client | None = None) -> None:
        """Bind the store to its bucket settings, building a client when none is given.

        Args:
            settings: Bucket, prefix, and endpoint settings.
            client: Existing S3 client, injected so tests can supply a fake.
        """

        self._settings = settings
        self._client: _MediaS3Client = client or self._new_client()

    def create_upload(
        self,
        *,
        owner_id: str,
        parent_id: UUID,
        media_id: UUID,
        filename: str,
        content_type: str,
        content_length: int,
    ) -> PresignedUpload:
        """Create a PUT URL beneath an owner/session-scoped S3 prefix."""

        if content_length > self._settings.max_upload_bytes:
            raise UploadValidationError("upload exceeds FIELD_CAPTURE_MAX_UPLOAD_BYTES")
        if not _allowed_content_type(content_type):
            raise UploadValidationError("content_type must be an image, audio, or video type")
        safe_name = _safe_filename(filename)
        object_key = "/".join(
            (self._settings.upload_prefix, owner_id, str(parent_id), str(media_id), safe_name)
        )
        metadata = {
            "field-capture-owner": owner_id,
            "field-capture-media": str(media_id),
        }
        url = self._client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self._settings.bucket,
                "Key": object_key,
                "ContentType": content_type,
                "Metadata": metadata,
            },
            ExpiresIn=self._settings.presign_ttl_seconds,
            HttpMethod="PUT",
        )
        return PresignedUpload(
            url=str(url),
            bucket=self._settings.bucket,
            object_key=object_key,
            expires_in_seconds=self._settings.presign_ttl_seconds,
            headers={
                "Content-Type": content_type,
                **{f"x-amz-meta-{key}": value for key, value in metadata.items()},
            },
        )

    def object_matches_expected_size(self, bucket: str, object_key: str, size: int) -> bool:
        """Confirm that S3 contains the upload before enqueueing background work."""

        try:
            response = self._client.head_object(Bucket=bucket, Key=object_key)
        except Exception:
            return False
        return int(response.get("ContentLength", -1)) == size

    def create_download(self, bucket: str, object_key: str) -> str:
        """Create a short-lived GET URL only after the API checked record ownership."""

        return str(
            self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": object_key},
                ExpiresIn=self._settings.presign_ttl_seconds,
                HttpMethod="GET",
            )
        )

    def download_file(self, bucket: str, object_key: str, destination: Path) -> None:
        """Download a worker-owned object without generating a reusable client URL."""

        self._client.download_file(bucket, object_key, str(destination))

    def _new_client(self) -> S3Client:
        """Build the service client through the shared map S3 transport owner."""

        return _build_s3_client(
            _S3ClientRuntime(
                endpoint_url=self._settings.endpoint_url,
                region_name=self._settings.region,
                access_key_id=self._settings.access_key_id,
                secret_access_key=self._settings.secret_access_key,
                signature_version="s3v4",
            )
        )


def _safe_filename(value: str) -> str:
    """Reduce an uploaded name to a single safe file name.

    Only the final path component survives, and the dot forms and embedded null bytes
    are rejected, so an upload cannot direct the write outside its prefix.

    Raises:
        UploadValidationError: If nothing safe remains.
    """

    name = PurePath(value).name.strip()
    if not name or name in {".", ".."} or "\x00" in name:
        raise UploadValidationError("filename must be a single safe file name")
    return name


def _allowed_content_type(value: str) -> bool:
    """Report whether a content type is one of the accepted capture media families."""

    return value.startswith(("image/", "audio/", "video/"))

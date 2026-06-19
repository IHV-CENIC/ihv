"""Upload Kubernetes failure-log bundles to S3-compatible storage.

The Python-native failure-log capture path imports this module when the container image does
not include the AWS CLI. It keeps environment parsing, object-prefix construction, and SigV4
upload signing separate from Kubernetes API capture logic.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_ENDPOINT = "https://s3-west.nrp-nautilus.io"


def slugify_path_component(raw: str) -> str:
    """Return a stable filesystem and S3-prefix component.

    Args:
        raw: User, environment, or Kubernetes-provided path segment.

    Returns:
        A non-empty path component containing only alphanumerics, dots, underscores, and
        hyphens. Unsupported characters become hyphens.
    """

    cleaned = [
        character if character.isalnum() or character in "._-" else "-" for character in raw
    ]
    value = "".join(cleaned).strip("-")
    return value or "unknown"


@dataclass(frozen=True)
class S3Uploader:
    """Upload bundle artifacts to one S3-compatible bucket using SigV4.

    The uploader performs path-style ``PUT`` requests directly with ``urllib`` so
    Python-only jobs can persist diagnostics without carrying the AWS CLI or boto3.

    Attributes:
        endpoint_url: S3-compatible API origin.
        bucket: Destination bucket name.
        access_key_id: Access key included in the SigV4 credential scope.
        secret_access_key: Secret key used to derive request signatures.
        region: Region string included in the SigV4 credential scope.
    """

    endpoint_url: str
    bucket: str
    access_key_id: str
    secret_access_key: str
    region: str = "us-east-1"

    def upload_directory(self, directory: Path, prefix: str) -> None:
        """Upload every regular file beneath one local bundle directory.

        Args:
            directory: Local bundle root to walk recursively.
            prefix: Destination S3 object prefix without the bucket name.
        """

        for path in sorted(directory.rglob("*")):
            if path.is_file():
                relative_path = "/".join(path.relative_to(directory).parts)
                self.upload_file(path, f"{prefix.rstrip('/')}/{relative_path}")

    def upload_file(self, path: Path, object_key: str) -> None:
        """Upload one file with a path-style SigV4 ``PUT`` request.

        Args:
            path: Local file to read and upload.
            object_key: Destination object key relative to ``bucket``.

        Raises:
            OSError: If the local file cannot be read.
            urllib.error.URLError: If the S3-compatible endpoint cannot be reached.
            urllib.error.HTTPError: If the endpoint rejects the upload request.
        """

        payload = path.read_bytes()
        parsed = urllib.parse.urlparse(self.endpoint_url)
        host = parsed.netloc
        canonical_uri = f"/{self.bucket}/{urllib.parse.quote(object_key, safe='/')}"
        timestamp = datetime.now(timezone.utc)
        amz_date = timestamp.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = timestamp.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload).hexdigest()
        canonical_headers = (
            f"host:{host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            [
                "PUT",
                canonical_uri,
                "",
                canonical_headers,
                signed_headers,
                payload_hash,
            ]
        )
        credential_scope = f"{date_stamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                credential_scope,
                hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
            ]
        )
        signature = hmac.new(
            self._signing_key(date_stamp),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        authorization = (
            "AWS4-HMAC-SHA256 "
            f"Credential={self.access_key_id}/{credential_scope}, "
            f"SignedHeaders={signed_headers}, "
            f"Signature={signature}"
        )
        request = urllib.request.Request(
            url=f"{self.endpoint_url.rstrip('/')}{canonical_uri}",
            data=payload,
            method="PUT",
            headers={
                "Authorization": authorization,
                "Host": host,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
            },
        )
        with urllib.request.urlopen(request, timeout=60):
            return

    def _signing_key(self, date_stamp: str) -> bytes:
        """Return the derived AWS SigV4 signing key for one request date.

        Args:
            date_stamp: Request date formatted as ``YYYYMMDD``.

        Returns:
            Binary signing key for the configured region and S3 service scope.
        """

        key_date = hmac.new(
            ("AWS4" + self.secret_access_key).encode("utf-8"),
            date_stamp.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        key_region = hmac.new(key_date, self.region.encode("utf-8"), hashlib.sha256).digest()
        key_service = hmac.new(key_region, b"s3", hashlib.sha256).digest()
        return hmac.new(key_service, b"aws4_request", hashlib.sha256).digest()


@dataclass(frozen=True)
class FailureLogUploadSettings:
    """Environment-backed S3 upload settings for one failure-log bundle.

    Attributes:
        bucket: Destination bucket for uploaded diagnostic bundles.
        prefix: Logical prefix within the bucket, usually ``_logs``.
        endpoint_url: S3-compatible endpoint used by path-style requests.
        access_key_id: Access key for SigV4 uploads.
        secret_access_key: Secret key for SigV4 uploads.
        region: Region string included in SigV4 signatures.
    """

    bucket: str
    prefix: str
    endpoint_url: str
    access_key_id: str
    secret_access_key: str
    region: str

    @classmethod
    def from_environment(cls) -> "FailureLogUploadSettings":
        """Build S3 upload settings from the failure-logging environment.

        Returns:
            Settings populated from ``LOG_S3_*`` and AWS environment variables.
        """

        endpoint_url = (
            os.environ.get("LOG_S3_ENDPOINT_URL")
            or os.environ.get("S3_ENDPOINT_URL")
            or DEFAULT_ENDPOINT
        )
        return cls(
            bucket=os.environ.get("LOG_S3_BUCKET", "ihv-cenic"),
            prefix=os.environ.get("LOG_S3_PREFIX", "_logs"),
            endpoint_url=endpoint_url,
            access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", ""),
            secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", ""),
            region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        )

    def require_credentials(self) -> None:
        """Fail clearly when S3 credentials are missing.

        Raises:
            SystemExit: If either AWS access key or secret key is absent.
        """

        if not self.access_key_id or not self.secret_access_key:
            raise SystemExit(
                "Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY for S3 upload"
            )

    def object_prefix(
        self,
        resource_type: str,
        namespace: str,
        resource_name: str,
        timestamp: str,
    ) -> str:
        """Return the destination S3 object prefix for one persisted bundle.

        Args:
            resource_type: Kubernetes resource kind, such as ``job`` or ``statefulset``.
            namespace: Kubernetes namespace that owns the resource.
            resource_name: Resource name or pod name for pod-scoped captures.
            timestamp: UTC timestamp segment for this bundle.

        Returns:
            Bucket-relative object prefix using the canonical failure-log slug rules.
        """

        return "/".join(
            [
                self.prefix.strip("/"),
                slugify_path_component(resource_type),
                slugify_path_component(namespace),
                slugify_path_component(resource_name),
                timestamp,
            ]
        )

    def uploader(self) -> S3Uploader:
        """Create the configured S3 uploader.

        Returns:
            ``S3Uploader`` initialized with this settings object.
        """

        return S3Uploader(
            endpoint_url=self.endpoint_url,
            bucket=self.bucket,
            access_key_id=self.access_key_id,
            secret_access_key=self.secret_access_key,
            region=self.region,
        )

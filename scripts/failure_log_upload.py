"""Upload Kubernetes failure-log bundles with direct path-style SigV4 requests.

The Python-native failure-log persistence path imports this transport when its container image
does not include the AWS CLI or boto3. Environment parsing and canonical prefix construction
belong to ``failure_log_upload_settings``.
"""

from __future__ import annotations

import hashlib
import hmac
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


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


__all__ = ["S3Uploader"]

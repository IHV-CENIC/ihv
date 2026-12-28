"""Upload Kubernetes failure-log bundles with direct path-style SigV4 requests.

The Python-native failure-log persistence path imports this transport when its container image
does not include the AWS CLI or boto3. Environment parsing and canonical prefix construction
belong to ``failure_log_upload_settings``.

The failed-Job sweeper and the Prometheus alert capture publish their bundles with
:func:`publish_bundle`. Both write the same completion marker and receipt, so the alert capture
can reuse a bundle that the sweeper wrote.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from xml.etree import ElementTree


UPLOAD_ATTEMPTS = 3
# Each failure bundle writes this object last. A bundle without it is incomplete.
COMPLETION_MARKER = "capture-complete.json"
# A read of the archive gives up after this many seconds by default. The in-Pod capture keeps
# it short; the failed-Job sweeper allows more for its marker reads.
READ_TIMEOUT_SECONDS = 5.0
# A TLS EOF or a reset fails at once, so two more tries fit the helper's time limit. A timeout
# already uses 60 seconds, so it gets no retry.
_INSTANT_FAULTS = (ssl.SSLEOFError, ConnectionResetError)


class _ArchiveReadLimit(ValueError):
    """A stored response exceeds the supported archive size."""


class _NoReadRedirect(urllib.request.HTTPRedirectHandler):
    """Keep signed archive reads on the configured endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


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

        A TLS EOF or a reset connection gets two more signed attempts, after 1 and then 2
        seconds. The same bytes go to the same key, so a repeated ``PUT`` is safe.

        Raises:
            OSError: If the local file cannot be read, or a reset occurs on the last attempt.
            urllib.error.URLError: If the S3-compatible endpoint cannot be reached.
            urllib.error.HTTPError: If the endpoint rejects the upload request.
        """

        payload = path.read_bytes()
        for attempt in range(UPLOAD_ATTEMPTS):
            last = attempt == UPLOAD_ATTEMPTS - 1
            request = self._signed_request("PUT", object_key, payload=payload)
            try:
                with urllib.request.urlopen(request, timeout=60):
                    return
            except urllib.error.HTTPError as error:
                self._report_http_failure(error)
                raise
            except urllib.error.URLError as error:
                if last or not isinstance(error.reason, _INSTANT_FAULTS):
                    raise
            except _INSTANT_FAULTS:
                if last:
                    raise
            time.sleep(attempt + 1)

    def read_object(
        self, object_key: str, *, maximum: int, timeout: float = READ_TIMEOUT_SECONDS
    ) -> bytes | None:
        """Read a bounded archive object. Missing and oversized objects have no usable data.

        ``timeout`` bounds the connection and each socket read, in seconds.
        """
        try:
            return self._read(self._signed_request("GET", object_key), maximum, timeout)
        except _ArchiveReadLimit:
            return None
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            error.close()
            return None

    def list_prefixes(self, prefix: str, *, after: str | None = None) -> Iterator[str]:
        """Read direct children of one archive prefix through S3 pagination."""
        params = {"delimiter": "/", "list-type": "2", "prefix": prefix}
        if after is not None:
            params["start-after"] = after
        seen: set[str] = set()
        while True:
            request = self._signed_request("GET", "", params=params)
            raw = self._read(request, 2 * 1024**2)
            try:
                page = ElementTree.fromstring(raw)
            except ElementTree.ParseError as error:
                raise ValueError("The S3 prefix listing is invalid.") from error
            if page.tag.rsplit("}", 1)[-1] != "ListBucketResult":
                raise ValueError("The S3 prefix listing is invalid.")
            for entry in page.findall("{*}CommonPrefixes/{*}Prefix"):
                if entry.text is not None:
                    yield entry.text
            truncated = page.findtext("{*}IsTruncated")
            if truncated == "false":
                return
            token = page.findtext("{*}NextContinuationToken")
            if truncated != "true" or not token or token in seen:
                raise ValueError("The S3 prefix listing has an invalid continuation token.")
            params.pop("start-after", None)
            params["continuation-token"] = token
            seen.add(token)

    @staticmethod
    def _read(
        request: urllib.request.Request,
        maximum: int,
        timeout: float = READ_TIMEOUT_SECONDS,
    ) -> bytes:
        opener = urllib.request.build_opener(_NoReadRedirect())
        with opener.open(request, timeout=timeout) as response:
            content = response.read(maximum + 1)
        if len(content) > maximum:
            raise _ArchiveReadLimit("The S3 archive response exceeds the read limit.")
        return content

    def _signed_request(
        self,
        method: str,
        object_key: str,
        *,
        payload: bytes | None = None,
        params: dict[str, str] | None = None,
    ) -> urllib.request.Request:
        """Sign the exact path and canonical query used on the wire."""
        parsed = urllib.parse.urlparse(self.endpoint_url)
        host = parsed.netloc
        canonical_uri = f"/{self.bucket}"
        if object_key or method == "PUT":
            canonical_uri += f"/{urllib.parse.quote(object_key, safe='/')}"
        query = urllib.parse.urlencode(
            sorted((params or {}).items()), quote_via=urllib.parse.quote
        )
        timestamp = datetime.now(timezone.utc)
        amz_date = timestamp.strftime("%Y%m%dT%H%M%SZ")
        date_stamp = timestamp.strftime("%Y%m%d")
        payload_hash = hashlib.sha256(payload or b"").hexdigest()
        canonical_headers = (
            f"host:{host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{amz_date}\n"
        )
        signed_headers = "host;x-amz-content-sha256;x-amz-date"
        canonical_request = "\n".join(
            [
                method,
                canonical_uri,
                query,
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
        url = f"{self.endpoint_url.rstrip('/')}{canonical_uri}"
        if query:
            url += "?" + query
        return urllib.request.Request(
            url=url,
            data=payload,
            method=method,
            headers={
                "Authorization": authorization,
                "Host": host,
                "x-amz-content-sha256": payload_hash,
                "x-amz-date": amz_date,
            },
        )

    def _report_http_failure(self, error: urllib.error.HTTPError) -> None:
        """Report safe response fields without reading the body or replacing the error."""
        request_id = (
            error.headers.get("x-amz-request-id") if error.headers is not None else None
        )
        if (
            not isinstance(request_id, str)
            or not re.fullmatch(r"[A-Za-z0-9._:-]{1,192}", request_id)
            or any(
                secret and secret in request_id
                for secret in (self.access_key_id, self.secret_access_key)
            )
        ):
            request_id = None
        try:
            print(
                json.dumps(
                    {
                        "event": "failure_log_s3_upload_failed",
                        "http_status": error.code,
                        "request_id": request_id,
                    }
                ),
                file=sys.stderr,
                flush=True,
            )
        except (OSError, ValueError):
            pass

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


class BundleStore(Protocol):
    """The two uploads that :func:`publish_bundle` uses. :class:`S3Uploader` has them."""

    def upload_directory(self, directory: Path, prefix: str) -> None: ...

    def upload_file(self, path: Path, object_key: str) -> None: ...


def bundle_receipt(
    bucket: str, prefix: str, status: str = "resources_captured"
) -> dict[str, str]:
    """Return the completion receipt of the bundle at one prefix.

    Args:
        bucket: The archive bucket.
        prefix: The bundle prefix in the bucket, with or without a final ``/``.
        status: ``resources_captured``, or ``resource_missing_outcome_unknown`` when the
            workload was gone before the capture.

    Returns:
        The receipt that the completion marker holds.
    """

    return {"s3_prefix": f"s3://{bucket}/{prefix.rstrip('/')}/", "status": status}


def publish_bundle(
    store: BundleStore,
    directory: Path,
    prefix: str,
    receipt: dict[str, str],
    *,
    before_marker: Callable[[], object] = lambda: None,
) -> dict[str, str]:
    """Upload a bundle directory, then its completion marker.

    The marker goes last, so a reader that finds it knows that every bundle file is stored.

    Args:
        store: The destination of the uploads.
        directory: The local bundle. The marker file is written into it after the upload.
        prefix: The bundle prefix in the bucket, without a final ``/``.
        receipt: The marker contents, from :func:`bundle_receipt`.
        before_marker: Called after the bundle upload and before the marker upload.

    Returns:
        The receipt.
    """

    store.upload_directory(directory, prefix)
    marker = directory / COMPLETION_MARKER
    marker.write_text(json.dumps(receipt) + "\n")
    before_marker()
    store.upload_file(marker, f"{prefix}/{COMPLETION_MARKER}")
    return receipt


__all__ = [
    "COMPLETION_MARKER",
    "BundleStore",
    "S3Uploader",
    "bundle_receipt",
    "publish_bundle",
]

"""Resolve failure-log S3 settings and canonical object-prefix components.

The Python-native capture and Kubernetes API owners import this dependency-light module for
configuration and naming policy. Direct path-style request signing belongs to
``failure_log_upload``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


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

        endpoint_url = os.environ.get("LOG_S3_ENDPOINT_URL") or DEFAULT_ENDPOINT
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


__all__ = ["DEFAULT_ENDPOINT", "FailureLogUploadSettings", "slugify_path_component"]

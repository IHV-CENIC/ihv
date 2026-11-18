"""Load bounded upload-watcher settings from the Dagster daemon environment."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Mapping

from common.config.environment import bounded_int_env
from storage.s3.s3_uri import parse_s3_uri as _parse_s3_uri

_DEFAULT_MAX_OBJECTS = 5_000
_DEFAULT_SETTLE_SECONDS = 90
_DEFAULT_POLL_SECONDS = 15
_DEFAULT_COOLDOWN_SECONDS = 300
_DEFAULT_READY_MARKER_URI = "s3://ihv-cenic/IHV_UPLOAD/_watch/"


@dataclass(frozen=True)
class UploadWatcherSettings:
    """Define bounded marker scanning and queue-scaling configuration.

    Attributes:
        bucket: S3 bucket containing immutable ready markers.
        prefix: Marker prefix scanned by the watcher.
        max_objects: Maximum settled markers accepted in one complete scan.
        settle_seconds: Minimum marker age before the watcher treats it as complete.
        poll_seconds: Dagster sensor interval.
        cooldown_seconds: Queue-idle time before both workers scale to zero.
        namespace: Namespace containing the two field-capture Deployments.
    """

    bucket: str
    prefix: str
    max_objects: int
    settle_seconds: int
    poll_seconds: int
    cooldown_seconds: int
    namespace: str

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "UploadWatcherSettings":
        """Load the marker and queue-scaling contract from daemon configuration.

        Args:
            environ: Optional environment mapping for deterministic tests. The process
                environment is used when omitted.

        Returns:
            Validated deployment settings for one watcher instance.

        Raises:
            ValueError: If the marker URI or a bounded integer setting is invalid.
        """

        values = os.environ if environ is None else environ
        marker_uri = values.get("MAP_UPLOAD_WATCHER_URI", _DEFAULT_READY_MARKER_URI)
        try:
            bucket, prefix = _parse_s3_uri(
                marker_uri,
                preserve_trailing_slash=True,
            )
        except ValueError as exc:
            raise ValueError(
                "MAP_UPLOAD_WATCHER_URI must be an s3://bucket/prefix URI"
            ) from exc
        return cls(
            bucket=bucket,
            prefix=prefix,
            max_objects=bounded_int_env(
                "MAP_UPLOAD_WATCHER_MAX_OBJECTS",
                default=_DEFAULT_MAX_OBJECTS,
                minimum=1,
                maximum=50_000,
                environ=values,
            ),
            settle_seconds=bounded_int_env(
                "MAP_UPLOAD_WATCHER_SETTLE_SECONDS",
                default=_DEFAULT_SETTLE_SECONDS,
                minimum=0,
                maximum=3_600,
                environ=values,
            ),
            poll_seconds=bounded_int_env(
                "MAP_UPLOAD_WATCHER_POLL_SECONDS",
                default=_DEFAULT_POLL_SECONDS,
                minimum=5,
                maximum=300,
                environ=values,
            ),
            cooldown_seconds=bounded_int_env(
                "MAP_UPLOAD_WATCHER_COOLDOWN_SECONDS",
                default=_DEFAULT_COOLDOWN_SECONDS,
                minimum=0,
                maximum=3_600,
                environ=values,
            ),
            namespace=values.get("POD_NAMESPACE", "ihv-cenic").strip() or "ihv-cenic",
        )


__all__ = ["UploadWatcherSettings"]

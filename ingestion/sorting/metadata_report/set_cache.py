"""Define sorted per-set cache identity and delegate optional JSON transport.

This module retains the sorted metadata cache key and wrapped-report contract;
``ingestion.storage.report_artifacts`` owns best-effort local and S3 cache transport.
"""

from __future__ import annotations

from dataclasses import dataclass as _dataclass

import hashlib
import json
from typing import Any, Mapping, Protocol, Sequence

from ingestion.media.media_report_content_options import (
    MediaReportContentOptions as _MediaReportContentOptions,
    media_report_content_identity as _media_report_content_identity,
)
from ingestion.storage.report_artifacts import (
    ArtifactLocation as _ArtifactLocation,
    join_artifact_uri as _join_artifact_uri,
    read_optional_json_report as _read_optional_json_report,
    write_optional_json_report as _write_optional_json_report,
)
from ingestion.storage.s3_media_objects import S3MediaObject


# Bump when report semantics change, not only when the S3 object inventory changes.
SORTED_SET_REPORT_CACHE_SCHEMA_VERSION = 19


class _SortedSetReportCacheOptions(_MediaReportContentOptions, Protocol):
    """Subset of metadata-report options that affects per-set cache identity."""

    @property
    def uri(self) -> str: ...

    @property
    def embedded_gps_cache_root(self) -> str | None: ...

    @property
    def extractor_s3_temp_root(self) -> str | None: ...

    @property
    def exclude_derivative_outputs(self) -> bool: ...

    @property
    def max_extractor_input_bytes(self) -> int: ...

    @property
    def extractor_workers(self) -> int: ...

    @property
    def max_extractor_media_files(self) -> int: ...

    @property
    def set_report_cache_root(self) -> str | None: ...


@_dataclass(frozen=True)
class SortedSetReportCache:
    """Bind the identity inputs used throughout one per-set report build.

    Construction stores references without validation or I/O. Freezing applies
    to this binding; inventory and option values are read again by each method.

    Attributes:
        config: Extraction and cache-root options retained by reference.
        bucket: Source inventory bucket.
        sorted_prefix: Normalized source prefix.
        relative_parent: Set path relative to the source prefix.
        objects: Current inventory retained by reference, without a snapshot copy.
        boundary_revision: Boundary revision associated with this inspection.
    """

    config: _SortedSetReportCacheOptions
    bucket: str
    sorted_prefix: str
    relative_parent: str
    objects: Sequence[S3MediaObject]
    boundary_revision: str | None = None

    def load(self) -> dict[str, Any] | None:
        """Load a readable wrapped report for this scope's current identity.

        Returns:
            A shallow report dictionary, or ``None`` for disabled, missing,
            unreadable, or malformed cache entries.
        """

        cache_path = self.path()
        payload = _read_optional_json_report(cache_path)
        if payload is None:
            return None
        report = payload.get("report")
        return dict(report) if isinstance(report, Mapping) else None

    def write(self, report: Mapping[str, Any]) -> None:
        """Publish a wrapped report using this scope's current identity.

        Args:
            report: Per-set report shallow-copied into the cache envelope.

        Transport suppresses unavailable-cache ``OSError`` and ``RuntimeError``
        failures. Signature evaluation still occurs when caching is disabled.

        Raises:
            TypeError: If enabled-cache JSON contains an unsupported value.
            ValueError: If enabled-cache JSON contains circular references.
        """

        cache_path = self.path()
        _write_optional_json_report(
            cache_path,
            {
                "report": dict(report),
                "signature": self._signature(),
            },
        )

    def path(self) -> _ArtifactLocation | None:
        """Derive the current local or S3 path without reading cache contents.

        Returns:
            The identity-derived cache path, or ``None`` when caching is disabled.
            Disabled caching does not evaluate the inventory signature here.
        """

        if not self.config.set_report_cache_root:
            return None
        signature = self._signature()
        digest = hashlib.sha256(
            json.dumps(signature, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return _join_artifact_uri(self.config.set_report_cache_root, f"{digest}.json")

    def _signature(self) -> dict[str, Any]:
        """Build the current ordered inventory and option signature.

        Returns:
            The JSON-serializable identity envelope used by path
            hashing and cache publication. Inputs are read at each call.
        """

        return {
            "bucket": self.bucket,
            "objects": [
                {
                    "etag": item.etag,
                    "key": item.key,
                    "size": item.size,
                }
                for item in sorted(self.objects, key=lambda item: item.key)
            ],
            "options": {
                **_media_report_content_identity(
                    self.config, boundary_revision=self.boundary_revision
                ),
                "embedded_gps_cache_root": self.config.embedded_gps_cache_root,
                "extractor_s3_temp_root": self.config.extractor_s3_temp_root,
                "exclude_derivative_outputs": self.config.exclude_derivative_outputs,
                "max_extractor_input_bytes": self.config.max_extractor_input_bytes,
                "extractor_workers": self.config.extractor_workers,
                "max_extractor_media_files": self.config.max_extractor_media_files,
            },
            "relative_set_path": self.relative_parent,
            "sorted_prefix": self.sorted_prefix,
            "uri": self.config.uri,
            "version": SORTED_SET_REPORT_CACHE_SCHEMA_VERSION,
        }


__all__ = ["SORTED_SET_REPORT_CACHE_SCHEMA_VERSION", "SortedSetReportCache"]

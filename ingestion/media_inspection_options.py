"""Own media-inspection settings shared by map report entrypoints.

Sorted metadata and unsorted intake reports expose the same embedded-GPS and extractor
controls through command-line and Dagster adapters. This module keeps those defaults,
argument names, and adapter translations aligned without making either report contract own
the other workflow.
"""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Mapping as _Mapping
from dataclasses import dataclass as _dataclass
from typing import Any as _Any, TypedDict as _TypedDict


class _MediaInspectionOptionValues(_TypedDict):
    """Keyword values accepted by both report option contracts."""

    parse_embedded_gps_content: bool
    max_embedded_gps_files_per_set: int
    max_embedded_gps_sets: int
    max_embedded_gps_media_bytes: int
    embedded_gps_max_points: int
    embedded_gps_sample_every: int
    skip_embedded_gps_when_sidecar_points: bool
    embedded_gps_cache_root: str | None
    set_report_cache_root: str | None
    record_extractor_outputs: bool
    extractor_local_root: str | None
    max_extractor_output_bytes: int


@_dataclass(frozen=True)
class MediaInspectionOptions:
    """Configure embedded-GPS and bounded extractor work shared by media reports.

    Attributes:
        parse_embedded_gps_content: Whether eligible media files are inspected for GPS.
        max_embedded_gps_files_per_set: Per-set GPS extraction cap; zero is unlimited.
        max_embedded_gps_sets: Report-wide GPS set cap; zero is unlimited.
        max_embedded_gps_media_bytes: Largest media object eligible for GPS extraction; zero
            is unlimited.
        embedded_gps_max_points: Maximum serialized GPS points per media file.
        embedded_gps_sample_every: Source-point sampling interval.
        skip_embedded_gps_when_sidecar_points: Whether sidecar GPS suppresses embedded GPS.
        embedded_gps_cache_root: Optional local or S3 embedded-GPS cache root.
        set_report_cache_root: Optional local or S3 per-set report cache root.
        record_extractor_outputs: Whether bounded extractor outputs are attached to records.
        extractor_local_root: Optional mounted root mirroring S3 object keys.
        max_extractor_output_bytes: Maximum persisted text from each extractor result.
    """

    parse_embedded_gps_content: bool = False
    max_embedded_gps_files_per_set: int = 0
    max_embedded_gps_sets: int = 0
    max_embedded_gps_media_bytes: int = 0
    embedded_gps_max_points: int = 500
    embedded_gps_sample_every: int = 1
    skip_embedded_gps_when_sidecar_points: bool = True
    embedded_gps_cache_root: str | None = None
    set_report_cache_root: str | None = None
    record_extractor_outputs: bool = False
    extractor_local_root: str | None = None
    max_extractor_output_bytes: int = 64_000

    @classmethod
    def from_cli_namespace(cls, args: _argparse.Namespace) -> MediaInspectionOptions:
        """Build shared report settings from parsed command-line arguments.

        Args:
            args: Namespace produced by a parser using
                :func:`add_media_inspection_arguments`.

        Returns:
            Shared media-inspection settings with the sidecar override converted to the
            report contract's skip policy.
        """

        return cls(
            parse_embedded_gps_content=args.parse_embedded_gps,
            max_embedded_gps_files_per_set=args.max_embedded_gps_files_per_set,
            max_embedded_gps_sets=args.max_embedded_gps_sets,
            max_embedded_gps_media_bytes=args.max_embedded_gps_media_bytes,
            embedded_gps_max_points=args.embedded_gps_max_points,
            embedded_gps_sample_every=args.embedded_gps_sample_every,
            skip_embedded_gps_when_sidecar_points=(
                not args.extract_embedded_gps_with_sidecars
            ),
            embedded_gps_cache_root=args.embedded_gps_cache_root,
            set_report_cache_root=args.set_report_cache_root,
            record_extractor_outputs=args.record_extractor_outputs,
            extractor_local_root=args.extractor_local_root,
            max_extractor_output_bytes=args.max_extractor_output_bytes,
        )

    @classmethod
    def from_mapping(cls, config: _Mapping[str, _Any]) -> MediaInspectionOptions:
        """Build shared report settings from a Dagster-style configuration mapping.

        Args:
            config: Mapping containing optional media-inspection values.

        Returns:
            Shared settings with the established report defaults applied to missing values.
        """

        return cls(
            parse_embedded_gps_content=config.get("parse_embedded_gps_content", False),
            max_embedded_gps_files_per_set=config.get(
                "max_embedded_gps_files_per_set",
                0,
            ),
            max_embedded_gps_sets=config.get("max_embedded_gps_sets", 0),
            max_embedded_gps_media_bytes=config.get("max_embedded_gps_media_bytes", 0),
            embedded_gps_max_points=config.get("embedded_gps_max_points", 500),
            embedded_gps_sample_every=config.get("embedded_gps_sample_every", 1),
            skip_embedded_gps_when_sidecar_points=config.get(
                "skip_embedded_gps_when_sidecar_points",
                True,
            ),
            embedded_gps_cache_root=config.get("embedded_gps_cache_root") or None,
            set_report_cache_root=config.get("set_report_cache_root") or None,
            record_extractor_outputs=config.get("record_extractor_outputs", False),
            extractor_local_root=config.get("extractor_local_root") or None,
            max_extractor_output_bytes=config.get("max_extractor_output_bytes", 64_000),
        )

    def as_kwargs(self) -> _MediaInspectionOptionValues:
        """Return explicit keyword values for either concrete report option contract."""

        return {
            "parse_embedded_gps_content": self.parse_embedded_gps_content,
            "max_embedded_gps_files_per_set": self.max_embedded_gps_files_per_set,
            "max_embedded_gps_sets": self.max_embedded_gps_sets,
            "max_embedded_gps_media_bytes": self.max_embedded_gps_media_bytes,
            "embedded_gps_max_points": self.embedded_gps_max_points,
            "embedded_gps_sample_every": self.embedded_gps_sample_every,
            "skip_embedded_gps_when_sidecar_points": (
                self.skip_embedded_gps_when_sidecar_points
            ),
            "embedded_gps_cache_root": self.embedded_gps_cache_root,
            "set_report_cache_root": self.set_report_cache_root,
            "record_extractor_outputs": self.record_extractor_outputs,
            "extractor_local_root": self.extractor_local_root,
            "max_extractor_output_bytes": self.max_extractor_output_bytes,
        }


def add_media_inspection_arguments(parser: _argparse.ArgumentParser) -> None:
    """Register shared embedded-GPS, cache, and extractor command-line arguments.

    Args:
        parser: Sorted or unsorted report parser to extend.
    """

    parser.add_argument(
        "--parse-embedded-gps",
        action="store_true",
        help="Extract embedded GPS from eligible media files.",
    )
    parser.add_argument("--max-embedded-gps-files-per-set", type=int, default=0)
    parser.add_argument("--max-embedded-gps-sets", type=int, default=0)
    parser.add_argument("--max-embedded-gps-media-bytes", type=int, default=0)
    parser.add_argument("--embedded-gps-max-points", type=int, default=500)
    parser.add_argument("--embedded-gps-sample-every", type=int, default=1)
    parser.add_argument(
        "--extract-embedded-gps-with-sidecars",
        action="store_true",
        help="Inspect embedded GPS even when sidecar GPS points are present.",
    )
    parser.add_argument("--embedded-gps-cache-root")
    parser.add_argument("--set-report-cache-root")
    parser.add_argument("--record-extractor-outputs", action="store_true")
    parser.add_argument("--extractor-local-root")
    parser.add_argument("--max-extractor-output-bytes", type=int, default=64_000)


__all__ = ["MediaInspectionOptions", "add_media_inspection_arguments"]

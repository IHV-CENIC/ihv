"""Attach bounded metadata-extractor records to report file collections.

Complete per-object execution belongs to ``ingestion.media.extractor_object_recording``.
Pure per-report aggregation belongs to ``ingestion.media.extractor_output_summary``. Immutable
settings and injectable callback types belong to
``ingestion.media.extractor_recording_config``.
This module owns threaded attachment of resulting records to report file payloads.
"""

from __future__ import annotations

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ingestion.media.extractor_object_recording import (
    extractor_outputs_for_key as _extractor_outputs_for_key,
)
from ingestion.media.extractor_recording_config import (
    ExtractorOutputConfig as _ExtractorOutputConfig,
)


def attach_extractor_outputs(
    bucket: str,
    files: list[dict[str, Any]],
    *,
    config: _ExtractorOutputConfig,
    workers: int,
) -> None:
    """Attach bounded parallel extractor results to eligible file records.

    Args:
        bucket: S3 bucket containing the input objects.
        files: Mutable intake file records with optional extraction requirements.
        config: Enabled extractor recording settings.
        workers: Maximum number of files to process concurrently.

    Side Effects:
        Adds ``extractor_outputs`` to eligible file records that yield one or more results.
    """

    candidates = [item for item in files if item.get("extraction_requirements")]
    if not candidates:
        return

    def extract(item: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Return the extractor outputs one inventory item requires."""

        size = item.get("size")
        return _extractor_outputs_for_key(
            str(item["key"]),
            item.get("extraction_requirements") or [],
            config,
            bucket=bucket,
            size=int(size) if size is not None else None,
        )

    with ThreadPoolExecutor(max_workers=max(1, workers)) as executor:
        outputs_by_file = list(executor.map(extract, candidates))
    for item, outputs in zip(candidates, outputs_by_file, strict=True):
        if outputs:
            item["extractor_outputs"] = outputs


__all__ = ["attach_extractor_outputs"]

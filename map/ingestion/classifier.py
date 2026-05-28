"""Classify discovered sorted-media sets into map asset classes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from map.ingestion.s3_scanner import SortedMediaSet
from map.ingestion.sorted_paths import parse_sorted_set_path

I360_EXTENSIONS = {".insv", ".lrv"}
VIDEO_EXTENSIONS = {".mp4", ".mov"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".dng"}
RASTER_EXTENSIONS = {".tif", ".tiff"}
THREE_D_EXTENSIONS = {".ply", ".las", ".laz", ".splat", ".ksplat"}
MULTISPECTRAL_TOKENS = ("_ms_", "_nir", "_re", "multispectral")


@dataclass(frozen=True)
class MediaClassification:
    """Classification result for a discovered sorted-media set.

    Attributes:
        asset_class: Normalized asset-class label to emit for the set.
        modality: Human-readable modality for downstream consumers.
        confidence: Confidence level for the classification decision.
        reasons: Optional review notes explaining low-confidence or fallback decisions.
    """

    asset_class: str
    modality: str
    confidence: str
    reasons: tuple[str, ...] = ()


def classify_sorted_media_set(media_set: SortedMediaSet) -> MediaClassification:
    """Classify a sorted-media set from path fields and sampled object names.

    Args:
        media_set: Sorted-media set with relative path metadata and representative sample keys.

    Returns:
        A ``MediaClassification`` describing the inferred asset class, modality, and confidence
        level for the set.
    """

    parts = parse_sorted_set_path(media_set.relative_set_path)
    names = [Path(key).name.lower() for key in media_set.sample_keys]
    suffixes = {Path(name).suffix.lower() for name in names}
    source = (parts.source or "").lower()
    joined_names = " ".join(names)

    if source == "i360" or suffixes & I360_EXTENSIONS:
        return MediaClassification("i360_row_video", "i360", "high")
    if suffixes & THREE_D_EXTENSIONS:
        return MediaClassification("derived_3d_asset", "3d", "high")
    if _looks_multispectral(source, joined_names, suffixes):
        return MediaClassification("drone_multispectral", "multispectral", "high")
    if suffixes & VIDEO_EXTENSIONS:
        return MediaClassification("drone_rgb_video", "video", "medium")
    if suffixes & (IMAGE_EXTENSIONS | RASTER_EXTENSIONS):
        return MediaClassification("drone_rgb_image", "rgb", "medium")

    reasons = list(parts.review_notes)
    reasons.append("could not classify media set from source or sampled object names")
    return MediaClassification("drone_rgb_image", "rgb", "needs_review", tuple(reasons))


def _looks_multispectral(source: str, joined_names: str, suffixes: set[str]) -> bool:
    """Return whether a set looks like multispectral drone imagery.

    Args:
        source: Lowercased source token parsed from the sorted path.
        joined_names: Lowercased sample object names joined into one string for token checks.
        suffixes: File suffixes observed in the sampled object names.

    Returns:
        ``True`` when the source and sampled files match the expected multispectral pattern;
        otherwise ``False``.
    """
    if source != "m3m":
        return False
    if not suffixes & RASTER_EXTENSIONS:
        return False
    return any(token in joined_names for token in MULTISPECTRAL_TOKENS)

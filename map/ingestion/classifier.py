"""Classify discovered sorted-media sets into map asset classes."""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from pathlib import Path

from map.ingestion.s3_scanner import SortedMediaSet
from map.ingestion.sorted_paths import parse_sorted_set_path

I360_EXTENSIONS = {".insv", ".lrv"}
VIDEO_EXTENSIONS = {".lrf", ".mp4", ".mov"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".dng"}
RASTER_EXTENSIONS = {".tif", ".tiff"}
THREE_D_EXTENSIONS = {".ply", ".las", ".laz", ".splat", ".ksplat"}
COLMAP_MODEL_EXTENSIONS = {".bin", ".db", ".ini"}
MULTISPECTRAL_TOKENS = ("_ms_", "_nir", "_re", "multispectral")


@dataclass(frozen=True)
class MediaClassification:
    """Classification result for a discovered sorted-media set.

    Attributes:
        asset_class: Normalized asset-class label to emit for the set.
        modality: Human-readable modality for downstream consumers.
        confidence: Confidence level for the classification decision.
        reasons: Optional review notes explaining low-confidence or defaulted decisions.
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
    return classify_media_signals(
        source=source,
        joined_names=" ".join([media_set.relative_set_path.lower(), *names]),
        suffixes=suffixes,
        i360_sources={"i360"},
        review_reasons=parts.review_notes,
        unknown_reason="could not classify media set from source or sampled object names",
    )


def classify_media_signals(
    *,
    source: str,
    joined_names: str,
    suffixes: Collection[str],
    i360_sources: Collection[str] = (),
    known_rgb_sources: Collection[str] | None = None,
    review_reasons: Iterable[str] = (),
    unknown_video_reason: str = "video source could not be confidently assigned",
    unknown_image_reason: str = "image source could not be confidently assigned",
    unknown_reason: str = "could not classify media set from source or sampled object names",
) -> MediaClassification:
    """Classify media from source hints, filenames, and observed suffixes.

    Args:
        source: Lowercased source token for the set being classified.
        joined_names: Lowercased file names joined into one string for token checks.
        suffixes: Observed lowercased file suffixes for the set.
        i360_sources: Source tokens that should force i360 classification.
        known_rgb_sources: Source tokens that should keep RGB image/video results at medium
            confidence. When ``None``, any matching RGB/video suffix is accepted at medium
            confidence.
        review_reasons: Existing review notes to carry into the unknown fallback case.
        unknown_video_reason: Reason to append when video suffixes are present but the source
            is not trusted for medium-confidence RGB video classification.
        unknown_image_reason: Reason to append when image/raster suffixes are present but the
            source is not trusted for medium-confidence RGB image classification.
        unknown_reason: Final fallback reason when the set cannot be classified at all.

    Returns:
        The normalized media classification result.
    """

    normalized_suffixes = set(suffixes)

    if source in i360_sources or normalized_suffixes & I360_EXTENSIONS:
        return MediaClassification("i360_row_video", "i360", "high")
    if normalized_suffixes & THREE_D_EXTENSIONS or _looks_colmap_model(
        source,
        joined_names,
        normalized_suffixes,
    ):
        return MediaClassification("derived_3d_asset", "3d", "high")
    if _looks_multispectral(source, joined_names, normalized_suffixes):
        return MediaClassification("drone_multispectral", "multispectral", "high")
    if normalized_suffixes & VIDEO_EXTENSIONS:
        return _classify_rgb_media(
            asset_class="drone_rgb_video",
            modality="video",
            source=source,
            known_rgb_sources=known_rgb_sources,
            unknown_reason=unknown_video_reason,
        )
    if normalized_suffixes & (IMAGE_EXTENSIONS | RASTER_EXTENSIONS):
        return _classify_rgb_media(
            asset_class="drone_rgb_image",
            modality="rgb",
            source=source,
            known_rgb_sources=known_rgb_sources,
            unknown_reason=unknown_image_reason,
        )

    reasons = list(review_reasons)
    reasons.append(unknown_reason)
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


def _looks_colmap_model(source: str, joined_names: str, suffixes: set[str]) -> bool:
    """Return whether a set looks like a COLMAP sparse 3D model folder."""

    if not suffixes & COLMAP_MODEL_EXTENSIONS:
        return False
    return source == "sparse" or "sparse" in joined_names


def _classify_rgb_media(
    *,
    asset_class: str,
    modality: str,
    source: str,
    known_rgb_sources: Collection[str] | None,
    unknown_reason: str,
) -> MediaClassification:
    """Classify RGB image/video media with optional source-based confidence gating."""

    if known_rgb_sources is None or source in known_rgb_sources:
        return MediaClassification(asset_class, modality, "medium")
    return MediaClassification(asset_class, modality, "needs_review", (unknown_reason,))

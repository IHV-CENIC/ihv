"""Summarize selected ODM source headers and bind their report to publication.

The ODM metadata image receives a self-contained Python script because it does not contain
the map ingestion package. The Dagster runtime validates that script's uploaded result against
the source-byte manifest before adding it to public product metadata.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping
from typing import Any

from ingestion.review_action_s3_transport import review_action_s3_client
from storage.s3_uri import parse_s3_uri

RTK_SUMMARY_NAME = "odm-source-rtk-summary.json"
SOURCE_MANIFEST_NAME = "odm-metadata-source-sha256.json"
RTK_FIXED_FLAG = 50
RTK_FLOAT_FLAG = 34


class SourceRtkSummaryError(ValueError):
    """Report missing or mismatched source-position evidence."""


def rtk_summary_script() -> str:
    """Return the bounded, standard-library-only source XMP summary script.

    The caller provides ``images``, ``photos``, ``rows``, ``root``, and ``asset_class``.
    Each header read stops at 1 MiB. Missing or malformed XMP counts as unknown evidence.
    """

    return (
        f"RTK_FIXED_FLAG = {RTK_FIXED_FLAG}\n"
        f"RTK_FLOAT_FLAG = {RTK_FLOAT_FLAG}\n"
        f"RTK_SUMMARY_NAME = {RTK_SUMMARY_NAME!r}\n"
        + """import math
import xml.etree.ElementTree as ET
from collections import Counter

def _rtk_xmp_tags(path):
    with path.open('rb') as stream:
        header = stream.read(1024 * 1024)
    start = header.find(b'<x:xmpmeta')
    end_tag = b'</x:xmpmeta>'
    end = header.find(end_tag, start) if start >= 0 else -1
    if end < 0:
        return None
    try:
        xmp = ET.fromstring(header[start:end + len(end_tag)])
    except ET.ParseError:
        return None
    tags = {}
    for element in xmp.iter():
        for key, value in element.attrib.items():
            name = key.rsplit('}', 1)[-1]
            if name in {'RtkFlag', 'RtkDiffAge'}:
                tags[name] = value
        name = element.tag.rsplit('}', 1)[-1]
        if name in {'RtkFlag', 'RtkDiffAge'} and element.text:
            tags[name] = element.text.strip()
    return tags

flag_counts = Counter()
solution_counts = Counter({'fixed': 0, 'float': 0, 'unknown': 0})
ages = []
xmp_count = 0
for relative_path, _size, _digest in rows:
    tags = _rtk_xmp_tags(images / relative_path)
    if tags is not None:
        xmp_count += 1
    try:
        flag = int((tags or {}).get('RtkFlag'))
    except (TypeError, ValueError):
        flag = None
    if flag is not None:
        flag_counts[str(flag)] += 1
    solution_counts[
        'fixed' if flag == RTK_FIXED_FLAG else
        'float' if flag == RTK_FLOAT_FLAG else 'unknown'
    ] += 1
    try:
        age = float((tags or {}).get('RtkDiffAge'))
    except (TypeError, ValueError):
        age = None
    if age is not None and math.isfinite(age) and age >= 0:
        ages.append(age)

rtk_summary = {
    'schema': 1,
    'asset_class': asset_class,
    'photo_count': len(photos),
    'header_read_limit_bytes': 1024 * 1024,
    'xmp_header_count': xmp_count,
    'rtk_flag_counts': dict(sorted(flag_counts.items())),
    'solution_counts': dict(solution_counts),
    'correction_age_seconds': {
        'known_count': len(ages),
        'unknown_count': len(photos) - len(ages),
        'above_10_count': sum(age > 10 for age in ages),
        'min': min(ages) if ages else None,
        'max': max(ages) if ages else None,
    },
    'position_review_required': bool(
        solution_counts['float'] or solution_counts['unknown'] or any(age > 10 for age in ages)
    ),
}
rtk_path = root / RTK_SUMMARY_NAME
rtk_path.write_text(json.dumps(rtk_summary, sort_keys=True, separators=(',', ':')))
"""
    )


def bind_published_rtk_summary(
    plan: Mapping[str, Any],
    *,
    bytes_loader: Callable[[str], bytes] | None = None,
) -> dict[str, Any]:
    """Add a verified source RTK summary to one planned public product.

    Args:
        plan: Sorted ODM plan with exactly one orthomosaic product.
        bytes_loader: Optional bounded artifact reader for tests.

    Returns:
        A copy of the plan with source evidence in product processing metadata.

    Raises:
        SourceRtkSummaryError: If a required artifact is missing or fails validation.
    """

    result = copy.deepcopy(dict(plan))
    products = result.get("orthomosaic_products")
    if not isinstance(products, list) or len(products) != 1:
        raise SourceRtkSummaryError("ODM plan must contain one orthomosaic product")
    product = products[0]
    storage_uri = product.get("storage_uri")
    if not isinstance(storage_uri, str) or not storage_uri.endswith("/odm_orthophoto.cog.tif"):
        raise SourceRtkSummaryError("ODM product has no expected published COG URI")
    prefix = storage_uri.removesuffix("/odm_orthophoto.cog.tif") + "/derivatives/odm/"
    summary_uri = prefix + RTK_SUMMARY_NAME
    manifest_uri = prefix + SOURCE_MANIFEST_NAME
    load = bytes_loader or _load_published_artifact
    try:
        summary_raw = load(summary_uri)
        manifest_raw = load(manifest_uri)
        summary = json.loads(summary_raw)
        manifest = json.loads(manifest_raw)
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise SourceRtkSummaryError("ODM source RTK artifacts are unavailable") from error
    _validate_summary(summary, manifest, summary_raw, product)
    evidence = dict(summary)
    evidence["evidence_uri"] = summary_uri
    evidence["source_manifest_sha256"] = hashlib.sha256(manifest_raw).hexdigest()
    product.setdefault("processing_metadata", {})["source_rtk_summary"] = evidence
    return result


def position_review_hold_reason(entry: Mapping[str, Any], product: Mapping[str, Any]) -> str:
    """Return the publication hold for a flagged source without a matching review.

    A review approves visual use only. It cannot establish absolute accuracy.
    """

    metadata = product.get("processing_metadata")
    evidence = metadata.get("source_rtk_summary") if isinstance(metadata, Mapping) else None
    if not isinstance(evidence, Mapping):
        return "source_rtk_summary_unavailable"
    if not evidence.get("position_review_required"):
        return ""
    review = entry.get("position_review")
    if not isinstance(review, Mapping):
        return "source_position_review_required"
    if review.get("source_manifest_sha256") != evidence.get("source_manifest_sha256"):
        return "source_position_review_stale"
    if review.get("position_conflict_observed") is True or review.get("status") == "hold":
        return "source_position_conflict_hold"
    if (
        review.get("status") != "approved_for_visual_publication"
        or review.get("intended_use") != "visual"
        or review.get("position_conflict_observed") is not False
        or not str(review.get("reviewed_by") or "").strip()
        or not str(review.get("reviewed_at") or "").strip()
        or not str(review.get("note") or "").strip()
    ):
        return "source_position_review_required"
    return ""


def _load_published_artifact(uri: str) -> bytes:
    """Read one bounded source-evidence artifact from the published workspace."""

    bucket, key = parse_s3_uri(uri)
    limit = 16 * 1024 * 1024 if key.endswith(SOURCE_MANIFEST_NAME) else 512 * 1024
    try:
        body = review_action_s3_client(None).get_object(Bucket=bucket, Key=key)["Body"]
        try:
            raw = body.read(limit + 1)
        finally:
            body.close()
    except Exception as error:
        raise SourceRtkSummaryError("ODM source RTK artifact read failed") from error
    if len(raw) > limit:
        raise SourceRtkSummaryError("ODM source RTK artifact exceeds its size limit")
    return raw


def _validate_summary(
    summary: Any, manifest: Any, summary_raw: bytes, product: Mapping[str, Any]
) -> None:
    """Require matching selected-source counts and the preflight digest."""

    if not isinstance(summary, dict) or not isinstance(manifest, dict):
        raise SourceRtkSummaryError("ODM source RTK artifacts are not JSON objects")
    count = manifest.get("photos")
    if (
        manifest.get("schema") != 1
        or type(count) is not int
        or count <= 0
        or not re.fullmatch(r"[0-9a-f]{64}", str(manifest.get("cache_sha256")))
        or manifest.get("rtk_summary_sha256") != hashlib.sha256(summary_raw).hexdigest()
    ):
        raise SourceRtkSummaryError(
            "ODM source RTK summary does not match the source manifest"
        )
    solutions = summary.get("solution_counts")
    ages = summary.get("correction_age_seconds")
    flags = summary.get("rtk_flag_counts")
    xmp_count = summary.get("xmp_header_count")
    solution_keys = ("fixed", "float", "unknown")
    age_keys = ("known_count", "unknown_count", "above_10_count")
    if (
        summary.get("schema") != 1
        or summary.get("photo_count") != count
        or summary.get("asset_class") != product.get("source_asset_class")
        or summary.get("header_read_limit_bytes") != 1024 * 1024
        or type(xmp_count) is not int
        or not 0 <= xmp_count <= count
        or not isinstance(solutions, dict)
        or not isinstance(ages, dict)
        or not isinstance(flags, dict)
        or any(
            type(solutions.get(key)) is not int or solutions[key] < 0 for key in solution_keys
        )
        or sum(solutions[key] for key in solution_keys) != count
        or any(type(ages.get(key)) is not int or ages[key] < 0 for key in age_keys)
        or ages["known_count"] + ages["unknown_count"] != count
        or ages["above_10_count"] > ages["known_count"]
        or ages["known_count"] > xmp_count
        or solutions["fixed"] + solutions["float"] > xmp_count
        or any(
            not re.fullmatch(r"-?\d+", str(flag)) or type(value) is not int or value < 0
            for flag, value in flags.items()
        )
        or sum(flags.values()) > xmp_count
        or flags.get(str(RTK_FIXED_FLAG), 0) != solutions["fixed"]
        or flags.get(str(RTK_FLOAT_FLAG), 0) != solutions["float"]
        or summary.get("position_review_required")
        is not bool(solutions["float"] or solutions["unknown"] or ages["above_10_count"])
    ):
        raise SourceRtkSummaryError("ODM source RTK summary has invalid counts")
    lower = ages.get("min")
    upper = ages.get("max")
    if ages["known_count"] == 0:
        valid_range = lower is None and upper is None
    else:
        valid_range = (
            isinstance(lower, (int, float))
            and not isinstance(lower, bool)
            and isinstance(upper, (int, float))
            and not isinstance(upper, bool)
            and math.isfinite(lower)
            and math.isfinite(upper)
            and 0 <= lower <= upper
            and (ages["above_10_count"] == 0 or upper > 10)
        )
    if not valid_range:
        raise SourceRtkSummaryError("ODM source RTK summary has invalid age range")


__all__ = [
    "RTK_SUMMARY_NAME",
    "SOURCE_MANIFEST_NAME",
    "SourceRtkSummaryError",
    "bind_published_rtk_summary",
    "position_review_hold_reason",
    "rtk_summary_script",
]

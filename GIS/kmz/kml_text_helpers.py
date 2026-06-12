"""Shared KML text-cleaning and regex helpers for malformed placemark payloads."""

from __future__ import annotations

import html
import re
from typing import Any

from GIS.scripts.text_normalization import normalize_text

PLACEMARK_RE = re.compile(r"<Placemark\b.*?</Placemark>", re.DOTALL)
TAG_CONTENT_TEMPLATE = "<{tag}>(.*?)</{tag}>"
HTML_TAG_RE = re.compile(r"<[^>]+>")
FIX_QUALITY_RE = re.compile(r"(?:^|\b)FIX QUALITY:\s*(.+)$", re.IGNORECASE)
FIX_METADATA_SPLIT_RE = r"\b(?:EUID|Device Name|Block|Label|Slope|Fix Quality):"
EUID_RE = re.compile(r"\beuid\s*=\s*([0-9a-f]+)\b", re.IGNORECASE)


def parse_tag_content(fragment: str, tag: str) -> str:
    """Return the first raw inner-text match for a simple XML-like tag."""
    match = re.search(TAG_CONTENT_TEMPLATE.format(tag=tag), fragment, flags=re.DOTALL)
    if match is None:
        return ""
    return match.group(1)


def set_tag_content(fragment: str, tag: str, value: str) -> str:
    """Replace or insert one tag value inside a placemark fragment."""
    pattern = re.compile(TAG_CONTENT_TEMPLATE.format(tag=tag), re.DOTALL)
    replacement = f"<{tag}>{value}</{tag}>"
    if pattern.search(fragment):
        return pattern.sub(replacement, fragment, count=1)
    if "</Placemark>" not in fragment:
        return fragment
    insert_at = fragment.index("</Placemark>")
    return fragment[:insert_at] + f"\n\t\t\t{replacement}" + fragment[insert_at:]


def clean_kml_text(value: Any) -> str:
    """Strip HTML markup from KML text and normalize surrounding whitespace."""
    text = html.unescape(str(value or ""))
    return normalize_text(HTML_TAG_RE.sub(" ", text))


def description_lines(value: Any) -> list[str]:
    """Split a KML description payload into normalized logical lines."""
    text = html.unescape(str(value or ""))
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n", text)
    text = HTML_TAG_RE.sub("\n", text)
    return [line for line in (normalize_text(part) for part in text.splitlines()) if line]


def extract_fix_quality(value: Any) -> str:
    """Extract the fix-quality label embedded in a KML description payload."""
    for line in description_lines(value):
        match = FIX_QUALITY_RE.search(line)
        if match is None:
            continue
        candidate = normalize_text(match.group(1))
        candidate = re.split(FIX_METADATA_SPLIT_RE, candidate, maxsplit=1)[0].strip()
        if candidate:
            return candidate
    return ""


def clean_fix_value(value: Any) -> str:
    """Normalize a fix-quality value and drop malformed embedded metadata blobs."""
    normalized = normalize_text(value)
    if not normalized:
        return ""
    if re.search(r"\bEUID\s*:", normalized, re.IGNORECASE):
        return ""
    return normalized


def extract_description_euid(value: Any) -> str:
    """Extract the embedded dev-eui token from a KML description field."""
    match = EUID_RE.search(html.unescape(str(value or "")))
    if match is None:
        return ""
    return normalize_text(match.group(1)).lower()


def is_photo_description(value: Any) -> bool:
    """Return whether a KML description embeds an inline image preview."""
    return "<img" in str(value or "").lower()

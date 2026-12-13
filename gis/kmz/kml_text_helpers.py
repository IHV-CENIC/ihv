"""Shared KML text-cleaning and description parsing helpers."""

from __future__ import annotations

import html
import re
from typing import Any

from common.values.text_values import collapsed_text as _collapsed_text

HTML_TAG_RE = re.compile(r"<[^>]+>")
FIX_QUALITY_RE = re.compile(r"(?:^|\b)FIX QUALITY:\s*(.+)$", re.IGNORECASE)
FIX_METADATA_SPLIT_RE = r"\b(?:EUID|Device Name|Block|Label|Slope|Fix Quality):"
EUID_RE = re.compile(r"\beuid\s*(?:=|:)\s*([0-9a-f]+)\b", re.IGNORECASE)

_BAD_NS_LINK_RE = re.compile(
    r"<ns\d+:link\b[^>]*/>|<ns\d+:link\b[^>]*>.*?</ns\d+:link>",
    re.DOTALL | re.IGNORECASE,
)


def clean_kml_text(value: Any) -> str:
    """Strip HTML markup from KML text and normalize surrounding whitespace."""
    text = html.unescape(str(value or ""))
    return _collapsed_text(HTML_TAG_RE.sub(" ", text))


def description_lines(value: Any) -> list[str]:
    """Split a KML description payload into normalized logical lines."""
    text = html.unescape(str(value or ""))
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n", text)
    text = HTML_TAG_RE.sub("\n", text)
    return [line for line in (_collapsed_text(part) for part in text.splitlines()) if line]


def extract_fix_quality(value: Any) -> str:
    """Extract the fix-quality label embedded in a KML description payload."""
    for line in description_lines(value):
        match = FIX_QUALITY_RE.search(line)
        if match is None:
            continue
        candidate = _collapsed_text(match.group(1))
        candidate = re.split(FIX_METADATA_SPLIT_RE, candidate, maxsplit=1)[0].strip()
        if candidate:
            return candidate
    return ""


def extract_description_euid(value: Any) -> str:
    """Extract the embedded dev-eui token from a KML description field."""
    match = EUID_RE.search(html.unescape(str(value or "")))
    if match is None:
        return ""
    return _collapsed_text(match.group(1)).lower()


def is_photo_description(value: Any) -> bool:
    """Return whether a KML description embeds an inline image preview."""
    return "<img" in str(value or "").lower()


def sanitize_kml_payload(kml_payload: bytes) -> bytes:
    """Strip invalid namespaced link elements that break XML parsing."""
    text = kml_payload.decode("utf-8", errors="ignore")
    cleaned = _BAD_NS_LINK_RE.sub("", text)
    return cleaned.encode("utf-8")

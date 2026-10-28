"""Project matching evidence from the report writer's two-space pretty JSON.

This reader skips large per-image values without decoding them. It validates retained values
and record framing, not the syntax of omitted values. Callers must qualify transport length,
report identity, and inventory counts. This is not a general JSON interchange reader.
"""

from __future__ import annotations

from collections.abc import Iterator
import json
import re
from typing import Any, BinaryIO, Literal

_OMIT = {"files", "evidence_files", "extractor_outputs", "raw_metadata"}
_SPLIT = {"extracted_metadata", "coordinate_summary"}
_KEY = re.compile(rb'"((?:\\.|[^"\\])*)": (.*)')


def project_metadata_matches(
    stream: BinaryIO,
    *,
    kind: Literal["sorted", "unsorted"],
    max_value_bytes: int = 8 * 1024 * 1024,
) -> dict[str, Any]:
    """Read all set identities and matching summaries with bounded value memory.

    Args:
        stream: Complete UTF-8 report from the maintained two-space pretty-JSON writer.
        kind: Sorted set-validation records or unsorted intake records.
        max_value_bytes: Maximum retained JSON value size. Larger values fail qualification.

    Returns:
        Records, envelope fields, explicit count, and omitted field names. Heavy image lists
        remain omitted. Spatial evidence is retained or causes an error if it exceeds the cap.

    Raises:
        ValueError: If report framing, retained JSON, kind, or a resource bound is invalid.
    """
    if kind not in {"sorted", "unsorted"} or max_value_bytes <= 0:
        raise ValueError("A supported report kind and positive value bound are required")
    lines = _lines(stream)
    array_indent = 4 if kind == "sorted" else 2
    prefix = b" " * array_indent + b'"sets": '
    records: list[dict[str, Any]] = []
    envelope: dict[str, Any] = {}
    omitted: set[str] = set()
    found = False
    last = b""
    for line in lines:
        if line.strip():
            last = line
        if line.startswith(prefix):
            if found:
                raise ValueError("The report contains multiple primary set arrays")
            found = True
            opening = line[len(prefix) :].rstrip(b",\r\n")
            if opening == b"[]":
                continue
            if opening != b"[":
                raise ValueError("The primary set array has unsupported framing")
            for item in lines:
                if item.rstrip(b",\r\n") == b" " * array_indent + b"]":
                    break
                if item.rstrip(b"\r\n") != b" " * (array_indent + 2) + b"{":
                    raise ValueError("A set record has unsupported framing")
                records.append(_fields(lines, array_indent + 2, max_value_bytes, omitted))
                if len(records) > 10000:
                    raise ValueError("The report exceeds the set record bound")
            else:
                raise ValueError("The primary set array is truncated")
        elif line.startswith(b'  "'):
            match = _KEY.fullmatch(line[2:].rstrip(b"\r\n"))
            if match and match[1] in {b"source", b"summary", b"schema_version"}:
                envelope[match[1].decode()] = _value(lines, match[2], 2, max_value_bytes)
    if not found or last.rstrip(b"\r\n") != b"}":
        raise ValueError("A complete pretty-JSON report with a set array is required")
    return {
        **envelope,
        "records": records,
        "record_count": len(records),
        "omitted_fields": sorted(omitted),
    }


def _lines(stream: BinaryIO) -> Iterator[bytes]:
    """Yield bounded report lines without reading the whole input into memory."""
    while line := stream.readline(1024 * 1024 + 1):
        if len(line) > 1024 * 1024:
            raise ValueError("A report line exceeds the line bound")
        yield line


def _fields(
    lines: Iterator[bytes], indent: int, limit: int, omitted: set[str]
) -> dict[str, Any]:
    """Read one record or compact metadata object while skipping heavy fields."""
    result: dict[str, Any] = {}
    prefix = b" " * (indent + 2)
    for line in lines:
        if line.rstrip(b",\r\n") == b" " * indent + b"}":
            return result
        match = (
            _KEY.fullmatch(line[len(prefix) :].rstrip(b"\r\n"))
            if line.startswith(prefix)
            else None
        )
        if match is None:
            raise ValueError("A retained record has unsupported field framing")
        name = json.loads(b'"' + match[1] + b'"')
        if name in result:
            raise ValueError("A retained record contains a duplicate field")
        value = match[2].rstrip(b",")
        if name in _OMIT:
            omitted.add(name)
            _value(lines, value, indent + 2, limit, retain=False)
        elif name in _SPLIT and value == b"{":
            result[name] = _fields(lines, indent + 2, limit, omitted)
        else:
            result[name] = _value(lines, value, indent + 2, limit)
    raise ValueError("A retained record is truncated")


def _value(
    lines: Iterator[bytes], opening: bytes, indent: int, limit: int, *, retain: bool = True
) -> Any:
    """Consume one pretty value and decode only fields retained by the projection."""
    opening = opening.rstrip(b",")
    chunks = [opening] if retain else []
    size = len(opening)
    if opening in {b"{", b"["}:
        closing = b" " * indent + (b"}" if opening == b"{" else b"]")
        for line in lines:
            if retain:
                size += len(line)
                if size > limit:
                    raise ValueError("A retained JSON field exceeds the value bound")
                chunks.append(line)
            if line.rstrip(b",\r\n") == closing:
                if retain:
                    chunks[-1] = line.rstrip(b",\r\n")
                break
        else:
            raise ValueError("A JSON field is truncated")
    if size > limit and retain:
        raise ValueError("A retained JSON field exceeds the value bound")
    return json.loads(b"\n".join(chunks)) if retain else None

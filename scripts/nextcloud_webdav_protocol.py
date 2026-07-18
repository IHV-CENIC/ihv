"""Parse WebDAV response metadata for Nextcloud public shares.

The public-share client owns authenticated HTTP transport in
:mod:`scripts.nextcloud_webdav`. This module owns the protocol-level entry
model, HTTP-date normalization, and pure ``PROPFIND`` XML parsing so other
consumers can use WebDAV response data without depending on network behavior.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import email.utils
import urllib.parse
import xml.etree.ElementTree as ET

from scripts.nextcloud_share import NextcloudShareError


_DAV_NS = "{DAV:}"


@dataclasses.dataclass(frozen=True)
class WebDavEntry:
    """Metadata for one file or directory returned from a WebDAV ``PROPFIND`` call.

    Attributes:
        path: Share-relative path beginning with ``/``.
        is_dir: Whether the response describes a WebDAV collection.
        size: File size in bytes when the server reported one.
        etag: Server entity tag without surrounding double quotes.
        last_modified: UTC modification time when the server reported a parseable value.
    """

    path: str
    is_dir: bool
    size: int | None
    etag: str | None
    last_modified: dt.datetime | None


def parse_http_date(value: str) -> dt.datetime | None:
    """Parse an RFC 2822-style HTTP date into a UTC datetime when possible.

    Args:
        value: Raw HTTP date string from a WebDAV response header or property.

    Returns:
        A timezone-aware UTC datetime, or ``None`` when parsing fails.
    """

    value = (value or "").strip()
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def parse_propfind_entries(
    response_body: bytes,
    *,
    webdav_path_prefix: str,
) -> list[WebDavEntry]:
    """Parse one WebDAV ``PROPFIND`` response into share-relative entries.

    Args:
        response_body: Raw XML response bytes returned by a WebDAV server.
        webdav_path_prefix: Absolute WebDAV base path to remove from response hrefs.

    Returns:
        Parsed file and directory metadata in the response order.

    Raises:
        NextcloudShareError: If the response body is not valid WebDAV XML.
    """

    try:
        root = ET.fromstring(response_body)
    except ET.ParseError as error:
        raise NextcloudShareError("Failed to parse WebDAV PROPFIND response as XML") from error

    return [
        entry
        for response in root.findall(f"{_DAV_NS}response")
        if (entry := _entry_from_response(response, webdav_path_prefix=webdav_path_prefix))
        is not None
    ]


def _entry_from_response(
    response: ET.Element,
    *,
    webdav_path_prefix: str,
) -> WebDavEntry | None:
    """Convert one WebDAV XML response element into an entry when it has an href."""

    href_element = response.find(f"{_DAV_NS}href")
    if href_element is None or not (href_element.text or "").strip():
        return None

    propstat = response.find(f"{_DAV_NS}propstat")
    prop = propstat.find(f"{_DAV_NS}prop") if propstat is not None else None
    return WebDavEntry(
        path=_share_relative_path(href_element.text or "", webdav_path_prefix),
        is_dir=_is_collection(prop),
        size=_content_length(prop),
        etag=_etag(prop),
        last_modified=_last_modified(prop),
    )


def _share_relative_path(href: str, webdav_path_prefix: str) -> str:
    """Normalize an absolute or relative WebDAV href to one share-relative path."""

    href_path = urllib.parse.urlparse(urllib.parse.unquote(href.strip())).path or href
    prefix = webdav_path_prefix.rstrip("/")
    relative_path = href_path[len(prefix) :] if href_path.startswith(prefix) else href_path
    if not relative_path.startswith("/"):
        relative_path = "/" + relative_path
    return relative_path.rstrip("/") or "/"


def _is_collection(prop: ET.Element | None) -> bool:
    """Return whether one WebDAV property element describes a collection."""

    if prop is None:
        return False
    resource_type = prop.find(f"{_DAV_NS}resourcetype")
    return resource_type is not None and resource_type.find(f"{_DAV_NS}collection") is not None


def _content_length(prop: ET.Element | None) -> int | None:
    """Return the reported WebDAV content length when it is a decimal integer."""

    if prop is None:
        return None
    length_element = prop.find(f"{_DAV_NS}getcontentlength")
    value = (length_element.text or "").strip() if length_element is not None else ""
    return int(value) if value.isdigit() else None


def _etag(prop: ET.Element | None) -> str | None:
    """Return the normalized WebDAV entity tag when the server supplied one."""

    if prop is None:
        return None
    etag_element = prop.find(f"{_DAV_NS}getetag")
    value = (etag_element.text or "").strip() if etag_element is not None else ""
    return value.strip('"') or None


def _last_modified(prop: ET.Element | None) -> dt.datetime | None:
    """Return the parsed WebDAV modification time when the server supplied one."""

    if prop is None:
        return None
    modified_element = prop.find(f"{_DAV_NS}getlastmodified")
    value = (modified_element.text or "").strip() if modified_element is not None else ""
    return parse_http_date(value)


__all__ = ["WebDavEntry", "parse_http_date", "parse_propfind_entries"]

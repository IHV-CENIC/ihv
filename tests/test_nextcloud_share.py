"""Tests for Nextcloud public-share URL and WebDAV client boundaries."""

from __future__ import annotations

import datetime as dt

import pytest

from scripts import nextcloud_webdav
from scripts.nextcloud_share import NextcloudShareError, parse_nextcloud_share_url
from scripts.nextcloud_webdav import NextcloudPublicShareWebDav
from scripts.nextcloud_webdav_protocol import parse_http_date, parse_propfind_entries


def test_parse_nextcloud_share_url_builds_webdav_endpoint() -> None:
    """Supported public-share URL forms normalize to the WebDAV endpoint."""

    info = parse_nextcloud_share_url("https://cloud.example/index.php/s/share-token")

    assert info.token == "share-token"
    assert info.host_base_url == "https://cloud.example"
    assert info.webdav_base_url == "https://cloud.example/public.php/webdav"


def test_parse_nextcloud_share_url_rejects_unsupported_paths() -> None:
    """Malformed public-share paths raise the client-facing share error."""

    with pytest.raises(NextcloudShareError):
        parse_nextcloud_share_url("https://cloud.example/apps/files")


def test_webdav_client_uses_normalized_share_info_without_network_access() -> None:
    """The WebDAV client builds encoded paths from the URL parser's share info."""

    client = NextcloudPublicShareWebDav(share_url="https://cloud.example/s/share-token")

    assert client.info.token == "share-token"
    assert client._build_url("/Photos/field notes.txt") == (
        "https://cloud.example/public.php/webdav/Photos/field%20notes.txt"
    )


def test_webdav_protocol_parses_entries_and_normalizes_share_paths() -> None:
    """PROPFIND parsing should normalize paths and retain WebDAV entry metadata."""

    response_body = b"""<?xml version=\"1.0\" encoding=\"utf-8\"?>
<d:multistatus xmlns:d=\"DAV:\">
  <d:response>
    <d:href>/public.php/webdav/Photos/</d:href>
    <d:propstat><d:prop><d:resourcetype><d:collection /></d:resourcetype></d:prop></d:propstat>
  </d:response>
  <d:response>
    <d:href>/public.php/webdav/Photos/field%20notes.jpg</d:href>
    <d:propstat><d:prop>
      <d:resourcetype />
      <d:getcontentlength>123</d:getcontentlength>
      <d:getetag>\"image-etag\"</d:getetag>
      <d:getlastmodified>Fri, 18 Jul 2026 12:30:00 GMT</d:getlastmodified>
    </d:prop></d:propstat>
  </d:response>
</d:multistatus>"""

    entries = parse_propfind_entries(
        response_body,
        webdav_path_prefix="/public.php/webdav",
    )

    assert [(entry.path, entry.is_dir, entry.size, entry.etag) for entry in entries] == [
        ("/Photos", True, None, None),
        ("/Photos/field notes.jpg", False, 123, "image-etag"),
    ]
    assert entries[1].last_modified == dt.datetime(
        2026,
        7,
        18,
        12,
        30,
        tzinfo=dt.timezone.utc,
    )
    assert parse_http_date("not a date") is None


def test_webdav_client_keeps_protocol_helpers_on_the_direct_owner() -> None:
    """The transport client should not recreate protocol models or response parsers."""

    for name in ("WebDavEntry", "parse_http_date", "parse_propfind_entries"):
        assert name not in nextcloud_webdav.__dict__
    assert nextcloud_webdav.__all__ == ["NextcloudPublicShareWebDav", "basic_auth_header"]

"""Tests for Nextcloud public-share URL and WebDAV client boundaries."""

from __future__ import annotations

import pytest

from scripts.nextcloud_share import NextcloudShareError, parse_nextcloud_share_url
from scripts.nextcloud_webdav import NextcloudPublicShareWebDav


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

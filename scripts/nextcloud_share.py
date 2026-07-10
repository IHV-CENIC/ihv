"""Parse and normalize public Nextcloud share URLs.

The WebDAV transport client lives in ``scripts.nextcloud_webdav`` so URL parsing and
HTTP/WebDAV operations can evolve independently.
"""

from __future__ import annotations

import dataclasses
import re
import urllib.parse


@dataclasses.dataclass(frozen=True)
class NextcloudShareInfo:
    """Normalized public-share URL details plus the derived WebDAV endpoint."""

    share_url: str
    host_base_url: str
    token: str
    webdav_base_url: str


class NextcloudShareError(RuntimeError):
    """Raised when the public-share URL or WebDAV operations cannot be completed."""


def parse_nextcloud_share_url(share_url: str) -> NextcloudShareInfo:
    """Parse a Nextcloud public share URL.

    Args:
        share_url: Public share URL such as ``https://host/s/<token>``.

    Returns:
        Normalized share details including the derived WebDAV base URL.

    Raises:
        NextcloudShareError: If the URL is empty or does not match a supported public-share
            form.
    """

    share_url = (share_url or "").strip()
    if not share_url:
        raise NextcloudShareError("NEXTCLOUD_SHARE is empty")

    parsed = urllib.parse.urlparse(share_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise NextcloudShareError(f"Invalid Nextcloud share URL: {share_url!r}")

    match = re.search(r"/(?:index\.php/)?s/([^/?#]+)", parsed.path)
    if not match:
        raise NextcloudShareError(
            "NEXTCLOUD_SHARE must look like https://<host>/s/<token> "
            "(or /index.php/s/<token>)"
        )
    token = match.group(1)
    host_base_url = f"{parsed.scheme}://{parsed.netloc}"
    return NextcloudShareInfo(
        share_url=share_url,
        host_base_url=host_base_url,
        token=token,
        webdav_base_url=f"{host_base_url}/public.php/webdav",
    )


__all__ = ["NextcloudShareError", "NextcloudShareInfo", "parse_nextcloud_share_url"]

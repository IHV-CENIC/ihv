"""Send authenticated WebDAV requests for public Nextcloud shares.

WebDAV response parsing and entry modeling live in
:mod:`scripts.nextcloud_webdav_protocol`. This client owns share authentication,
network requests, recursive traversal, and file downloads.
"""

from __future__ import annotations

import base64
from collections.abc import Iterable
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

from scripts.nextcloud_share import NextcloudShareError, parse_nextcloud_share_url
from scripts.nextcloud_webdav_protocol import (
    WebDavEntry as _WebDavEntry,
    parse_propfind_entries as _parse_propfind_entries,
)


def basic_auth_header(username: str, password: str) -> str:
    """Build the HTTP Basic authorization header for a share token/password pair.

    Args:
        username: Public share token used as the Basic-auth username.
        password: Optional share password.

    Returns:
        Fully formatted ``Authorization`` header value.
    """

    raw = f"{username}:{password}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


class NextcloudPublicShareWebDav:
    """Send authenticated WebDAV requests for one public Nextcloud share.

    The client derives the share token and WebDAV endpoint once during construction, then uses
    the same authentication, User-Agent, and timeout policy for listing, recursive traversal,
    and downloads. Response parsing remains delegated to the protocol owner.

    Attributes:
        info: Normalized public-share URL details and derived WebDAV endpoint.
    """

    def __init__(
        self,
        *,
        share_url: str,
        password: str = "",
        user_agent: str = "ihv-nextcloud-sync/1.0",
        timeout_seconds: float = 30.0,
    ) -> None:
        """Initialise the WebDAV client from a public share URL.

        Args:
            share_url: Full URL to the public Nextcloud share.
            password: Optional password for password-protected shares.
            user_agent: HTTP User-Agent header to send.
            timeout_seconds: Per-request network timeout.
        """

        info = parse_nextcloud_share_url(share_url)
        self.info = info
        self._auth_header = basic_auth_header(info.token, password or "")
        self._user_agent = user_agent
        self._timeout_seconds = float(timeout_seconds)

        # Used for stripping absolute hrefs back to share-relative paths.
        self._webdav_path_prefix = urllib.parse.urlparse(info.webdav_base_url).path.rstrip("/")

    def _build_url(self, remote_path: str) -> str:
        """Build the full WebDAV URL for a share-relative path.

        Args:
            remote_path: Path relative to the share root (e.g. ``/Photos``).

        Returns:
            Absolute WebDAV URL with path components percent-encoded.
        """

        remote_path = (remote_path or "").strip()
        if remote_path in {"", "/"}:
            return self.info.webdav_base_url + "/"
        clean = remote_path.lstrip("/")
        return self.info.webdav_base_url.rstrip("/") + "/" + urllib.parse.quote(clean)

    def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
    ) -> bytes:
        """Send one authenticated HTTP request and return the raw response body.

        Args:
            method: HTTP method such as ``PROPFIND`` or ``GET``.
            url: Full request URL.
            headers: Additional request headers to merge with auth headers.
            body: Optional request body bytes.

        Returns:
            Raw response body bytes.

        Raises:
            NextcloudShareError: On HTTP or network errors.
        """

        req_headers = {
            "Authorization": self._auth_header,
            "User-Agent": self._user_agent,
        }
        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url=url, method=method, data=body, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            try:
                body_text = e.read().decode("utf-8", errors="replace")
            except Exception:
                body_text = ""
            msg = f"Nextcloud WebDAV request failed: {method} {url} -> HTTP {e.code}"
            if body_text.strip():
                msg += f"\n{body_text.strip()}"
            raise NextcloudShareError(msg) from e
        except urllib.error.URLError as e:
            raise NextcloudShareError(
                f"Nextcloud WebDAV request failed: {method} {url}: {e}"
            ) from e

    def _propfind(self, remote_path: str, *, depth: int = 1) -> list[_WebDavEntry]:
        """Send a WebDAV PROPFIND and return parsed directory entries.

        Args:
            remote_path: Share-relative path to list.
            depth: WebDAV ``Depth`` header value.

        Returns:
            List of ``WebDavEntry`` objects for each response element.

        Raises:
            NextcloudShareError: If the response is not valid WebDAV XML.
        """

        url = self._build_url(remote_path)
        body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:">'
            "  <d:prop>"
            "    <d:resourcetype/>"
            "    <d:getcontentlength/>"
            "    <d:getlastmodified/>"
            "    <d:getetag/>"
            "  </d:prop>"
            "</d:propfind>"
        ).encode("utf-8")

        raw = self._request(
            "PROPFIND",
            url,
            headers={
                "Depth": str(int(depth)),
                "Content-Type": "application/xml; charset=utf-8",
            },
            body=body,
        )

        return _parse_propfind_entries(
            raw,
            webdav_path_prefix=self._webdav_path_prefix,
        )

    def listdir(self, remote_dir: str = "/") -> list[_WebDavEntry]:
        """List immediate children of a share-relative directory.

        Args:
            remote_dir: Directory to list relative to the public share root.

        Returns:
            Immediate child entries, excluding the directory node returned by Nextcloud.
        """

        remote_dir = (remote_dir or "/").strip() or "/"
        if not remote_dir.startswith("/"):
            remote_dir = "/" + remote_dir

        entries = self._propfind(remote_dir, depth=1)
        normalized_dir = remote_dir.rstrip("/") or "/"
        return [
            entry for entry in entries if (entry.path.rstrip("/") or "/") != normalized_dir
        ]

    def iter_files(self, remote_dir: str = "/") -> Iterable[_WebDavEntry]:
        """Recursively yield files beneath a share-relative directory.

        Args:
            remote_dir: Root directory to walk within the share.

        Yields:
            ``WebDavEntry`` objects for file nodes under ``remote_dir``.
        """

        for entry in self.listdir(remote_dir):
            if entry.is_dir:
                yield from self.iter_files(entry.path)
            else:
                yield entry

    def download_file(self, remote_path: str, *, dest_path: Path) -> None:
        """Download one file from the public share to a local path.

        Args:
            remote_path: Share-relative path to the file.
            dest_path: Local destination path.

        Raises:
            NextcloudShareError: If the HTTP download fails.
        """

        url = self._build_url(remote_path)
        req_headers = {
            "Authorization": self._auth_header,
            "User-Agent": self._user_agent,
        }
        req = urllib.request.Request(url=url, method="GET", headers=req_headers)

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                with dest_path.open("wb") as out:
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        out.write(chunk)
        except urllib.error.HTTPError as e:
            raise NextcloudShareError(
                f"Nextcloud download failed: GET {url} -> HTTP {e.code}"
            ) from e


__all__ = ["NextcloudPublicShareWebDav", "basic_auth_header"]

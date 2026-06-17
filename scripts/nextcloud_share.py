"""Nextcloud public-share WebDAV helper.

This module supports reading a *publicly shared* Nextcloud folder (the typical
`https://<host>/s/<token>` link) without requiring any Nextcloud user account.

Implementation detail:
    Nextcloud exposes WebDAV for public shares at:
        https://<host>/public.php/webdav/

    Authentication is HTTP Basic where:
        username = <share token>
        password = <share password or empty>
"""

from __future__ import annotations

import base64
import dataclasses
import datetime as dt
import email.utils
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Iterable


@dataclasses.dataclass(frozen=True)
class NextcloudShareInfo:
    """Normalized public-share URL details plus the derived WebDAV endpoint."""

    share_url: str
    host_base_url: str
    token: str
    webdav_base_url: str


@dataclasses.dataclass(frozen=True)
class WebDavEntry:
    """Metadata for one file or directory returned from a WebDAV PROPFIND call."""

    path: str
    is_dir: bool
    size: int | None
    etag: str | None
    last_modified: dt.datetime | None


class NextcloudShareError(RuntimeError):
    """Raised when the public-share URL or WebDAV operations cannot be completed."""

    pass


_DAV_NS = "{DAV:}"


def parse_nextcloud_share_url(share_url: str) -> NextcloudShareInfo:
    """Parse a Nextcloud public share URL.

    Args:
        share_url: Public share URL such as ``https://host/s/<token>``.

    Accepts common formats like:
        - https://host/s/<token>
        - https://host/index.php/s/<token>

    Returns:
        `NextcloudShareInfo` including the derived WebDAV base URL.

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

    # Path can be /s/<token> or /index.php/s/<token>
    m = re.search(r"/(?:index\.php/)?s/([^/?#]+)", parsed.path)
    if not m:
        raise NextcloudShareError(
            "NEXTCLOUD_SHARE must look like https://<host>/s/<token> (or /index.php/s/<token>)"
        )
    token = m.group(1)
    host_base_url = f"{parsed.scheme}://{parsed.netloc}"
    webdav_base_url = f"{host_base_url}/public.php/webdav"
    return NextcloudShareInfo(
        share_url=share_url,
        host_base_url=host_base_url,
        token=token,
        webdav_base_url=webdav_base_url,
    )


def _basic_auth_header(username: str, password: str) -> str:
    """Build the HTTP Basic authorization header for a share token/password pair.

    Args:
        username: Public share token used as the Basic-auth username.
        password: Optional share password.

    Returns:
        Fully formatted ``Authorization`` header value.
    """

    raw = f"{username}:{password}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")


def _parse_http_date(value: str) -> dt.datetime | None:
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


class NextcloudPublicShareWebDav:
    """A tiny WebDAV client for a public Nextcloud share."""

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
        self._auth_header = _basic_auth_header(info.token, password or "")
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
            method: HTTP method (e.g. ``PROPFIND``, ``GET``).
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
            # Surface the response body when possible; Nextcloud uses it for useful messages.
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

    def _propfind(self, remote_path: str, *, depth: int = 1) -> list[WebDavEntry]:
        """Send a WebDAV PROPFIND and return parsed directory entries.

        Args:
            remote_path: Share-relative path to list.
            depth: WebDAV ``Depth`` header value (0 = resource only, 1 = immediate children).

        Returns:
            List of ``WebDavEntry`` objects for each response element.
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

        try:
            root = ET.fromstring(raw)
        except ET.ParseError as e:
            raise NextcloudShareError("Failed to parse WebDAV PROPFIND response as XML") from e

        entries: list[WebDavEntry] = []
        for resp in root.findall(f"{_DAV_NS}response"):
            href_el = resp.find(f"{_DAV_NS}href")
            if href_el is None or not (href_el.text or "").strip():
                continue

            href = (href_el.text or "").strip()
            href = urllib.parse.unquote(href)
            parsed_href = urllib.parse.urlparse(href)
            href_path = parsed_href.path or href

            # Convert /public.php/webdav/<path> -> /<path>
            rel = href_path
            if rel.startswith(self._webdav_path_prefix):
                rel = rel[len(self._webdav_path_prefix) :]
            if not rel.startswith("/"):
                rel = "/" + rel
            rel = rel.rstrip("/") or "/"

            propstat = resp.find(f"{_DAV_NS}propstat")
            prop = propstat.find(f"{_DAV_NS}prop") if propstat is not None else None

            is_dir = False
            size: int | None = None
            etag: str | None = None
            last_modified: dt.datetime | None = None

            if prop is not None:
                rt = prop.find(f"{_DAV_NS}resourcetype")
                if rt is not None and rt.find(f"{_DAV_NS}collection") is not None:
                    is_dir = True

                length_el = prop.find(f"{_DAV_NS}getcontentlength")
                if length_el is not None and (length_el.text or "").strip().isdigit():
                    size = int((length_el.text or "0").strip())

                etag_el = prop.find(f"{_DAV_NS}getetag")
                if etag_el is not None and (etag_el.text or "").strip():
                    etag = (etag_el.text or "").strip().strip('"')

                lm_el = prop.find(f"{_DAV_NS}getlastmodified")
                if lm_el is not None and (lm_el.text or "").strip():
                    last_modified = _parse_http_date(lm_el.text or "")

            entries.append(
                WebDavEntry(
                    path=rel,
                    is_dir=is_dir,
                    size=size,
                    etag=etag,
                    last_modified=last_modified,
                )
            )

        return entries

    def listdir(self, remote_dir: str = "/") -> list[WebDavEntry]:
        """List the immediate children of a share-relative directory.

        Args:
            remote_dir: Directory to list relative to the public share root.

        Returns:
            Immediate child entries, excluding the directory node returned by Nextcloud itself.
        """

        remote_dir = (remote_dir or "/").strip() or "/"
        if not remote_dir.startswith("/"):
            remote_dir = "/" + remote_dir

        entries = self._propfind(remote_dir, depth=1)
        # Nextcloud includes the directory itself as the first response.
        normalized_dir = remote_dir.rstrip("/") or "/"
        return [e for e in entries if (e.path.rstrip("/") or "/") != normalized_dir]

    def iter_files(self, remote_dir: str = "/") -> Iterable[WebDavEntry]:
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

    def download_file(self, remote_path: str, *, dest_path) -> None:
        """Download one file from the public share to a local path.

        Args:
            remote_path: Share-relative path to the file.
            dest_path: Local destination path object.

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

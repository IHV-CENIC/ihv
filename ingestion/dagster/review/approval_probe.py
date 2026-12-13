"""Check worker approval files without mounting their storage in Dagster services."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from urllib.parse import quote

import requests


def approval_manifest_exists(path: str) -> bool:
    """Check a local file or the same worker file through the internal WebDAV service.

    WebDAV mode uses a fixed internal origin, no redirects, and bounded connection
    and read waits. Only HTTP 404 means absent. Other failures raise without exposing
    credentials. The worker must still validate the approval before processing.

    Args:
        path: Worker path below /var/lib/map-ingestion in WebDAV mode.

    Returns:
        Whether the approval file exists.

    Raises:
        ValueError: If the probe mode, credentials, or worker path are invalid.
        RuntimeError: If the remote file cannot be checked.
    """
    mode = os.environ.get("MAP_DIRECT_ODM_APPROVAL_PROBE", "local")
    if mode == "local":
        return Path(path).is_file()
    if mode != "webdav":
        raise ValueError("Unsupported direct-ODM approval probe mode.")
    worker_path = PurePosixPath(path)
    root = PurePosixPath("/var/lib/map-ingestion")
    if ".." in worker_path.parts or not worker_path.is_relative_to(root):
        raise ValueError("Approval path must be below /var/lib/map-ingestion.")
    relative = worker_path.relative_to(root)
    if not relative.parts:
        raise ValueError("Approval path must identify a file.")
    username = os.environ.get("WEBDAV_USER", "")
    password = os.environ.get("WEBDAV_PASS", "")
    if not username or not password:
        raise ValueError("WebDAV approval probe credentials are missing.")
    url = "http://ihv-dagster-webdav:8080/map-ingestion/" + quote(str(relative), safe="/")
    try:
        with requests.Session() as session:
            session.trust_env = False
            with session.head(
                url, auth=(username, password), timeout=(3, 5), allow_redirects=False
            ) as response:
                status = response.status_code
    except requests.RequestException:
        raise RuntimeError(
            "Approval storage is unavailable. No work was authorized."
        ) from None
    if status == 200:
        return True
    if status == 404:
        return False
    raise RuntimeError(f"Approval storage returned HTTP {status}. No work was authorized.")

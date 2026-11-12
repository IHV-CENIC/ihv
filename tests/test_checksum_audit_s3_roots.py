"""Exercise audit directory roots through rclone's real S3 filesystem boundary."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import md5
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest


SCRIPT = Path(__file__).parents[1] / "storage/scripts/upload_ihv_data.sh"
CONTENT = b"checksum fixture\n"
ETAG = md5(CONTENT, usedforsecurity=False).hexdigest()


@contextmanager
def _s3_directory_fixture() -> Iterator[tuple[str, list[tuple[str, str]]]]:
    """Serve directory contents alongside exact-key objects that trip file detection."""
    requests: list[tuple[str, str]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            """Keep local fixture requests out of captured application logs."""

        def do_HEAD(self) -> None:
            """Expose an exact-key object for each tree as well as the fixture content."""
            path = urlsplit(self.path).path
            requests.append(("HEAD", path))
            if path not in (
                "/ihv-cenic/IHV_UPLOAD",
                "/ihv-cenic/IHV/SORTED",
                "/ihv-cenic/IHV_UPLOAD/fixture.bin",
                "/ihv-cenic/IHV/SORTED/fixture.bin",
            ):
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(CONTENT)))
            self.send_header("Last-Modified", "Sun, 08 Nov 2026 12:00:00 GMT")
            self.send_header("ETag", f'"{ETAG}"')
            self.end_headers()

        def do_GET(self) -> None:
            """Return one S3 listing or the complete object bytes."""
            url = urlsplit(self.path)
            requests.append(("GET", url.path))
            if url.path.endswith("/fixture.bin"):
                body = CONTENT
                content_type = "application/octet-stream"
            else:
                prefix = parse_qs(url.query).get("prefix", [""])[0]
                if url.path != "/ihv-cenic" or prefix not in (
                    "IHV_UPLOAD/",
                    "IHV/SORTED/",
                ):
                    self.send_error(404)
                    return
                body = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                    "<Name>ihv-cenic</Name>"
                    f"<Prefix>{prefix}</Prefix><IsTruncated>false</IsTruncated>"
                    "<KeyCount>1</KeyCount><MaxKeys>1000</MaxKeys><Contents>"
                    f"<Key>{prefix}fixture.bin</Key>"
                    "<LastModified>2026-11-08T12:00:00.000Z</LastModified>"
                    f'<ETag>"{ETAG}"</ETag><Size>{len(CONTENT)}</Size>'
                    "<StorageClass>STANDARD</StorageClass></Contents></ListBucketResult>"
                ).encode()
                content_type = "application/xml"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_audit_downloads_directory_contents_despite_exact_key_objects(
    tmp_path: Path,
) -> None:
    """Both real audit commands compare content without treating their roots as files."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the native S3 root regression")
    raw, sorted_root, fake_bin, reports = (
        tmp_path / name for name in ("raw", "sorted", "bin", "reports")
    )
    for directory in (raw, sorted_root, fake_bin):
        directory.mkdir()
    for directory in (raw, sorted_root):
        (directory / "fixture.bin").write_bytes(CONTENT)
    aws = fake_bin / "aws"
    aws.write_text("#!/bin/sh\nexit 0\n")
    aws.chmod(0o755)
    command_path = os.pathsep.join(
        (str(fake_bin), str(Path(rclone).parent), os.environ["PATH"])
    )
    with _s3_directory_fixture() as (endpoint, requests):
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            env={
                **os.environ,
                "PATH": command_path,
                "AWS_ACCESS_KEY_ID": "fixture-key",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "AWS_EC2_METADATA_DISABLED": "true",
                "S3_ENDPOINT_URL": endpoint,
                "S3_BUCKET": "ihv-cenic",
                "S3_PREFIX": "IHV_UPLOAD",
                "SORTED_S3_PREFIX": "IHV/SORTED",
                "RCLONE_S3_ENDPOINT": endpoint,
                "RCLONE_S3_NO_CHECK_BUCKET": "true",
                "RCLONE_S3_FORCE_PATH_STYLE": "true",
                "RCLONE_S3_NO_HEAD_OBJECT": "false",
                "RCLONE_CONFIG": os.devnull,
                "LOCAL_DIR": str(raw),
                "SORTED_LOCAL_DIR": str(sorted_root),
                "UPLOAD_AUDIT_REPORT_DIR": str(reports),
                "SKIP_VOLUME_CHECK": "1",
                "UPLOAD_MODE": "audit",
                "DELETE_REMOVED": "1",
                "DRY_RUN": "0",
            },
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    assert result.returncode == 0, result.stderr
    assert "content audit complete" in result.stderr
    for tree, prefix in (("raw", "IHV_UPLOAD"), ("sorted", "IHV/SORTED")):
        assert (reports / f"{tree}.txt").read_text().splitlines() == ["= fixture.bin"]
        assert ("GET", f"/ihv-cenic/{prefix}/fixture.bin") in requests
        assert ("HEAD", f"/ihv-cenic/{prefix}") not in requests

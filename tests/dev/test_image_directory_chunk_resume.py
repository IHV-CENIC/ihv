"""Behavior of the chunked registry publisher across failed attempts.

The tests run the real script with curl against a local HTTPS registry fake. The fake signs the
stored size of each upload session into its locations as `_state`. A request with an older
`_state` makes the fake discard the session data. The GitLab registry did the same after a
chunk broke off in a live probe on December 7, 2026.
"""

from __future__ import annotations

import base64
from collections.abc import Iterator
from dataclasses import dataclass, field
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import threading
from urllib.parse import parse_qs
import uuid

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CHUNKED_PUBLISHER = REPOSITORY_ROOT / "k8s/images/publish_image_directory_chunks.sh"
CHUNK_BYTES = 1024
REQUEST_TIMEOUT = 20
START_TIME = 1_800_000_000
LAYER = bytes(range(256)) * 19 + bytes(136)  # 5,000 bytes, so five chunks.
CONFIG = b'{"architecture":"amd64","os":"linux"}'
UPLOAD_PATH = re.compile(r"^/v2/(?P<repo>.+)/blobs/uploads/(?P<id>[0-9a-f-]+)$")
UNKNOWN_UPLOAD = b'{"errors":[{"code":"BLOB_UPLOAD_UNKNOWN"}]}'
# The publisher reads the time only through `date +%s`. The registry fake moves this clock.
FAKE_DATE = """#!/bin/sh
if [ "$*" = "+%s" ]; then exec cat "${FAKE_CLOCK_FILE}"; fi
exec /bin/date "$@"
"""


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass
class FakeRegistry:
    """Registry state, the publisher's clock, and the failures that one test injects."""

    clock_file: Path
    port: int = 0
    seconds_per_chunk: int = 0
    uploads: dict[str, bytearray] = field(default_factory=dict)
    blobs: dict[str, bytes] = field(default_factory=dict)
    manifests: dict[str, bytes] = field(default_factory=dict)
    upload_starts: int = 0
    chunk_starts: list[int] = field(default_factory=list)
    # Each failure happens once, to the first chunk that starts at the given offset.
    refuse_chunk_at: int = -1
    refuse_chunk_code: int = 503
    break_chunk_at: int = -1
    refuse_status_check: bool = False
    reject_layer_once: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)

    def progress(self, repo: str, upload_id: str) -> dict[str, str]:
        """Return the headers that report the stored size of an upload session."""
        size = len(self.uploads[upload_id])
        return {
            "Location": f"/v2/{repo}/blobs/uploads/{upload_id}?_state={size}",
            "Range": f"0-{max(size - 1, 0)}",
        }

    def resume_session(self, path: str) -> tuple[str, str] | None:
        """Return the repository and id of the upload at a location, or None if it is unknown.

        A `_state` size that differs from the stored size discards the session data.
        """
        location, _, query = path.partition("?")
        match = UPLOAD_PATH.match(location)
        if not match or match["id"] not in self.uploads:
            return None
        upload = self.uploads[match["id"]]
        if parse_qs(query).get("_state") != [str(len(upload))]:
            upload.clear()
        return match["repo"], match["id"]

    def start_upload(self, repo: str) -> dict[str, str]:
        """Open one upload session and return the headers of the POST reply."""
        upload_id = str(uuid.uuid4())
        self.uploads[upload_id] = bytearray()
        self.upload_starts += 1
        return self.progress(repo, upload_id)

    def status(self, path: str) -> tuple[int, dict[str, str] | None]:
        """Answer a GET on an upload location."""
        if self.refuse_status_check:
            self.refuse_status_check = False
            return 503, None
        session = self.resume_session(path)
        return (204, self.progress(*session)) if session else (404, None)

    def patch(self, path: str, start: int, body: bytes) -> tuple[int, dict[str, str] | None]:
        """Store one chunk and return the status and headers of the PATCH reply."""
        if start == self.refuse_chunk_at:
            # A proxy that fails before the registry reads the request stores nothing.
            self.refuse_chunk_at = -1
            return self.refuse_chunk_code, None
        session = self.resume_session(path)
        if session is None:
            return 404, None
        upload = self.uploads[session[1]]
        if start != len(upload):
            return 416, self.progress(*session)
        self.chunk_starts.append(start)
        if start == self.break_chunk_at:
            # A chunk that breaks off keeps the bytes that arrived before the break.
            self.break_chunk_at = -1
            upload.extend(body[: len(body) // 2])
            return 500, None
        upload.extend(body)
        clock = int(self.clock_file.read_text(encoding="utf-8"))
        self.clock_file.write_text(str(clock + self.seconds_per_chunk), encoding="utf-8")
        return 202, self.progress(*session)

    def finish(self, path: str, digest: str) -> int:
        """Store the blob of a finished upload and return the status of the final PUT."""
        session = self.resume_session(path)
        if session is None:
            return 404
        data = bytes(self.uploads.pop(session[1]))
        if self.reject_layer_once and digest == _digest(LAYER):
            self.reject_layer_once = False
            return 400
        if _digest(data) != digest:
            return 400
        self.blobs[digest] = data
        return 201


def _handler(registry: FakeRegistry) -> type[http.server.BaseHTTPRequestHandler]:
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            return

        def _reply(
            self, code: int, headers: dict[str, str] | None = None, body: bytes = b""
        ) -> None:
            self.send_response(code)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            if code == 404:
                body = UNKNOWN_UPLOAD
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _body(self) -> bytes:
            return self.rfile.read(int(self.headers.get("Content-Length", "0")))

        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/v2/":
                realm = f"https://127.0.0.1:{registry.port}/token"
                challenge = f'Bearer realm="{realm}",service="fixture"'
                self._reply(401, {"WWW-Authenticate": challenge})
                return
            if path == "/token":
                self._reply(200, {"Content-Type": "application/json"}, b'{"token": "fixture"}')
                return
            with registry.lock:
                code, headers = registry.status(self.path)
            self._reply(code, headers)

        def do_HEAD(self) -> None:
            path = self.path.split("?", 1)[0]
            with registry.lock:
                known = path.rsplit("/", 1)[1] in {**registry.blobs, **registry.manifests}
            self._reply(200 if known else 404)

        def do_POST(self) -> None:
            repo = self.path.split("/blobs/uploads/", 1)[0].removeprefix("/v2/")
            with registry.lock:
                headers = registry.start_upload(repo)
            self._reply(202, headers)

        def do_PATCH(self) -> None:
            body = self._body()
            start = int(self.headers["Content-Range"].split("-", 1)[0])
            with registry.lock:
                code, headers = registry.patch(self.path, start, body)
            self._reply(code, headers)

        def do_PUT(self) -> None:
            path, _, query = self.path.partition("?")
            body = self._body()
            with registry.lock:
                if "/manifests/" in path:
                    registry.manifests[path.rsplit("/", 1)[1]] = body
                    code = 201
                else:
                    code = registry.finish(self.path, parse_qs(query)["digest"][0])
            self._reply(code)

    return Handler


def _certificate(tmp_path: Path) -> tuple[Path, Path]:
    """Create a certificate and key for 127.0.0.1."""
    certificate, key = tmp_path / "registry.pem", tmp_path / "registry.key"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(certificate),
            "-days",
            "1",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
    )
    return certificate, key


def _gnu_coreutils(command: str) -> str:
    """Return the GNU coreutils build of a command, because the publisher uses GNU options.

    On macOS, Homebrew coreutils installs these commands with a g prefix.
    """
    for name in ("g" + command, command):
        executable = shutil.which(name)
        if executable:
            version = subprocess.run(
                [executable, "--version"], capture_output=True, text=True, check=False
            )
            if "coreutils" in version.stdout:
                return executable
    pytest.fail(f"missing test dependency: GNU coreutils {command}")


def _tool_path(tmp_path: Path) -> Path:
    """Put GNU dd and sha256sum and the fake clock first in the publisher's PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for command in ("dd", "sha256sum"):
        (bin_dir / command).symlink_to(_gnu_coreutils(command))
    fake_date = bin_dir / "date"
    fake_date.write_text(FAKE_DATE, encoding="utf-8")
    fake_date.chmod(0o755)
    return bin_dir


def _image_directory(tmp_path: Path) -> Path:
    directory = tmp_path / "image-directory"
    directory.mkdir()
    for blob in (CONFIG, LAYER):
        (directory / _digest(blob).removeprefix("sha256:")).write_bytes(blob)
    manifest = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.docker.distribution.manifest.v2+json",
        "config": {
            "mediaType": "application/vnd.docker.container.image.v1+json",
            "size": len(CONFIG),
            "digest": _digest(CONFIG),
        },
        "layers": [
            {
                "mediaType": "application/vnd.docker.image.rootfs.diff.tar.gzip",
                "size": len(LAYER),
                "digest": _digest(LAYER),
            }
        ],
    }
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


@dataclass
class Publisher:
    """One image directory that the real publisher uploads to one registry fake."""

    registry: FakeRegistry
    directory: Path
    environment: dict[str, str]

    def attempt(self, **overrides: str) -> subprocess.CompletedProcess[str]:
        """Run one attempt, as one pass of the archive publisher's retry loop does."""
        return subprocess.run(
            ["sh", str(CHUNKED_PUBLISHER)],
            env={**self.environment, **overrides},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    def saved_uploads(self) -> list[Path]:
        """Return the files that keep the upload location of an unfinished blob."""
        return sorted((self.directory / ".upload-state").iterdir())


@pytest.fixture
def publisher(tmp_path: Path) -> Iterator[Publisher]:
    """Serve one HTTPS registry fake, and prepare an image directory and tools for it."""
    certificate, key = _certificate(tmp_path)
    clock_file = tmp_path / "clock"
    clock_file.write_text(str(START_TIME), encoding="utf-8")
    registry = FakeRegistry(clock_file)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(registry))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    registry.port = server.server_address[1]
    host = f"127.0.0.1:{registry.port}"
    auth = tmp_path / "auth.json"
    credentials = base64.b64encode(b"fixture:secret").decode()
    auth.write_text(json.dumps({"auths": {host: {"auth": credentials}}}), encoding="utf-8")
    directory = _image_directory(tmp_path)
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("IMAGE_PUBLISH_")}
    environment = {
        **inherited,
        "PATH": f"{_tool_path(tmp_path)}:{os.environ['PATH']}",
        "CURL_CA_BUNDLE": str(certificate),
        "FAKE_CLOCK_FILE": str(clock_file),
        "IMAGE_DIRECTORY_PATH": str(directory),
        "DESTINATION_IMAGE": f"{host}/fixture/image:release",
        "REGISTRY_AUTH_FILE": str(auth),
        "IMAGE_PUBLISH_CHUNK_SIZE_BYTES": str(CHUNK_BYTES),
        "IMAGE_PUBLISH_REQUEST_TIMEOUT": str(REQUEST_TIMEOUT),
    }
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield Publisher(registry, directory, environment)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_attempt_stops_between_chunks_before_its_deadline_and_the_next_attempt_resumes(
    publisher: Publisher,
) -> None:
    """Start no chunk that the time limit can interrupt, so the next attempt resumes."""
    registry = publisher.registry
    registry.seconds_per_chunk = 100
    # The publisher sends blobs in digest order. Thus chunks start at clock 0 for the config,
    # and at 100 and 200 for the layer. A chunk that starts at 300 can end at 320, after the
    # deadline at 250.
    assert _digest(CONFIG) < _digest(LAYER)

    first = publisher.attempt(IMAGE_PUBLISH_ATTEMPT_DEADLINE=str(START_TIME + 250))
    second = publisher.attempt()

    assert first.returncode == 75, first.stdout + first.stderr
    assert (
        f"Stopping at {_digest(LAYER)} 2048/5000, before the attempt deadline" in first.stderr
    )
    assert second.returncode == 0, second.stdout + second.stderr
    assert f"Resuming registry blob: {_digest(LAYER)} 2048/5000" in second.stdout
    assert registry.upload_starts == 2  # One session for the config and one for the layer.
    assert registry.chunk_starts == [0, 0, 1024, 2048, 3072, 4096]
    assert registry.blobs[_digest(LAYER)] == LAYER
    assert registry.blobs[_digest(CONFIG)] == CONFIG
    assert "release" in registry.manifests


def test_server_errors_keep_the_saved_upload_for_the_next_attempt(
    publisher: Publisher,
) -> None:
    """Resume after a chunk and then a status check fail with a server error."""
    registry = publisher.registry
    registry.refuse_chunk_at = 2048

    first = publisher.attempt()
    registry.refuse_status_check = True
    second = publisher.attempt()
    third = publisher.attempt()

    assert first.returncode != 0
    assert f"Blob chunk failed for {_digest(LAYER)} at 2048-3071: HTTP 503" in first.stderr
    assert second.returncode != 0
    assert (
        f"State of the saved upload of {_digest(LAYER)} is unknown (HTTP 503)" in second.stderr
    )
    assert third.returncode == 0, third.stdout + third.stderr
    assert f"Resuming registry blob: {_digest(LAYER)} 2048/5000" in third.stdout
    assert registry.upload_starts == 2
    assert registry.chunk_starts == [0, 0, 1024, 2048, 3072, 4096]
    assert registry.blobs[_digest(LAYER)] == LAYER


def test_next_attempt_starts_again_after_a_chunk_broke_off(publisher: Publisher) -> None:
    """Start a new session when a broken chunk made the registry discard the saved one."""
    registry = publisher.registry
    registry.break_chunk_at = 2048

    first = publisher.attempt()
    second = publisher.attempt()

    assert first.returncode != 0
    assert second.returncode == 0, second.stdout + second.stderr
    assert f"Saved upload of {_digest(LAYER)} cannot resume (HTTP 204)" in second.stderr
    assert "Resuming registry blob" not in second.stdout
    assert registry.upload_starts == 3
    assert registry.blobs[_digest(LAYER)] == LAYER


def test_next_attempt_starts_again_when_the_registry_lost_the_upload(
    publisher: Publisher,
) -> None:
    """Start a new session when the saved upload location no longer exists."""
    registry = publisher.registry
    registry.refuse_chunk_at = 2048

    first = publisher.attempt()
    with registry.lock:
        registry.uploads.clear()  # The registry purges an idle upload session.
    second = publisher.attempt()

    assert first.returncode != 0
    assert second.returncode == 0, second.stdout + second.stderr
    assert f"Saved upload of {_digest(LAYER)} cannot resume (HTTP 404)" in second.stderr
    assert registry.upload_starts == 3
    assert registry.blobs[_digest(LAYER)] == LAYER


def test_next_attempt_starts_again_after_the_registry_refused_a_chunk(
    publisher: Publisher,
) -> None:
    """Drop the saved upload when the registry refuses a chunk of its session."""
    registry = publisher.registry
    registry.refuse_chunk_at = 2048
    registry.refuse_chunk_code = 404

    first = publisher.attempt()
    second = publisher.attempt()

    assert first.returncode != 0
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Saved upload" not in second.stderr
    assert "Resuming registry blob" not in second.stdout
    assert registry.upload_starts == 3
    assert registry.blobs[_digest(LAYER)] == LAYER


def test_next_attempt_starts_again_after_the_registry_rejects_the_digest(
    publisher: Publisher,
) -> None:
    """Never resume an upload that the registry refused to finalize."""
    registry = publisher.registry
    registry.reject_layer_once = True

    first = publisher.attempt()
    second = publisher.attempt()

    assert first.returncode != 0
    assert "Blob upload finalization failed" in first.stderr
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Saved upload" not in second.stderr
    assert registry.blobs[_digest(LAYER)] == LAYER
    assert publisher.saved_uploads() == []


def test_saved_upload_for_another_destination_is_never_contacted(publisher: Publisher) -> None:
    """Never send the registry token to a saved location outside the destination repository."""
    state_dir = publisher.directory / ".upload-state"
    state_dir.mkdir()
    foreign = "https://registry.invalid/v2/fixture/image/blobs/uploads/x?_state=2048"
    layer_state = state_dir / _digest(LAYER).removeprefix("sha256:")
    layer_state.write_text(foreign + "\n", encoding="utf-8")

    result = publisher.attempt()

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"Saved upload of {_digest(LAYER)} is for another destination" in result.stderr
    assert publisher.registry.upload_starts == 2
    assert publisher.registry.blobs[_digest(LAYER)] == LAYER


def test_publisher_rejects_a_number_that_shell_arithmetic_reads_as_octal(
    publisher: Publisher,
) -> None:
    """Reject a leading zero, because the deadline sum would read 0600 as octal 384."""
    result = publisher.attempt(IMAGE_PUBLISH_REQUEST_TIMEOUT="0600")

    assert result.returncode == 2
    expected = (
        "IMAGE_PUBLISH_REQUEST_TIMEOUT must be a positive integer without a leading zero"
    )
    assert f"{expected}: 0600" in result.stderr
    assert publisher.registry.upload_starts == 0

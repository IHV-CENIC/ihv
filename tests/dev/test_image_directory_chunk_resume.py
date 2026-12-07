"""Behavior of the chunked registry publisher across failed attempts.

The tests run the real script with curl against a local HTTPS registry fake. The fake keeps
upload sessions, appends PATCH bodies, and reports the stored offset on GET, as the
distribution API does.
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
import uuid

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CHUNKED_PUBLISHER = REPOSITORY_ROOT / "k8s/images/publish_image_directory_chunks.sh"
CHUNK_BYTES = 1024
LAYER = bytes(range(256)) * 19 + bytes(136)  # 5,000 bytes, so five chunks.
CONFIG = b'{"architecture":"amd64","os":"linux"}'


def _digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass
class FakeRegistry:
    """Registry state and the failures that one test injects."""

    port: int = 0
    uploads: dict[str, bytearray] = field(default_factory=dict)
    patches_by_upload: dict[str, int] = field(default_factory=dict)
    blobs: dict[str, bytes] = field(default_factory=dict)
    manifests: dict[str, bytes] = field(default_factory=dict)
    upload_starts: int = 0
    patch_starts: list[int] = field(default_factory=list)
    fail_third_patch: bool = False
    forget_uploads_after_failure: bool = False
    reject_layer_once: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)


def _handler(registry: FakeRegistry) -> type[http.server.BaseHTTPRequestHandler]:
    upload_path = re.compile(r"^/v2/(?P<repo>.+)/blobs/uploads/(?P<id>[0-9a-f-]+)$")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_: object) -> None:
            return

        def _reply(
            self, code: int, headers: dict[str, str] | None = None, body: bytes = b""
        ) -> None:
            self.send_response(code)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _body(self) -> bytes:
            return self.rfile.read(int(self.headers.get("Content-Length", "0")))

        def _progress(self, repo: str, upload_id: str) -> dict[str, str]:
            size = len(registry.uploads[upload_id])
            return {
                "Location": f"/v2/{repo}/blobs/uploads/{upload_id}",
                "Range": f"0-{max(size - 1, 0)}",
            }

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
            match = upload_path.match(path)
            with registry.lock:
                if match and match["id"] in registry.uploads:
                    self._reply(204, self._progress(match["repo"], match["id"]))
                    return
            self._reply(404)

        def do_HEAD(self) -> None:
            path = self.path.split("?", 1)[0]
            with registry.lock:
                known = path.rsplit("/", 1)[1] in {**registry.blobs, **registry.manifests}
            self._reply(200 if known else 404)

        def do_POST(self) -> None:
            repo = self.path.split("/blobs/uploads/", 1)[0].removeprefix("/v2/")
            upload_id = str(uuid.uuid4())
            with registry.lock:
                registry.uploads[upload_id] = bytearray()
                registry.patches_by_upload[upload_id] = 0
                registry.upload_starts += 1
                headers = self._progress(repo, upload_id)
            self._reply(202, headers)

        def do_PATCH(self) -> None:
            match = upload_path.match(self.path.split("?", 1)[0])
            body = self._body()
            start = int(self.headers["Content-Range"].split("-", 1)[0])
            with registry.lock:
                if not match or match["id"] not in registry.uploads:
                    self._reply(404)
                    return
                upload = registry.uploads[match["id"]]
                if start != len(upload):
                    self._reply(416, self._progress(match["repo"], match["id"]))
                    return
                registry.patch_starts.append(start)
                registry.patches_by_upload[match["id"]] += 1
                if registry.fail_third_patch and registry.patches_by_upload[match["id"]] == 3:
                    # A request that breaks off keeps the bytes that arrived before the break.
                    registry.fail_third_patch = False
                    upload.extend(body[: len(body) // 2])
                    if registry.forget_uploads_after_failure:
                        registry.uploads.clear()
                    self._reply(500)
                    return
                upload.extend(body)
                headers = self._progress(match["repo"], match["id"])
            self._reply(202, headers)

        def do_PUT(self) -> None:
            path, _, query = self.path.partition("?")
            body = self._body()
            if "/manifests/" in path:
                with registry.lock:
                    registry.manifests[path.rsplit("/", 1)[1]] = body
                self._reply(201)
                return
            match = upload_path.match(path)
            digest = dict(part.split("=", 1) for part in query.split("&") if "=" in part)[
                "digest"
            ]
            with registry.lock:
                if not match or match["id"] not in registry.uploads:
                    self._reply(404)
                    return
                data = bytes(registry.uploads.pop(match["id"]))
                if registry.reject_layer_once and digest == _digest(LAYER):
                    registry.reject_layer_once = False
                    self._reply(400, body=b'{"errors":[{"code":"DIGEST_INVALID"}]}')
                    return
                if _digest(data) != digest:
                    self._reply(400, body=b'{"errors":[{"code":"DIGEST_INVALID"}]}')
                    return
                registry.blobs[digest] = data
            self._reply(201)

    return Handler


@pytest.fixture
def registry(tmp_path: Path) -> Iterator[tuple[FakeRegistry, Path]]:
    """Serve one HTTPS registry fake with a certificate for 127.0.0.1."""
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
    state = FakeRegistry()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(state))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certificate, key)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    state.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state, certificate
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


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


def _attempt(
    tmp_path: Path, registry: FakeRegistry, certificate: Path, directory: Path
) -> subprocess.CompletedProcess[str]:
    """Run one publisher attempt, as the archive publisher's retry loop does."""
    bin_dir = tmp_path / "bin"
    if not bin_dir.exists():
        bin_dir.mkdir()
        # The publisher needs GNU dd and sha256sum. macOS provides them with a g prefix.
        for command in ("dd", "sha256sum"):
            executable = shutil.which("g" + command) or shutil.which(command)
            assert executable, f"missing test dependency: {command}"
            (bin_dir / command).symlink_to(executable)
    host = f"127.0.0.1:{registry.port}"
    auth = tmp_path / "auth.json"
    credentials = base64.b64encode(b"fixture:secret").decode()
    auth.write_text(json.dumps({"auths": {host: {"auth": credentials}}}), encoding="utf-8")
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "CURL_CA_BUNDLE": str(certificate),
        "IMAGE_DIRECTORY_PATH": str(directory),
        "DESTINATION_IMAGE": f"{host}/fixture/image:release",
        "REGISTRY_AUTH_FILE": str(auth),
        "IMAGE_PUBLISH_CHUNK_SIZE_BYTES": str(CHUNK_BYTES),
        "IMAGE_PUBLISH_REQUEST_TIMEOUT": "20",
    }
    return subprocess.run(
        ["sh", str(CHUNKED_PUBLISHER)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_next_attempt_continues_a_partial_blob_at_the_registry_offset(
    tmp_path: Path, registry: tuple[FakeRegistry, Path]
) -> None:
    """Upload each byte of a layer once, even when an attempt fails inside a chunk."""
    state, certificate = registry
    directory = _image_directory(tmp_path)
    state.fail_third_patch = True

    first = _attempt(tmp_path, state, certificate, directory)
    second = _attempt(tmp_path, state, certificate, directory)

    assert first.returncode != 0
    assert second.returncode == 0, second.stdout + second.stderr
    # Two chunks and half of the third reached the registry in the first attempt.
    assert f"Resuming registry blob: {_digest(LAYER)} 2560/5000" in second.stdout
    assert state.upload_starts == 2  # One session for the config and one for the layer.
    assert 2560 in state.patch_starts
    assert state.blobs[_digest(LAYER)] == LAYER
    assert state.blobs[_digest(CONFIG)] == CONFIG
    assert "release" in state.manifests


def test_next_attempt_starts_again_when_the_registry_lost_the_upload(
    tmp_path: Path, registry: tuple[FakeRegistry, Path]
) -> None:
    """Start a new session when the saved upload location no longer exists."""
    state, certificate = registry
    directory = _image_directory(tmp_path)
    state.fail_third_patch = True
    state.forget_uploads_after_failure = True

    first = _attempt(tmp_path, state, certificate, directory)
    second = _attempt(tmp_path, state, certificate, directory)

    assert first.returncode != 0
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Resuming registry blob" not in second.stdout
    assert f"Saved upload of {_digest(LAYER)} cannot resume (HTTP 404)" in second.stderr
    assert state.upload_starts == 3
    assert state.blobs[_digest(LAYER)] == LAYER


def test_next_attempt_starts_again_after_the_registry_rejects_the_digest(
    tmp_path: Path, registry: tuple[FakeRegistry, Path]
) -> None:
    """Never resume an upload that the registry refused to finalize."""
    state, certificate = registry
    directory = _image_directory(tmp_path)
    state.reject_layer_once = True

    first = _attempt(tmp_path, state, certificate, directory)
    second = _attempt(tmp_path, state, certificate, directory)

    assert first.returncode != 0
    assert "Blob upload finalization failed" in first.stderr
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Resuming registry blob" not in second.stdout
    assert "cannot resume" not in second.stderr
    assert state.blobs[_digest(LAYER)] == LAYER
    assert not list((directory / ".upload-state").iterdir())

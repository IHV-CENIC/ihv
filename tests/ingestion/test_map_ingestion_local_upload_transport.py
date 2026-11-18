"""Exercise generated uploads through rclone and a fault-injected loopback transport."""

from collections import Counter
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import socket
import subprocess
import threading
import time

import pytest

from ingestion.odm.direct_odm_local_job import _local_upload_script, _upload_result_script


def test_upload_resumes_after_http_failures_without_resending_verified_raster(tmp_path: Path):
    """Rclone retries failed transfers while the verified raster stays recoverable."""
    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is not installed")
    work = tmp_path / "work"
    files = {
        "odm_orthophoto/odm_orthophoto.tif": b"verified orthomosaic",
        "opensfm/cache.bin": b"recoverable checkpoint",
        "local-process.exit": b"0\n",
    }
    for name, data in files.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    remote = tmp_path / "remote"
    remote.mkdir()
    config = tmp_path / "empty.conf"
    config.touch()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        backend_port = reservation.getsockname()[1]
    puts: Counter[str] = Counter()
    failures = 0
    lock = threading.Lock()

    class Proxy(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def forward(self):
            nonlocal failures
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            if self.command == "PUT":
                with lock:
                    puts[self.path] += 1
                    reject = self.path.endswith("/opensfm/cache.bin") and failures < 6
                    if reject:
                        failures += 1
                if reject:
                    self.send_response(503)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            connection = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=5)
            try:
                headers = dict(self.headers)
                headers.pop("Transfer-Encoding", None)
                connection.request(self.command, self.path, body, headers)
                response = connection.getresponse()
                content = response.read()
                self.send_response(response.status)
                for name, value in response.getheaders():
                    if name.lower() not in (
                        "connection",
                        "transfer-encoding",
                        "server",
                        "date",
                    ):
                        self.send_header(name, value)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(content)
            finally:
                connection.close()

        do_GET = do_HEAD = do_PUT = do_PROPFIND = do_MKCOL = do_OPTIONS = forward

    with (tmp_path / "server.log").open("w") as logs:
        backend = subprocess.Popen(
            [
                rclone,
                "serve",
                "webdav",
                str(remote),
                "--config",
                str(config),
                "--addr",
                f"127.0.0.1:{backend_port}",
                "--log-level",
                "ERROR",
            ],
            stdout=logs,
            stderr=logs,
        )
        try:
            for _ in range(100):
                try:
                    with socket.create_connection(("127.0.0.1", backend_port), timeout=0.1):
                        break
                except OSError:
                    assert backend.poll() is None, "Loopback rclone server stopped"
                    time.sleep(0.05)
            else:
                pytest.fail("Loopback rclone server did not start")
            with ThreadingHTTPServer(("127.0.0.1", 0), Proxy) as proxy:
                thread = threading.Thread(target=proxy.serve_forever, daemon=True)
                thread.start()
                try:
                    destination = (
                        f":webdav,url='http://127.0.0.1:{proxy.server_port}':/output/"
                    )
                    command = _upload_result_script(
                        str(work), destination, "unused-checkpoint"
                    )
                    script = _local_upload_script(command, str(tmp_path / "diagnostics"))
                    script = script.replace("/config/rclone", str(tmp_path / "config"))
                    result = subprocess.run(
                        ["/bin/sh", "-c", script],
                        capture_output=True,
                        text=True,
                        timeout=90,
                        env={**os.environ, "AWS_S3_ENDPOINT": "https://example.invalid"},
                    )
                finally:
                    proxy.shutdown()
                    thread.join(timeout=5)
        finally:
            backend.terminate()
            backend.wait(timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    assert failures == 6
    assert puts["/output/odm_orthophoto/odm_orthophoto.tif"] == 1
    assert puts["/output/opensfm/cache.bin"] == 7
    for name, data in files.items():
        assert (remote / "output" / name).read_bytes() == data
    assert not work.exists()
    log = (tmp_path / "diagnostics/local-upload.log").read_text()
    assert "503" in log and "upload stage=bulk attempt=1 exit=0" in log
    assert (tmp_path / "diagnostics/local-upload.exit").read_text() == "0\n"

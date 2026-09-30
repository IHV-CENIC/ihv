"""Exercise the deployed Qdrant copy script against a small source API."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread

import pytest
import yaml


MANIFEST = Path("storage/k8s/qdrant-snapshot-east.yaml")
SNAPSHOT_NAME = "full-snapshot-2026-09-30-00-00-00.snapshot"


@pytest.mark.parametrize("corrupt_download", [False, True])
def test_copy_publishes_only_a_matching_east_snapshot(
    tmp_path: Path, corrupt_download: bool
) -> None:
    expected = b"complete Qdrant snapshot"
    downloaded = b"corrupt Qdrant snapshot!" if corrupt_download else expected
    deleted: list[str] = []

    class Source(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def reply(self, data: object) -> None:
            body = json.dumps({"result": data}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/collections":
                self.reply({"collections": [{"name": "ihv_chunks"}]})
            elif self.path == "/collections/ihv_chunks":
                self.reply({"points_count": 3})
            elif self.path == "/snapshots/" + SNAPSHOT_NAME:
                self.send_response(200)
                self.send_header("Content-Length", str(len(downloaded)))
                self.end_headers()
                self.wfile.write(downloaded)
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            if self.path != "/snapshots?wait=true":
                self.send_error(404)
                return
            self.reply(
                {
                    "name": SNAPSHOT_NAME,
                    "size": len(expected),
                    "checksum": hashlib.sha256(expected).hexdigest(),
                    "creation_time": "2026-09-30T00:00:00",
                }
            )

        def do_DELETE(self) -> None:
            deleted.append(self.path)
            self.reply(True)

    resources = list(yaml.safe_load_all(MANIFEST.read_text()))
    code = resources[1]["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0][
        "args"
    ][0]
    assert 'base = "http://qdrant:6333"' in code
    assert 'root = Path("/backup")' in code
    with ThreadingHTTPServer(("127.0.0.1", 0), Source) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            code = code.replace(
                'base = "http://qdrant:6333"',
                f'base = "http://127.0.0.1:{server.server_port}"',
            ).replace('root = Path("/backup")', f"root = Path({str(tmp_path)!r})")
            result = subprocess.run(
                [sys.executable, "-c", code], capture_output=True, text=True, timeout=15
            )
        finally:
            server.shutdown()
            thread.join()

    assert deleted == ["/snapshots/" + SNAPSHOT_NAME]
    assert not (tmp_path / "snapshots" / (SNAPSHOT_NAME + ".part")).exists()
    target = tmp_path / "snapshots" / SNAPSHOT_NAME
    receipt = tmp_path / "receipts" / (SNAPSHOT_NAME + ".json")
    latest = tmp_path / "latest-success"
    if corrupt_download:
        assert result.returncode != 0
        assert "differs from the Qdrant checksum" in result.stderr
        assert not target.exists()
        assert not receipt.exists()
        assert not latest.exists()
    else:
        assert result.returncode == 0, result.stderr
        assert target.read_bytes() == expected
        recorded = json.loads(receipt.read_text())["sha256"]
        assert recorded == hashlib.sha256(expected).hexdigest()
        assert latest.read_text() == SNAPSHOT_NAME + "\n"

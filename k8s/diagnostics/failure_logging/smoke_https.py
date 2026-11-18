"""Exercise webhook delivery against an isolated local HTTPS receiver."""

from typing import Any

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading

from k8s.failure_logging.send_k8s_failure_alert import AlertTransition, send_transition

events: list[dict[str, Any]] = []


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        events.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    certificate, key = root / "cert.pem", root / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-keyout",
            str(key),
            "-out",
            str(certificate),
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate, key)
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    worker = threading.Thread(target=server.serve_forever)
    worker.start()
    os.environ.update(
        {
            "SSL_CERT_FILE": str(certificate),
            "FAILURE_ALERT_WEBHOOK_URL": f"https://127.0.0.1:{server.server_port}/alerts",
            "FAILURE_ALERT_STATE_BACKEND": "file",
            "FAILURE_ALERT_STATE_FILE": str(root / "state.json"),
            "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
            "SEND_RECOVERY_ALERTS": "1",
            "FAILURE_ALERT_AUDIT_REQUIRED": "0",
        }
    )
    for name in ("FAILURE_ALERT_AUDIT_URL", "FAILURE_ALERT_AUDIT_TOKEN"):
        os.environ.pop(name, None)
    try:
        for status in ("failing", "failing", "ok"):
            send_transition(
                AlertTransition("cronjob", "local-test", "local-test", status=status)
            )
        assert [event["notification_kind"] for event in events] == ["failure", "recovery"], (
            events
        )
        print("PASS: real HTTPS failure/recovery delivery and duplicate suppression")
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()

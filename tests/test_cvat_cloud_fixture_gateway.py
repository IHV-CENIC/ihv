"""Exercise offline cloud reads and reject writes and path escapes over HTTP."""

from functools import partial
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

from storage.recovery.cvat_cloud_fixture_gateway import Handler


def test_fixture_gateway_contains_reads_and_rejects_mutations(tmp_path):
    root = tmp_path / "cloud"
    root.mkdir()
    frame = root / "_cvat" / "frame.png"
    frame.parent.mkdir()
    frame.write_bytes(b"0123456789")
    outside = tmp_path / "secret"
    outside.write_bytes(b"private")
    (frame.parent / "link").symlink_to(outside)
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, root=root)) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            cases = [
                ("HEAD", "/ihv-cenic/_cvat/frame.png", {}, 200, b""),
                ("GET", "/ihv-cenic/_cvat/frame.png", {}, 200, b"0123456789"),
                ("GET", "/ihv-cenic/_cvat/frame.png", {"Range": "bytes=2-5"}, 206, b"2345"),
                ("GET", "/ihv-cenic/_cvat/frame.png", {"Range": "bytes=10-11"}, 416, None),
                ("GET", "/ihv-cenic/_cvat/link", {}, 404, None),
                ("GET", "/ihv-cenic/_cvat/../../secret", {}, 404, None),
                ("PUT", "/ihv-cenic/_cvat/frame.png", {}, 405, None),
                ("DELETE", "/ihv-cenic/_cvat/frame.png", {}, 405, None),
            ]
            for method, path, headers, status, expected in cases:
                with closing(HTTPConnection(*server.server_address, timeout=2)) as client:
                    client.request(method, path, headers=headers)
                    response = client.getresponse()
                    assert response.status == status
                    body = response.read()
                    if expected is not None:
                        assert body == expected
            assert frame.read_bytes() == b"0123456789"
            assert outside.read_bytes() == b"private"
        finally:
            server.shutdown()
            thread.join(timeout=2)

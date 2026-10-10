"""Serve only staged CVAT objects to an isolated, offline restore fixture."""

from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


class Handler(BaseHTTPRequestHandler):
    """Allow complete and single-range reads under the staged cloud root."""

    def __init__(self, *args, root: Path, **kwargs):
        self.root = root.resolve()
        super().__init__(*args, **kwargs)

    def log_message(self, format, *args):
        """Keep signed URLs and authentication headers out of fixture logs."""

    def read_object(self):
        """Validate a bucket-relative path before serving the local file."""
        path = unquote(urlsplit(self.path).path)
        prefix = "/ihv-cenic/_cvat/"
        if not path.startswith(prefix):
            self.send_error(404)
            return
        target = (self.root / path.removeprefix("/ihv-cenic/")).resolve()
        if not target.is_relative_to(self.root) or not target.is_file():
            self.send_error(404)
            return
        size = target.stat().st_size
        start, end, status = 0, size - 1, 200
        selected = self.headers.get("Range")
        if selected:
            match = re.fullmatch(r"bytes=(\d+)-(\d*)", selected)
            if not match:
                self.send_error(416)
                return
            start = int(match[1])
            end = min(int(match[2]) if match[2] else size - 1, size - 1)
            if not 0 <= start <= end:
                self.send_error(416)
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "GET":
            with target.open("rb") as stream:
                stream.seek(start)
                remaining = end - start + 1
                while remaining:
                    chunk = stream.read(min(1024 * 1024, remaining))
                    if not chunk:
                        raise OSError("Staged cloud file changed during read")
                    self.wfile.write(chunk)
                    remaining -= len(chunk)

    do_GET = read_object
    do_HEAD = read_object

    def reject_write(self):
        """Reject every object mutation."""
        self.send_error(405)

    do_PUT = reject_write
    do_POST = reject_write
    do_DELETE = reject_write
    do_PATCH = reject_write


def main():
    """Bind the fixture gateway only to loopback."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", 9000), partial(Handler, root=args.root)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()

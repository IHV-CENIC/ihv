"""Preserve verified queue batches before authorizing source acknowledgements.

The native agent sends compressed batches over a private duplex stream. This module
returns an acknowledgement permit only after validation, durable storage and readback.
Credentials and observation values never enter the returned receipts.
"""

from __future__ import annotations

import base64
import binascii
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any, TextIO

MAX_FRAME_BYTES = 3 * 1024**2
MAX_BATCH_BYTES = 4 * 1024**2
MIN_FREE_BYTES = 10 * 1024**3


def _decode(request: dict[str, Any], expected_index: int) -> bytes:
    if request.get("type") != "batch" or request.get("index") != expected_index:
        raise ValueError("Unexpected archive batch index or type.")
    count = request.get("count")
    if type(count) is not int or not 1 <= count <= 250:
        raise ValueError("Archive batch count is outside the admitted range.")
    try:
        data = base64.b64decode(request["data"], validate=True)
    except (KeyError, ValueError, binascii.Error) as error:
        raise ValueError("Archive batch encoding is invalid.") from error
    if len(data) > MAX_FRAME_BYTES:
        raise ValueError("Compressed archive batch exceeds the limit.")
    if hashlib.sha256(data).hexdigest() != request.get("sha256"):
        raise ValueError("Archive batch hash does not match.")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            decoded = stream.read(MAX_BATCH_BYTES + 1)
    except (EOFError, OSError) as error:
        raise ValueError("Archive compression is invalid.") from error
    if len(decoded) > MAX_BATCH_BYTES:
        raise ValueError("Decoded archive batch exceeds the limit.")
    try:
        rows = [json.loads(row) for row in decoded.splitlines()]
        if len(rows) != count:
            raise ValueError("Archive count does not match the saved records.")
        for row in rows:
            body = base64.b64decode(row["body_b64"], validate=True)
            if len(body) > 65536 or hashlib.sha256(body).hexdigest() != row["body_sha256"]:
                raise ValueError("Archived message body is invalid.")
            base64.b64decode(row["properties_b64"], validate=True)
            if not all(isinstance(row[x], str) for x in ["exchange", "routing_key"]):
                raise ValueError("Archived routing metadata is invalid.")
    except (KeyError, TypeError, binascii.Error, json.JSONDecodeError) as error:
        raise ValueError("Archive record schema is invalid.") from error
    return data


def _sync_file(fd: int) -> None:
    os.fsync(fd)
    if sys.platform == "darwin":
        import fcntl

        fcntl.fcntl(fd, fcntl.F_FULLFSYNC)


def _sync_directory_chain(directory: Path) -> None:
    current = directory.resolve()
    while True:
        fd = os.open(current, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
        if current == current.parent:
            break
        current = current.parent


def store_batch(
    directory: Path, request: dict[str, Any], *, expected_index: int
) -> dict[str, Any]:
    """Validate and durably save one batch without overwriting prior evidence."""
    data = _decode(request, expected_index)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if directory.is_symlink():
        raise ValueError("Archive directory must not be a symbolic link.")
    if shutil.disk_usage(directory).free < MIN_FREE_BYTES + len(data):
        raise OSError("Archive storage has insufficient free space.")
    os.chmod(directory, 0o700)
    path = directory / f"{expected_index:08d}.jsonl.gz"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            _sync_file(stream.fileno())
        if hashlib.sha256(path.read_bytes()).hexdigest() != request["sha256"]:
            raise OSError("Archive readback hash does not match.")
        parent = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    except BaseException:
        # Keep incomplete files for diagnosis. No receipt is returned on failure.
        raise
    receipt = {
        "index": expected_index,
        "count": request["count"],
        "sha256": request["sha256"],
        "bytes": len(data),
        "path": str(path),
    }
    receipt_path = directory / f"{expected_index:08d}.receipt.json"
    receipt_fd = os.open(receipt_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(receipt_fd, "w") as stream:
        json.dump(receipt, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        _sync_file(stream.fileno())
    if json.loads(receipt_path.read_text()) != receipt:
        raise OSError("Archive receipt readback does not match.")
    _sync_directory_chain(directory)
    return receipt


def _read_frame(stream: TextIO) -> dict[str, Any]:
    line = stream.readline(MAX_FRAME_BYTES * 2 + 1)
    if not line:
        raise ValueError("Archive stream ended before confirmation.")
    if len(line) > MAX_FRAME_BYTES * 2 or not line.endswith("\n"):
        raise ValueError("Archive protocol frame exceeds the limit.")
    value = json.loads(line)
    if not isinstance(value, dict):
        raise ValueError("Archive protocol frame must be an object.")
    return value


def archive_stream(
    incoming: TextIO, outgoing: TextIO, directory: Path, *, max_bytes: int
) -> dict[str, Any]:
    """Archive the stream and permit acknowledgements only for durable batches."""
    index = 1
    records = 0
    total_bytes = 0
    receipts: list[dict[str, Any]] = []
    while True:
        frame = _read_frame(incoming)
        if frame.get("type") == "done":
            if frame.get("records") != records:
                raise ValueError("Archive completion count does not match.")
            return {"records": records, "bytes": total_bytes, "batches": receipts}
        data = _decode(frame, index)
        if total_bytes + len(data) > max_bytes:
            raise ValueError("Archive transfer exceeds the admitted storage limit.")
        receipt = store_batch(directory, frame, expected_index=index)
        outgoing.write(json.dumps({"ack_index": index, "sha256": receipt["sha256"]}) + "\n")
        outgoing.flush()
        confirmation = _read_frame(incoming)
        if confirmation != {"type": "acked", "index": index, "count": receipt["count"]}:
            raise ValueError("Archive acknowledgement confirmation does not match.")
        receipts.append(receipt)
        records += receipt["count"]
        total_bytes += receipt["bytes"]
        index += 1

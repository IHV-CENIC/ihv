"""Stream complete PostgreSQL table fingerprints without a server-side sort."""

from __future__ import annotations

from contextlib import ExitStack
import hashlib
import heapq
from pathlib import Path
import re
import tempfile
import time
from typing import Any

from psycopg2 import sql


CHUNK_BYTES = 8 * 1024 * 1024
MAX_BYTES = 1024 * 1024 * 1024
ROW = re.compile(rb"[0-9a-f]{32}")


class _SortedRows:
    """Bound, validate, and locally order the COPY stream before hashing it."""

    def __init__(self, directory: Path, max_bytes: int, timeout_seconds: float):
        self.directory = directory
        self.max_bytes = max_bytes
        self.deadline = time.monotonic() + timeout_seconds
        self.bytes = 0
        self.rows = 0
        self.pending = b""
        self.chunk: list[bytes] = []
        self.parts: list[Path] = []

    def check_deadline(self) -> None:
        if time.monotonic() >= self.deadline:
            raise TimeoutError("Table fingerprint exceeded its deadline")

    def flush(self) -> None:
        if not self.chunk:
            return
        self.check_deadline()
        self.chunk.sort()
        self.check_deadline()
        path = self.directory / str(len(self.parts))
        with path.open("xb") as stream:
            stream.writelines(self.chunk)
        path.chmod(0o600)
        self.parts.append(path)
        self.chunk.clear()

    def write(self, data: bytes | str) -> int:
        self.check_deadline()
        raw = data.encode("ascii") if isinstance(data, str) else data
        if self.bytes + len(raw) > self.max_bytes:
            raise ValueError("Table fingerprint exceeds its byte limit")
        self.bytes += len(raw)
        lines = (self.pending + raw).split(b"\n")
        self.pending = lines.pop()
        if len(self.pending) > 32:
            raise ValueError("Invalid row fingerprint")
        for line in lines:
            if ROW.fullmatch(line) is None:
                raise ValueError("Invalid row fingerprint")
            self.chunk.append(line + b"\n")
            self.rows += 1
            if len(self.chunk) * 33 >= CHUNK_BYTES:
                self.flush()
        return len(raw)

    def result(self) -> dict[str, int | str]:
        if self.pending:
            raise ValueError("Incomplete row fingerprint")
        self.flush()
        digest = hashlib.sha256()
        rows = 0
        with ExitStack() as stack:
            streams = [stack.enter_context(path.open("rb")) for path in self.parts]
            for line in heapq.merge(*streams):
                self.check_deadline()
                digest.update(line)
                rows += 1
        self.check_deadline()
        if rows != self.rows or self.bytes != rows * 33:
            raise ValueError("Row fingerprint count changed during local ordering")
        return {"rows": rows, "sortedRowMD5StreamSHA256": digest.hexdigest()}


def table_fingerprint(
    cursor: Any,
    schema: str,
    table: str,
    scratch_directory: Path,
    *,
    max_bytes: int = MAX_BYTES,
    timeout_seconds: float = 600,
) -> dict[str, int | str]:
    """Hash all ONLY-table rows in the caller's snapshot, preserving multiplicity.

    The caller owns its transaction, SQL statement timeout, and cancellation.
    COPY streams fixed-width row MD5 values. Local ordering preserves the prior
    C-ordered fingerprint contract; it does not make MD5 collision resistant.
    Temporary runs use at most max_bytes, 8 MiB row chunks, and 128 open files.
    The one-GiB hard ceiling keeps the merge within that descriptor bound.
    """
    if not 0 < max_bytes <= MAX_BYTES or not 0 < timeout_seconds < float("inf"):
        raise ValueError("Invalid table fingerprint limits")
    with tempfile.TemporaryDirectory(
        prefix="ihv-table-fingerprint-", dir=scratch_directory
    ) as temporary:
        rows = _SortedRows(Path(temporary), max_bytes, timeout_seconds)
        query = sql.SQL(
            "COPY (SELECT md5(row_to_json(t)::text) FROM ONLY {}.{} t) TO STDOUT"
        ).format(sql.Identifier(schema), sql.Identifier(table))
        cursor.copy_expert(query, rows)
        return rows.result()

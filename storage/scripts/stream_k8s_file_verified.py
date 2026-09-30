"""Copy one Pod file in bounded chunks and verify its complete local ciphertext."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Callable

BLOCK_BYTES = 1024 * 1024
BLOCKS_PER_CHUNK = 32
MAX_ATTEMPTS = 3


def copy_verified(
    *,
    namespace: str,
    pod: str,
    source: str,
    destination: Path,
    expected_size: int,
    expected_sha256: str,
    blocks_per_chunk: int = BLOCKS_PER_CHUNK,
    run: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run,
) -> dict[str, object]:
    """Read only the named Pod file; publish a local file after byte and hash checks."""

    if not namespace or not pod or not source.startswith("/"):
        raise ValueError("namespace, Pod, and absolute source path are required")
    if expected_size <= 0 or blocks_per_chunk <= 0:
        raise ValueError("size and blocks per chunk must be positive")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected SHA-256 must be 64 lowercase hexadecimal characters")
    if destination.exists():
        raise FileExistsError(destination)

    partial = destination.with_name(destination.name + ".partial")
    chunk_bytes = BLOCK_BYTES * blocks_per_chunk
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(partial, flags, 0o600)
    try:
        with os.fdopen(fd, "wb") as output:
            for offset in range(0, expected_size, chunk_bytes):
                wanted = min(chunk_bytes, expected_size - offset)
                command = [
                    "kubectl",
                    "-n",
                    namespace,
                    "exec",
                    pod,
                    "--",
                    "dd",
                    f"if={source}",
                    f"bs={BLOCK_BYTES}",
                    f"skip={offset // BLOCK_BYTES}",
                    f"count={blocks_per_chunk}",
                ]
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    try:
                        result = run(
                            command,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,
                            timeout=120,
                            check=False,
                        )
                    except subprocess.TimeoutExpired:
                        continue
                    if result.returncode == 0 and len(result.stdout) == wanted:
                        output.write(result.stdout)
                        break
                else:
                    raise RuntimeError(
                        f"Pod file chunk at byte {offset} failed after {MAX_ATTEMPTS} attempts"
                    )
            output.flush()
            os.fsync(output.fileno())

        if partial.stat().st_size != expected_size:
            raise RuntimeError("local file size does not match the expected byte count")
        digest = hashlib.sha256()
        with partial.open("rb") as saved:
            for chunk in iter(lambda: saved.read(chunk_bytes), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected_sha256:
            raise RuntimeError("local file SHA-256 does not match the expected digest")

        os.link(partial, destination)
        partial.unlink()
        return {"bytes": expected_size, "sha256": expected_sha256, "output": str(destination)}
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--namespace", required=True)
    parser.add_argument("--pod", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    result = copy_verified(
        namespace=args.namespace,
        pod=args.pod,
        source=args.source,
        destination=args.output,
        expected_size=args.size,
        expected_sha256=args.sha256,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Validate YOLO26 model artifacts shared by staging and runtime consumers.

The provenance writer and detector backend use this module so the digest written beside a
reviewed checkpoint is computed by the same streaming implementation that validates the
checkpoint before inference.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def sha256_file(path: Path) -> str:
    """Return the SHA-256 digest of a file without loading it into memory.

    Args:
        path: Model artifact to read in one-mebibyte chunks.

    Returns:
        Lowercase hexadecimal SHA-256 digest.

    Raises:
        OSError: If the artifact cannot be opened or read.
    """

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


__all__ = ["sha256_file"]

"""Stable identity and database paths shared by upload selection and baseline carry."""

import hashlib
import json
from pathlib import Path


def upload_identity(endpoint: str | None, bucket: str, prefix: str) -> str:
    """Identify one exact uploader destination, retaining its trailing-slash contract."""
    return hashlib.sha256(json.dumps([endpoint, bucket, prefix]).encode()).hexdigest()


def baseline_path(directory: Path, identity: str, source: Path) -> Path:
    """Locate the durable baseline for one destination and resolved local source root."""
    name = hashlib.sha256(json.dumps([identity, str(source.resolve())]).encode()).hexdigest()
    return directory / f"{name}.sqlite"

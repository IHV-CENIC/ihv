"""Emit a credential-free local archive health summary."""

from __future__ import annotations

import json
import os

from dashboard.chirpstack.local_archive.repository import ArchiveRepository


def main() -> int:
    """Initialize additive schema and prove the archive database is queryable."""

    dsn = os.getenv("ARCHIVE_POSTGRES_DSN", "")
    if not dsn:
        raise ValueError("ARCHIVE_POSTGRES_DSN is required")
    repository = ArchiveRepository(dsn)
    repository.initialize()
    print(json.dumps(repository.summary(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

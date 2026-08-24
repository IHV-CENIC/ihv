"""Emit a credential-free local archive health summary."""

from __future__ import annotations

import json
import os

from dashboard.chirpstack.local_archive.delivery_repository import (
    ArchiveDeliveryRepository,
)
from dashboard.chirpstack.local_archive.schema import initialize_archive_database


def main() -> int:
    """Initialize additive schema and prove the archive database is queryable."""

    dsn = os.getenv("ARCHIVE_POSTGRES_DSN", "")
    if not dsn:
        raise ValueError("ARCHIVE_POSTGRES_DSN is required")
    initialize_archive_database(dsn)
    delivery_repository = ArchiveDeliveryRepository(dsn)
    print(json.dumps(delivery_repository.summary(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

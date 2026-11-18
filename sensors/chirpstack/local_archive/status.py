"""Emit a credential-free local archive health summary."""

from __future__ import annotations

import json

from sensors.chirpstack.local_archive.delivery_repository import (
    ArchiveDeliveryRepository,
)
from common.config.environment import required_raw_env


def main() -> int:
    """Read the archive summary without acquiring schema-change locks."""

    dsn = required_raw_env("ARCHIVE_POSTGRES_DSN")
    delivery_repository = ArchiveDeliveryRepository(dsn)
    print(json.dumps(delivery_repository.summary(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

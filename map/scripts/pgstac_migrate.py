"""Migrate PgSTAC and drain maintenance through a fresh administrative connection."""

from __future__ import annotations

from importlib.metadata import version
import json


TARGET_VERSION = "0.10.0"


def main() -> None:
    """Apply the pinned migration and reject incomplete post-commit maintenance."""
    from pypgstac.db import PgstacDB
    from pypgstac.migrate import Migrate

    if version("pypgstac") != TARGET_VERSION:
        raise RuntimeError("The installed pypgstac package does not match the target")

    class FreshMaintenanceDB(PgstacDB):
        """Keep queued procedures outside the migration connection's changed role."""

        def run_queued(self) -> str:
            with PgstacDB(dsn=self.dsn) as maintenance:
                return maintenance.run_queued()

    with FreshMaintenanceDB() as database:
        installed = Migrate(database).run_migration(TARGET_VERSION)
        if installed != TARGET_VERSION:
            raise RuntimeError("PgSTAC did not reach the target version")

    # Migrate logs RuntimeError from maintenance after committing the schema.
    # A fresh final check turns that incomplete state into a failing command.
    with PgstacDB() as maintenance:
        maintenance.run_queued()
        if maintenance.version != TARGET_VERSION or maintenance.queue_length() != 0:
            raise RuntimeError("PgSTAC post-commit maintenance is incomplete")
    print(json.dumps({"pgstac": TARGET_VERSION, "queueLength": 0}))


if __name__ == "__main__":
    main()

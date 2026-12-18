"""Locate the ThingsBoard PostgreSQL database that a replay command reads.

The fleet backfill and the Dragino numeric history rebuild read device and telemetry rows from
the ThingsBoard read replica. Both take the same five ``--tb-*`` options. The sensor
reconciliation Job keeps its own connection on purpose: it uses the primary host, a read-only
session, and a password file.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Any

import psycopg2

DEFAULT_HOST = "thingsboard-native-postgres-r.nrp-thingsboard.svc.cluster.local"


def add_thingsboard_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the five ``--tb-*`` options of the database, with read-replica defaults.

    The options are ``--tb-host``, ``--tb-port``, ``--tb-db``, ``--tb-user``, and
    ``--tb-password-env``, the name of the variable that holds the password.
    """

    parser.add_argument("--tb-host", default=DEFAULT_HOST)
    parser.add_argument("--tb-port", type=int, default=5432)
    parser.add_argument("--tb-db", default="thingsboard")
    parser.add_argument("--tb-user", default="thingsboard")
    parser.add_argument("--tb-password-env", default="TB_PG_PASSWORD")


@dataclass(frozen=True)
class ThingsBoardDatabase:
    """Name one ThingsBoard PostgreSQL database. The password stays out of the settings.

    Attributes:
        host: PostgreSQL host.
        port: PostgreSQL port.
        dbname: Database name.
        user: Database user.
    """

    host: str
    port: int
    dbname: str
    user: str

    @classmethod
    def from_arguments(cls, args: argparse.Namespace) -> ThingsBoardDatabase:
        """Read the options that :func:`add_thingsboard_arguments` added."""

        return cls(host=args.tb_host, port=args.tb_port, dbname=args.tb_db, user=args.tb_user)

    def connect(self, password: str) -> Any:
        """Open one connection that waits at most 20 seconds to connect.

        Args:
            password: Password of ``user``, read from the variable that ``--tb-password-env``
                names.

        Returns:
            An open psycopg2 connection. The caller closes it.

        Raises:
            psycopg2.Error: If the connection fails.
        """

        return psycopg2.connect(
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            user=self.user,
            password=password,
            connect_timeout=20,
        )


__all__ = ["DEFAULT_HOST", "ThingsBoardDatabase", "add_thingsboard_arguments"]

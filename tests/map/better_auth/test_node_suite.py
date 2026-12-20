"""Run the Better Auth Node suite with an isolated PostgreSQL 18 database.

``npm test`` in ``map/better_auth`` runs the package tests one at a time. Two of them need
``IHV_AUTH_MIGRATION_TEST_DATABASE_URL``, a loopback database whose name starts with
``ihv_auth_migration_control``, so this test gives them one on the ``postgres_tcp`` server.
"""

import os
from pathlib import Path
import re
import subprocess

import psycopg2

from tests.support.postgres_runtime_test_support import postgres_tcp as postgres_tcp

PACKAGE = Path(__file__).resolve().parents[3] / "map/better_auth"
DATABASE = "ihv_auth_migration_control"


def test_better_auth_node_suite_passes_without_skips(postgres_tcp: int) -> None:
    """Each Better Auth test, the database tests too, passes under ``npm test``."""
    connection = psycopg2.connect(
        host="127.0.0.1", port=postgres_tcp, user="testuser", dbname="postgres"
    )
    connection.autocommit = True
    try:
        with connection.cursor() as cursor:
            cursor.execute(f"create database {DATABASE}")
    finally:
        connection.close()
    url = f"postgresql://testuser:synthetic@127.0.0.1:{postgres_tcp}/{DATABASE}"
    result = subprocess.run(
        ["npm", "test"],
        cwd=PACKAGE,
        env=os.environ | {"IHV_AUTH_MIGRATION_TEST_DATABASE_URL": url},
        capture_output=True,
        text=True,
        timeout=300,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert re.search(r"^ℹ skipped 0$", output, re.MULTILINE), output

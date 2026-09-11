"""Share an isolated PostgreSQL server for SQL integration contracts."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import psycopg2
import pytest


@pytest.fixture(scope="module")
def postgres_socket():
    """Run an isolated database over a private Unix socket, with no TCP listener."""
    initdb = shutil.which("initdb")
    pg_config = shutil.which("pg_config")
    configured = os.getenv("INFLUX_TEST_POSTGRES_BIN")
    if configured:
        bindir = Path(configured)
    elif initdb:
        bindir = Path(initdb).resolve().parent
    elif pg_config:
        bindir = Path(subprocess.check_output([pg_config, "--bindir"], text=True).strip())
    else:
        pytest.skip("PostgreSQL server tools are required for runtime database tests")
    if not (bindir / "postgres").exists():
        pytest.skip("PostgreSQL server binary is unavailable")
    with tempfile.TemporaryDirectory(prefix="ihv-pg-", dir="/tmp") as root:
        data = Path(root) / "data"
        subprocess.run(
            [
                str(bindir / "initdb"),
                "-D",
                str(data),
                "-A",
                "trust",
                "-U",
                "testuser",
                "--no-locale",
                "-E",
                "UTF8",
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )
        with (Path(root) / "postgres.log").open("w") as output:
            process = subprocess.Popen(
                [str(bindir / "postgres"), "-D", str(data), "-k", root, "-h", "", "-F"],
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            try:
                for _ in range(100):
                    try:
                        connection = psycopg2.connect(
                            host=root, user="testuser", dbname="postgres"
                        )
                        connection.close()
                        break
                    except psycopg2.OperationalError:
                        if process.poll() is not None:
                            pytest.fail((Path(root) / "postgres.log").read_text())
                        time.sleep(0.05)
                else:
                    pytest.fail("temporary PostgreSQL did not start")
                yield root
            finally:
                process.terminate()
                process.wait(timeout=15)

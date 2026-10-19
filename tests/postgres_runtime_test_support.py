"""Share an isolated PostgreSQL server for SQL integration contracts."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

import psycopg2
import pytest


POSTGRES_18_BIN_DIRS = (
    Path("/opt/homebrew/opt/postgresql@18/bin"),
    Path("/usr/local/opt/postgresql@18/bin"),
    Path("/usr/lib/postgresql/18/bin"),
)


def postgres_bin_dir() -> Path:
    """Select a complete PostgreSQL 18 toolset, honoring an explicit directory override."""
    configured = os.getenv("INFLUX_TEST_POSTGRES_BIN")
    candidates = [Path(configured)] if configured else list(POSTGRES_18_BIN_DIRS)
    if not configured:
        for name in ("postgres", "initdb"):
            executable = shutil.which(name)
            if executable:
                candidates.append(Path(executable).resolve().parent)
        pg_config = shutil.which("pg_config")
        if pg_config:
            try:
                candidates.append(
                    Path(
                        subprocess.check_output(
                            [pg_config, "--bindir"],
                            text=True,
                            stderr=subprocess.PIPE,
                            timeout=5,
                        ).strip()
                    )
                )
            except (OSError, subprocess.SubprocessError):
                pass
    for bindir in dict.fromkeys(candidates):
        if not all(
            os.access(bindir / name, os.X_OK) for name in ("initdb", "postgres", "psql")
        ):
            continue
        try:
            versions = [
                subprocess.check_output(
                    [str(bindir / name), "--version"],
                    text=True,
                    stderr=subprocess.PIPE,
                    timeout=5,
                )
                for name in ("initdb", "postgres", "psql")
            ]
        except (OSError, subprocess.SubprocessError):
            continue
        if all(re.search(r"\(PostgreSQL\) 18(?:\.|\s|$)", version) for version in versions):
            return bindir
    if configured:
        pytest.fail(
            "INFLUX_TEST_POSTGRES_BIN must contain working PostgreSQL 18 "
            f"initdb, postgres, and psql tools: {configured}"
        )
    pytest.skip("PostgreSQL 18 server tools are required. Set INFLUX_TEST_POSTGRES_BIN.")


@pytest.fixture(scope="module")
def postgres_socket():
    """Run an isolated database over a private Unix socket, with no TCP listener."""
    bindir = postgres_bin_dir()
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

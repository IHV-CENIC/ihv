"""Exercise guarded role creation against an isolated PostgreSQL server."""

import os
from contextlib import closing
from pathlib import Path
import shutil
import subprocess

import psycopg2
import pytest
import yaml

from tests.postgres_runtime_test_support import postgres_socket  # noqa: F401


def run_bootstrap(socket, system_identifier, script="map/k8s/postgis-regional-roles.sql"):
    """Execute the maintained psql script with the supplied source identity."""
    configured = os.getenv("INFLUX_TEST_POSTGRES_BIN")
    executable = str(Path(configured) / "psql") if configured else shutil.which("psql")
    assert executable
    return subprocess.run(
        [
            executable,
            "-X",
            "-h",
            socket,
            "-U",
            "testuser",
            "-d",
            "postgres",
            "-v",
            f"expected_system_identifier={system_identifier}",
            "-f",
            script,
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_bootstrap_checks_identity_ownership_and_preserves_roles(postgres_socket):  # noqa: F811
    """Reject unsafe targets atomically and allow repeated setup on the owned source."""
    with closing(
        psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    ) as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("SELECT system_identifier::text FROM pg_control_system()")
            identifier = cursor.fetchone()[0]
            result = run_bootstrap(postgres_socket, "0")
            assert result.returncode != 0
            assert "Source database identity" in result.stderr
            cursor.execute("SELECT count(*) FROM pg_roles WHERE rolname = 'postgres'")
            assert cursor.fetchone()[0] == 0
            cursor.execute("CREATE ROLE streaming_replica NOLOGIN")
            result = run_bootstrap(postgres_socket, identifier)
            assert result.returncode != 0
            assert "owned role contract" in result.stderr

            cursor.execute("SELECT count(*) FROM pg_roles WHERE rolname = 'postgres'")
            assert cursor.fetchone()[0] == 0
            cursor.execute("DROP ROLE streaming_replica")
            for _ in range(2):
                result = run_bootstrap(postgres_socket, identifier)
                assert result.returncode == 0, result.stderr
            cursor.execute(
                "SELECT rolname, rolsuper, rolreplication, rolpassword, rolcanlogin "
                "FROM pg_authid WHERE rolname IN ('postgres', 'streaming_replica') "
                "ORDER BY rolname"
            )
            assert cursor.fetchall() == [
                ("postgres", True, False, None, True),
                ("streaming_replica", False, True, None, True),
            ]
            cursor.execute("ALTER ROLE streaming_replica SUPERUSER")
            result = run_bootstrap(postgres_socket, identifier)
            assert result.returncode != 0
            assert "owned role contract" in result.stderr


def test_postgresql_parses_regional_auth_rules(postgres_socket):  # noqa: F811
    """Parse the maintained rules with PostgreSQL without changing active authentication."""
    manifest = yaml.safe_load(Path("map/k8s/postgis-regional-auth.yaml").read_text())
    with closing(
        psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    ) as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("SHOW hba_file")
            path = Path(cursor.fetchone()[0])
            original = path.read_bytes()
            try:
                path.write_text(manifest["data"]["pg_hba.conf"])
                cursor.execute(
                    "SELECT line_number, error FROM pg_hba_file_rules WHERE error IS NOT NULL"
                )
                assert cursor.fetchall() == [
                    (6, "hostssl record cannot match because SSL is disabled")
                ]
                cursor.execute(
                    "SELECT type, database, user_name, auth_method FROM pg_hba_file_rules "
                    "WHERE user_name = ARRAY['streaming_replica'] ORDER BY line_number"
                )
                assert cursor.fetchall() == [
                    ("local", ["all"], ["streaming_replica"], "reject"),
                    ("local", ["replication"], ["streaming_replica"], "reject"),
                    ("hostssl", ["replication"], ["streaming_replica"], "cert"),
                    ("host", ["replication"], ["streaming_replica"], "reject"),
                    ("host", ["all"], ["streaming_replica"], "reject"),
                ]
            finally:
                path.write_bytes(original)


@pytest.mark.parametrize(
    "script",
    ["map/k8s/postgis-metrics-role.sql", "yolo/k8s/cvat-postgres-metrics-role.sql"],
)
def test_metrics_role_is_guarded_and_cannot_write_or_escalate(postgres_socket, script):  # noqa: F811
    """Create only the monitor role, reject changed ownership, and test its privileges."""
    with closing(
        psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    ) as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("SELECT system_identifier::text FROM pg_control_system()")
            identifier = cursor.fetchone()[0]
            assert run_bootstrap(postgres_socket, "0", script).returncode != 0
            cursor.execute("CREATE ROLE cnpg_metrics_exporter NOLOGIN")
            assert run_bootstrap(postgres_socket, identifier, script).returncode != 0
            cursor.execute("DROP ROLE cnpg_metrics_exporter")
            for _ in range(2):
                result = run_bootstrap(postgres_socket, identifier, script)
                assert result.returncode == 0, result.stderr
            cursor.execute("CREATE TABLE public.metrics_privilege_probe (value integer)")
            with closing(
                psycopg2.connect(
                    host=postgres_socket, user="cnpg_metrics_exporter", dbname="postgres"
                )
            ) as metrics:
                metrics.autocommit = True
                with metrics.cursor() as probe:
                    probe.execute("SELECT count(*) FROM pg_stat_activity")
                    assert probe.fetchone()[0] > 0
                    probe.execute("SELECT coalesce(sum(size),0) FROM pg_ls_waldir()")
                    assert probe.fetchone()[0] > 0
                    for sql in [
                        "INSERT INTO public.metrics_privilege_probe VALUES (1)",
                        "SET ROLE testuser",
                        "CREATE ROLE metrics_unexpected_role",
                    ]:
                        try:
                            probe.execute(sql)
                        except psycopg2.errors.InsufficientPrivilege:
                            pass
                        else:
                            raise AssertionError("Metrics role exceeded monitor privileges")
            cursor.execute("CREATE ROLE metrics_extra_grantor")
            cursor.execute("GRANT pg_monitor TO metrics_extra_grantor WITH ADMIN OPTION")
            cursor.execute(
                "GRANT pg_monitor TO cnpg_metrics_exporter WITH ADMIN OPTION "
                "GRANTED BY metrics_extra_grantor"
            )
            result = run_bootstrap(postgres_socket, identifier, script)
            assert result.returncode != 0 and "owned role contract" in result.stderr
            cursor.execute(
                "REVOKE pg_monitor FROM cnpg_metrics_exporter GRANTED BY metrics_extra_grantor"
            )
            cursor.execute("ALTER ROLE cnpg_metrics_exporter SUPERUSER")
            result = run_bootstrap(postgres_socket, identifier, script)
            assert result.returncode != 0 and "owned role contract" in result.stderr

            cursor.execute("DROP TABLE public.metrics_privilege_probe")
            cursor.execute("DROP ROLE cnpg_metrics_exporter")
            cursor.execute("DROP ROLE metrics_extra_grantor")

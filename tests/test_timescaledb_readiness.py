"""Verify the declared SQL probe fails closed and application routing honors it."""

from contextlib import closing
import os
from pathlib import Path
import shutil
import subprocess

import psycopg2
import yaml

from tests.postgres_runtime_test_support import postgres_socket  # noqa: F401

ROOT = Path("sensors/influxdb/runtime")


def test_probe_rejects_sql_login_failure_and_recovers(postgres_socket):  # noqa: F811
    """Run the manifest's actual probe against PostgreSQL, including denied SQL login."""
    sidecar = yaml.safe_load((ROOT / "timescaledb-readiness.patch.yaml").read_text())["spec"][
        "initContainers"
    ][0]
    command = sidecar["readinessProbe"]["exec"]["command"].copy()
    bindir = os.environ.get("INFLUX_TEST_POSTGRES_BIN")
    command[0] = str(Path(bindir) / "psql") if bindir else shutil.which("psql")
    assert command[0], "psql is required for the readiness test"
    env = {
        **os.environ,
        **{item["name"]: item["value"] for item in sidecar["env"] if "value" in item},
    }
    env.update(PGHOST=postgres_socket, PGUSER="readiness_probe_test")
    with closing(
        psycopg2.connect(host=postgres_socket, user="testuser", dbname="postgres")
    ) as connection:
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute("CREATE ROLE readiness_probe_test LOGIN")
            try:

                def probe():
                    return subprocess.run(
                        command, env=env, capture_output=True, text=True, timeout=5
                    )

                assert probe().returncode == 0
                cursor.execute("ALTER ROLE readiness_probe_test NOLOGIN")
                denied = probe()
                assert denied.returncode != 0
                assert "not permitted to log in" in denied.stderr
                cursor.execute("ALTER ROLE readiness_probe_test LOGIN")
                assert probe().returncode == 0
                env["PGHOST"] = str(Path(postgres_socket) / "missing")
                assert probe().returncode != 0
            finally:
                cursor.execute("DROP ROLE readiness_probe_test")


def test_application_service_filters_unready_pods_and_nonwriters():
    """Prevent clients from bypassing readiness through Patroni's selectorless Service."""
    service = yaml.safe_load((ROOT / "timescaledb-ready-service.yaml").read_text())
    assert service["spec"]["selector"] == {
        "application": "spilo",
        "cluster-name": "thingsboard-timescaledb",
        "spilo-role": "master",
    }
    assert not service["spec"].get("publishNotReadyAddresses", False)
    sidecar = yaml.safe_load((ROOT / "timescaledb-readiness.patch.yaml").read_text())["spec"][
        "initContainers"
    ][0]
    assert sidecar["restartPolicy"] == "Always"
    assert "startupProbe" not in sidecar, "SQL startup gating would deadlock database startup"
    for name in ["influxdb-timescaledb-bridge.yaml", "influxdb-watchdog.yaml"]:
        manifest = yaml.safe_load((ROOT / name).read_text())
        spec = manifest["spec"]
        if manifest["kind"] == "CronJob":
            spec = spec["jobTemplate"]["spec"]
        env = spec["template"]["spec"]["containers"][0]["env"]
        assert (
            next(item["value"] for item in env if item["name"] == "POSTGRES_HOST")
            == service["metadata"]["name"]
        )
    certificates = list(
        yaml.safe_load_all((ROOT / "timescaledb-certificates.yaml").read_text())
    )
    server = next(
        doc
        for doc in certificates
        if doc["metadata"]["name"] == "thingsboard-timescaledb-native-server"
    )
    assert service["metadata"]["name"] in server["spec"]["dnsNames"]


def test_external_replica_slots_survive_source_reconciliation():
    """Every independent replica slot must be owned by Patroni before a writer rollout."""
    source = yaml.safe_load((ROOT / "timescaledb-replication-source.patch.yaml").read_text())[
        "spec"
    ]
    for name in ["timescaledb-east.yaml", "timescaledb-pacific.yaml"]:
        documents = list(yaml.safe_load_all((ROOT / name).read_text()))
        replica = next(doc for doc in documents if doc["kind"] == "postgresql")
        slot = next(
            item["value"]
            for item in replica["spec"]["env"]
            if item["name"] == "STANDBY_PRIMARY_SLOT_NAME"
        )
        assert source["patroni"]["slots"][slot]["type"] == "physical"
    assert source["postgresql"]["parameters"]["max_slot_wal_keep_size"] == "4096"

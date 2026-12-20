"""Verify the declared SQL probe fails closed and application routing honors it."""

from contextlib import closing
import os
from pathlib import Path
import subprocess

import psycopg2
import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource
from tests.support.postgres_runtime_test_support import postgres_bin_dir, postgres_socket  # noqa: F401

ROOT = Path("sensors/influxdb/runtime")


def test_probe_rejects_sql_login_failure_and_recovers(postgres_socket):  # noqa: F811
    """Run the manifest's actual probe against PostgreSQL, including denied SQL login."""
    sidecar = yaml.safe_load((ROOT / "timescaledb-readiness.patch.yaml").read_text())["spec"][
        "initContainers"
    ][0]
    command = sidecar["readinessProbe"]["exec"]["command"].copy()
    command[0] = str(postgres_bin_dir() / "psql")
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


def test_probe_runs_psql_directly_with_cpu_for_one_probe_per_period():
    """Skip Debian's Perl wrapper, and fit one probe in the sidecar's CPU quota per period."""
    sidecar = yaml.safe_load((ROOT / "timescaledb-readiness.patch.yaml").read_text())["spec"][
        "initContainers"
    ][0]
    # /usr/bin/psql is the Perl pg_wrapper. It cost 38 ms of CPU in each 51 ms probe.
    assert sidecar["readinessProbe"]["exec"]["command"][0] == "/usr/lib/postgresql/17/bin/psql"
    # A direct probe used 13 to 19 ms of CPU on December 18. At 100m the 10 ms quota of each
    # 100 ms CFS period throttled every probe, and CPUThrottlingHigh fired.
    limit = sidecar["resources"]["limits"]["cpu"]
    assert limit.endswith("m") and int(limit[:-1]) // 10 >= 20


def test_database_pod_stays_guaranteed_within_one_cpu():
    """Keep requests equal to limits, and the database and its probe at one CPU together."""
    database = yaml.safe_load((ROOT / "timescaledb-resources.patch.yaml").read_text())["spec"]
    sidecar = yaml.safe_load((ROOT / "timescaledb-readiness.patch.yaml").read_text())["spec"][
        "initContainers"
    ][0]
    # One sidecar with a request below its limit made the 16 GiB Pod Burstable on December 18,
    # and a Burstable Pod gets a high OOM score.
    for resources in (database["resources"], sidecar["resources"]):
        assert resources["requests"] == resources["limits"]
    # IHVPodCPUUnderutilized judges only Pods that request more than one CPU.
    requests = [r["resources"]["requests"]["cpu"] for r in (database, sidecar)]
    assert sum(int(cpu.removesuffix("m")) for cpu in requests) <= 1000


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
    certificates = manifest_documents(ROOT / "timescaledb-certificates.yaml")
    server = manifest_resource(
        certificates, "Certificate", "thingsboard-timescaledb-native-server"
    )
    assert service["metadata"]["name"] in server["spec"]["dnsNames"]


def test_external_replica_slots_survive_source_reconciliation():
    """Every independent replica slot must be owned by Patroni before a writer rollout."""
    source = yaml.safe_load((ROOT / "timescaledb-replication-source.patch.yaml").read_text())[
        "spec"
    ]
    for name in ["timescaledb-east.yaml", "timescaledb-pacific.yaml"]:
        documents = manifest_documents(ROOT / name)
        replica = manifest_resource(documents, "postgresql")
        slot = next(
            item["value"]
            for item in replica["spec"]["env"]
            if item["name"] == "STANDBY_PRIMARY_SLOT_NAME"
        )
        assert source["patroni"]["slots"][slot]["type"] == "physical"
    assert source["postgresql"]["parameters"]["max_slot_wal_keep_size"] == "4096"


def test_single_writer_stays_primary_when_the_api_refuses_writes():
    """Keep the one-instance writer primary in a DCS fault, and change no other setting."""
    patch = yaml.safe_load((ROOT / "timescaledb-failsafe.patch.yaml").read_text())
    # On December 19 etcd refused writes, and Patroni made the database read-only for 33
    # minutes. With no other member in its failsafe topology, a failsafe leader keeps the
    # primary role.
    assert patch == {"spec": {"patroni": {"failsafe_mode": True}}}


def test_sidecar_exits_on_sigterm():
    """Let the sidecar's PID 1 handle SIGTERM, so a writer restart skips the grace period."""
    import signal
    import sys
    import time

    sidecar = yaml.safe_load((ROOT / "timescaledb-readiness.patch.yaml").read_text())["spec"][
        "initContainers"
    ][0]
    command = sidecar["command"].copy()
    assert command[0] == "python3"
    command[0] = sys.executable
    process = subprocess.Popen(command)
    try:
        # Wait until Python runs the script, so the signal meets the script's handler.
        time.sleep(1)
        process.send_signal(signal.SIGTERM)
        # A container's PID 1 ignores a signal it has no handler for. On December 20 the
        # sidecar ignored SIGTERM, and the writer Pod waited the full 300 s grace period.
        # Without a handler the process here dies by the signal and returns -15.
        assert process.wait(timeout=5) == 0
    finally:
        process.kill()

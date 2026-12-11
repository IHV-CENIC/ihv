"""Verify ThingsBoard PostgreSQL WAL archiving: its settings, credential copy, and alert."""

from base64 import b64encode
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_documents, manifest_resource
from tests.support.prometheus_alert_test_support import promtool_series, replay_alert_rule
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).parents[2]
NATIVE = ROOT / "sensors/thingsboard/k8s/native"
REGIONAL = ROOT / "sensors/thingsboard/k8s/regional"
ARCHIVE_SECRET = "thingsboard-wal-archive-s3"
METRICS_SERVICE = {
    "namespace": "nrp-thingsboard",
    "service": "thingsboard-native-postgres-metrics",
}
SECRET_VALUES = {"AWS_ACCESS_KEY_ID": "id-7f3a", "AWS_SECRET_ACCESS_KEY": "key-91c2"}
# Segments that wait for upload: none, or one more each minute from minute 11.
NO_READY = "0+0x60"
HUNG_READY = "0+0x10 1+1x50"


def _source_secret(values: dict[str, str]) -> dict[str, Any]:
    """Return ``ihv-cenic/s3-credentials`` as kubectl prints it, with an extra endpoint key."""
    data = {key: b64encode(value.encode()).decode() for key, value in values.items()}
    data["S3_ENDPOINT_URL"] = b64encode(b"https://s3-west.example").decode()
    return {"data": data}


def _copy_secret(tmp_path: Path, source: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    """Run the copy script with a fake kubectl that serves ``source`` and records the apply."""
    (tmp_path / "source.json").write_text(json.dumps(source))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "kubectl"
    write_executable(
        fake,
        "#!/usr/bin/env bash\n"
        'if [[ "$*" == "-n ihv-cenic get secret s3-credentials -o json" ]]; then\n'
        '  cat "$FAKE_DIR/source.json"; exit 0\n'
        "fi\n"
        'if [[ "$1" == apply ]]; then\n'
        '  printf "%s\\n" "$*" > "$FAKE_DIR/apply-args"; cat > "$FAKE_DIR/applied.json"\n'
        '  echo "secret/thingsboard-wal-archive-s3 serverside-applied"; exit 0\n'
        "fi\n"
        "exit 64\n",
    )
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_DIR": str(tmp_path)}
    return subprocess.run(
        ["bash", str(NATIVE / "sync_wal_archive_secret.sh")],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_primary_archives_wal_to_east_without_deleting_archived_objects():
    """Archive WAL and base backups to the East bucket, and delete no archived object.

    A ``retentionPolicy`` would let CloudNativePG delete archived objects, and each deletion
    needs our approval.
    """
    backup = yaml.safe_load((NATIVE / "00-postgres.yaml").read_text())["spec"]["backup"]
    assert backup["target"] == "prefer-standby"
    assert "retentionPolicy" not in backup
    store = backup["barmanObjectStore"]
    assert store["destinationPath"] == (
        "s3://ihv-cenic/IHV/BACKUPS/cnpg-wal/thingsboard-native-postgres"
    )
    assert store["endpointURL"] == "https://s3-east.nrp-nautilus.io"
    assert store["s3Credentials"] == {
        "accessKeyId": {"name": ARCHIVE_SECRET, "key": "AWS_ACCESS_KEY_ID"},
        "secretAccessKey": {"name": ARCHIVE_SECRET, "key": "AWS_SECRET_ACCESS_KEY"},
    }
    assert store["wal"] == {"compression": "gzip", "maxParallel": 2}
    assert store["data"] == {"compression": "gzip"}


def test_regional_replicas_have_no_backup_section():
    """Keep backups off the regional replicas, which stream from West and archive nothing."""
    replicas = manifest_documents(REGIONAL / "postgres-replicas.yaml")
    assert len(replicas) == 3
    assert [replica["spec"].get("backup") for replica in replicas] == [None, None, None]


@pytest.mark.parametrize(
    ("in_recovery", "failed_at", "archived_at", "ready", "eval_time", "fires"),
    [
        pytest.param("0+0x60", "0+0x60", "300+60x60", NO_READY, "30m", False, id="archiving"),
        # A three-minute S3 outage that recovers must not page.
        pytest.param(
            "0+0x60",
            "0+0x5 360 420 480+0x52",
            "300+0x8 540+60x51",
            NO_READY,
            "20m",
            False,
            id="burst-then-recovery",
        ),
        pytest.param(
            "0+0x60",
            "0+0x5 360+60x54",
            "300+0x60",
            NO_READY,
            "30m",
            True,
            id="primary-failing",
        ),
        # A standby keeps the archiver statistics from its time as primary.
        pytest.param(
            "1+0x60",
            "0+0x5 360+0x54",
            "300+0x60",
            NO_READY,
            "30m",
            False,
            id="standby-keeps-an-old-failure",
        ),
        # A hung archive command fails nothing, so only the waiting segments show it.
        pytest.param(
            "0+0x60", "0+0x60", "300+0x60", HUNG_READY, "50m", True, id="hung-archive-command"
        ),
        # A quiet database archives nothing for hours and has no segment that waits.
        pytest.param(
            "0+0x60", "0+0x60", "300+0x60", NO_READY, "50m", False, id="quiet-database"
        ),
        pytest.param(
            "0+0x60",
            "0+0x60",
            "300+60x60",
            "0+0x10 3+0x50",
            "50m",
            False,
            id="backlog-while-archiving",
        ),
        pytest.param(
            "1+0x60", "0+0x60", "300+0x60", HUNG_READY, "50m", False, id="standby-ready-files"
        ),
    ],
)
def test_primary_wal_archive_failure_alerts_before_the_wal_volume_fills(
    tmp_path, in_recovery, failed_at, archived_at, ready, eval_time, fires
):
    """Page while the primary cannot archive WAL, because WAL then stays on its volume.

    The monitor keeps each metric that the rule reads. It also keeps the count of WAL files
    that wait for upload, which the README names for the responder.
    """
    series = {
        "cnpg_pg_replication_in_recovery": (in_recovery, "0+0x60"),
        "cnpg_pg_stat_archiver_last_failed_time": (failed_at, "360+60x60"),
        "cnpg_pg_stat_archiver_last_archived_time": (archived_at, "300+0x60"),
    }
    documents = manifest_documents(REGIONAL / "postgres-monitoring.yaml")
    monitor = manifest_resource(documents, "ServiceMonitor")
    keep = monitor["spec"]["endpoints"][0]["metricRelabelings"][0]["regex"]
    for name in (*series, "cnpg_collector_pg_wal_archive_status"):
        assert re.fullmatch(keep, name), name
    document = yaml.safe_load((REGIONAL / "postgres-alerts.yaml").read_text())
    rule = next(
        item
        for group in document["spec"]["groups"]
        for item in group["rules"]
        if item.get("alert") == "IHVThingsBoardWALArchiveFailing"
    )
    assert rule["labels"]["severity"] == "critical"
    pod_labels = {**METRICS_SERVICE, "pod": "thingsboard-native-postgres-5"}
    # A failing primary in another namespace must not page.
    other_namespace = {**pod_labels, "namespace": "other"}
    inputs = [
        {"series": promtool_series(name, labels), "values": values}
        for name, (own, foreign) in series.items()
        for labels, values in ((pod_labels, own), (other_namespace, foreign))
    ] + [
        {
            "series": promtool_series(
                "cnpg_collector_pg_wal_archive_status", {**labels, "value": "ready"}
            ),
            "values": values,
        }
        for labels, values in ((pod_labels, ready), (other_namespace, HUNG_READY))
    ]
    expected = (
        [
            {
                "exp_labels": {**rule["labels"], **METRICS_SERVICE},
                "exp_annotations": rule["annotations"],
            }
        ]
        if fires
        else []
    )
    replay_alert_rule(tmp_path, rule, inputs, expected, eval_time)


def test_archive_secret_copy_writes_only_the_two_keys_and_prints_no_value(tmp_path):
    """Copy only the two S3 keys that archiving needs into the ThingsBoard namespace.

    The script prints no key value. A server-side apply keeps the values out of the
    last-applied annotation.
    """
    source = _source_secret(SECRET_VALUES)
    result = _copy_secret(tmp_path, source)
    assert result.returncode == 0, result.stdout + result.stderr
    applied = json.loads((tmp_path / "applied.json").read_text())
    assert applied["metadata"]["name"] == ARCHIVE_SECRET
    assert applied["metadata"]["namespace"] == "nrp-thingsboard"
    assert applied["data"] == {key: source["data"][key] for key in SECRET_VALUES}
    assert "--server-side" in (tmp_path / "apply-args").read_text()
    output = result.stdout + result.stderr
    for key, value in SECRET_VALUES.items():
        assert value not in output
        assert source["data"][key] not in output


@pytest.mark.parametrize("missing", sorted(SECRET_VALUES))
def test_archive_secret_copy_applies_nothing_when_a_key_is_missing(tmp_path, missing):
    """Name a missing key and apply nothing, so the archive keeps its last credential."""
    values = {key: value for key, value in SECRET_VALUES.items() if key != missing}
    result = _copy_secret(tmp_path, _source_secret(values))
    assert result.returncode != 0
    assert missing in result.stderr
    assert not (tmp_path / "applied.json").exists()

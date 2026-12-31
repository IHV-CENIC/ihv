"""Verify ThingsBoard PostgreSQL WAL archiving: its settings, credential copy, and alert."""

from base64 import b64encode
import json
import os
from pathlib import Path
import subprocess
from typing import Any

import pytest
import yaml

from tests.support.k8s_manifest_support import manifest_documents
from tests.support.shell_script_test_support import write_executable

ROOT = Path(__file__).parents[3]
NATIVE = ROOT / "sensors/thingsboard/k8s/native"
REGIONAL = ROOT / "sensors/thingsboard/k8s/regional"
ARCHIVE_SECRET = "thingsboard-wal-archive-s3"
SECRET_VALUES = {"AWS_ACCESS_KEY_ID": "id-7f3a", "AWS_SECRET_ACCESS_KEY": "key-91c2"}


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


def _megabytes(size: str) -> int:
    units = {"MB": 1, "GB": 1024, "Mi": 1, "Gi": 1024}
    return int(size[:-2]) * units[size[-2:]]


def test_primary_keeps_the_wal_of_one_refresh_interval_for_the_hibernated_mirrors():
    """Keep more WAL than one 12-hour refresh interval, so a woken mirror streams again.

    The mirrors hold no slot on the primary, and CloudNativePG keeps no barman archive. In
    December 2026 a day was about 288 segments of 16 MB.
    """
    spec = yaml.safe_load((NATIVE / "00-postgres.yaml").read_text())["spec"]
    assert "backup" not in spec
    parameters = spec["postgresql"]["parameters"]
    keep = _megabytes(parameters["wal_keep_size"])
    # 18 hours: the 12-hour interval, the refresh itself, and a margin for busier hours.
    assert keep >= 288 * 16 * 18 // 24
    # The kept WAL and one checkpoint distance fit on the WAL volume.
    assert keep + _megabytes(parameters["max_wal_size"]) <= _megabytes(
        spec["walStorage"]["size"]
    )


def test_regional_replicas_have_no_backup_section():
    """Keep backups off the regional replicas, which stream from West and archive nothing."""
    replicas = manifest_documents(REGIONAL / "postgres-replicas.yaml")
    assert len(replicas) == 3
    assert [replica["spec"].get("backup") for replica in replicas] == [None, None, None]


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

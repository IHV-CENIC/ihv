"""Keep the Map PostGIS WAL archive image on the C library that sorted the existing indexes."""

from pathlib import Path
import re

import yaml

from k8s.images.native_image_catalog import NativeImage, load_native_image_catalog

ROOT = Path(__file__).parents[2]
DOCKERFILE = ROOT / "map/k8s/Dockerfile.postgis-archive"
REQUIREMENTS = ROOT / "map/k8s/postgis-archive-requirements.txt"
WRITER = ROOT / "map/k8s/postgis-west-recovery-20261002.yaml"
REPLICAS = ROOT / "map/k8s/postgis-regional-recovery-20261116.yaml"
# CloudNativePG calls these tools to archive, back up, and restore.
ARCHIVE_TOOLS = (
    "barman-cloud-backup",
    "barman-cloud-backup-list",
    "barman-cloud-backup-show",
    "barman-cloud-check-wal-archive",
    "barman-cloud-restore",
    "barman-cloud-wal-archive",
    "barman-cloud-wal-restore",
)


def _clusters(manifest: Path) -> list[dict]:
    documents = yaml.safe_load_all(manifest.read_text())
    return [item for item in documents if item and item["kind"] == "Cluster"]


def _catalog_entry() -> NativeImage:
    (entry,) = [
        item for item in load_native_image_catalog() if item.component == "map-postgis"
    ]
    return entry


def test_archive_image_starts_from_the_postgis_image_that_the_replicas_run():
    # The database collation en_US.utf8 sorts by bytes on musl. A glibc image sorts by
    # language rules, so the existing text indexes would be in the wrong order.
    (base,) = re.findall(r"^FROM (\S+)$", DOCKERFILE.read_text(), re.MULTILINE)
    assert re.fullmatch(r"postgis/postgis:[0-9.-]+-alpine@sha256:[0-9a-f]{64}", base)
    assert {cluster["spec"]["imageName"] for cluster in _clusters(REPLICAS)} == {base}


def test_archive_image_installs_barman_by_hash_and_checks_each_tool():
    lines = [
        line
        for line in REQUIREMENTS.read_text().splitlines()
        if line and not line.startswith("#")
    ]
    for line in lines:
        assert re.fullmatch(r"[a-z0-9-]+==[0-9a-z.]+ --hash=sha256:[0-9a-f]{64}", line), line
    assert {line.split("==")[0] for line in lines} >= {"barman", "boto3", "s3transfer"}
    assert any(line.startswith("barman==3.20.1 ") for line in lines)
    # The builder stages only the files in the sources list.
    staged = (ROOT / str(_catalog_entry().sources_file)).read_text().split()
    text = DOCKERFILE.read_text()
    (copied,) = re.findall(r"^COPY (\S+) ", text, re.MULTILINE)
    assert staged == [copied] == [str(REQUIREMENTS.relative_to(ROOT))]
    for option in ("--require-hashes", "--no-deps", "pip check"):
        assert option in text, option
    for tool in ARCHIVE_TOOLS:
        assert tool in text, tool
    assert "import boto3" in text


def test_archive_image_runs_as_the_account_that_owns_the_map_data():
    (writer,) = _clusters(WRITER)
    uid, gid = writer["spec"]["postgresUID"], writer["spec"]["postgresGID"]
    text = DOCKERFILE.read_text()
    assert f'test "$(id -u postgres):$(id -g postgres)" = {uid}:{gid}' in text
    assert re.search(rf"^USER {uid}:{gid}$", text, re.MULTILINE)

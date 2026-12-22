"""Keep the Map PostGIS WAL archive image and the West writer settings that use it.

The image must stay on the C library that sorted the existing indexes. The West writer must
run the published image and archive WAL to East without deleting archived objects.
"""

from pathlib import Path
import re

from k8s.images.native_image_catalog import NativeImage, load_native_image_catalog
from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_documents

ROOT = Path(__file__).parents[3]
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
    return [item for item in manifest_documents(manifest) if item["kind"] == "Cluster"]


def _catalog_entry() -> NativeImage:
    (entry,) = [
        item for item in load_native_image_catalog() if item.component == "map-postgis"
    ]
    return entry


def test_archive_image_starts_from_the_postgis_image_that_the_replicas_run():
    """Run each replica on the pinned Alpine PostGIS image or the archive image built on it."""
    # The database collation en_US.utf8 sorts by bytes on musl. A glibc image sorts by
    # language rules, so the existing text indexes would be in the wrong order.
    (base,) = re.findall(r"^FROM (\S+)$", DOCKERFILE.read_text(), re.MULTILINE)
    assert_pinned(base, "postgis/postgis", r"[0-9.-]+-alpine")
    # Replicas move from the base image to the writer's archive image one restart at a time.
    (writer,) = _clusters(WRITER)
    replica_images = {cluster["spec"]["imageName"] for cluster in _clusters(REPLICAS)}
    assert replica_images <= {base, writer["spec"]["imageName"]}


def test_archive_image_installs_barman_by_hash_and_checks_each_tool():
    """Install hashed, pinned Barman packages from the staged file and check each tool."""
    lines = [
        line
        for line in REQUIREMENTS.read_text().splitlines()
        if line and not line.startswith("#")
    ]
    for line in lines:
        assert re.fullmatch(r"[a-z0-9-]+==[0-9a-z.]+ --hash=sha256:[0-9a-f]{64}", line), line
    assert {line.split("==")[0] for line in lines} >= {"barman", "boto3", "s3transfer"}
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
    """Run the archive image as the UID and GID that own the West writer data."""
    (writer,) = _clusters(WRITER)
    uid, gid = writer["spec"]["postgresUID"], writer["spec"]["postgresGID"]
    text = DOCKERFILE.read_text()
    assert f'test "$(id -u postgres):$(id -g postgres)" = {uid}:{gid}' in text
    assert re.search(rf"^USER {uid}:{gid}$", text, re.MULTILINE)


def test_west_writer_runs_the_published_archive_image_with_its_version_tag():
    """Run the West writer on the published archive image with a PostgreSQL version tag."""
    # CloudNativePG reads the PostgreSQL version from the tag and rejects an inputs- tag.
    image = _catalog_entry().name
    (version,) = re.findall(r"'postgres \(PostgreSQL\) ([0-9.]+)'", DOCKERFILE.read_text())
    (writer,) = _clusters(WRITER)
    assert_pinned(
        writer["spec"]["imageName"], OUR_REGISTRY + image, rf"{re.escape(version)}-ihv\.[0-9]+"
    )


def test_west_writer_and_replicas_have_no_backup_section():
    """Archive the West writer with WAL-G, not with the barman archive of CloudNativePG.

    CloudNativePG 1.31.0 removes that archive. Its old objects in East stay as they are.
    """
    for cluster in _clusters(WRITER) + _clusters(REPLICAS):
        assert "backup" not in cluster["spec"], cluster["metadata"]["name"]

"""Keep the WAL archive image usable by the alert-audit cluster's existing data owner."""

from pathlib import Path
import re

from tests.support.k8s_manifest_support import manifest_resource


ROOT = Path(__file__).parents[2]
DOCKERFILE = ROOT / "k8s/monitoring/Dockerfile.alert-audit-postgres"


def _cluster_spec(manifest: str = "alert-audit-postgres.yaml") -> dict:
    return manifest_resource(ROOT / "k8s/monitoring" / manifest, "Cluster")["spec"]


def test_archive_image_names_the_account_that_owns_the_audit_data() -> None:
    """Give the image's postgres user the data owner's UID and GID, and run as that user."""
    # Peer authentication failed on December 5 when no account had the data owner's UID.
    spec = _cluster_spec()
    uid, gid = spec["postgresUID"], spec["postgresGID"]
    text = DOCKERFILE.read_text()
    assert f"groupmod --gid {gid} postgres" in text
    assert f"usermod --uid {uid} --gid {gid} postgres" in text
    assert re.search(rf"^USER {uid}:{gid}$", text, re.MULTILINE)


def test_archive_image_starts_from_the_pinned_cloudnativepg_barman_image() -> None:
    """Build from a digest-pinned CloudNativePG system image and check its barman WAL tool."""
    (base,) = re.findall(r"^FROM (\S+)$", DOCKERFILE.read_text(), re.MULTILINE)
    assert re.fullmatch(
        r"ghcr\.io/cloudnative-pg/postgresql:[0-9.]+-system-trixie@sha256:[0-9a-f]{64}", base
    )
    assert "barman-cloud-wal-archive --version" in DOCKERFILE.read_text()


def test_west_cluster_runs_the_published_archive_image_with_its_version_tag() -> None:
    """Run West on the cataloged archive image with a PostgreSQL version tag and a digest."""
    # CloudNativePG reads the PostgreSQL version from the tag and rejected an inputs- tag.
    rows = (ROOT / "k8s/images/native-image-catalog.tsv").read_text().splitlines()
    (image,) = [
        row.split("\t")[3] for row in rows if row.split("\t")[1:2] == ["alert-audit-postgres"]
    ]
    (version,) = re.findall(r"postgres \(PostgreSQL\) ([0-9.]+) ", DOCKERFILE.read_text())
    assert re.fullmatch(
        rf"gitlab-registry\.nrp-nautilus\.io/ihv-cenic1/ihv/{image}:"
        rf"{re.escape(version)}-ihv\.[0-9]+@sha256:[0-9a-f]{{64}}",
        _cluster_spec()["imageName"],
    )


def test_west_cluster_archives_wal_and_never_deletes_archived_objects() -> None:
    """Archive gzip WAL to the IHV backup bucket with no retention policy to delete objects."""
    backup = _cluster_spec()["backup"]
    store = backup["barmanObjectStore"]
    assert store["destinationPath"].startswith("s3://ihv-cenic/IHV/BACKUPS/")
    assert store["wal"]["compression"] == "gzip"
    # A retention policy lets CloudNativePG delete archived objects without approval.
    assert "retentionPolicy" not in backup


def test_east_mirror_runs_the_west_archive_image_and_data_owner() -> None:
    """Keep the East mirror on the same archive image and data owner as West."""
    # A failover makes East the writer, so it needs the same archive tools and owner.
    west, east = _cluster_spec(), _cluster_spec("alert-audit-postgres-east.yaml")
    for key in ("imageName", "postgresUID", "postgresGID"):
        assert east[key] == west[key], key

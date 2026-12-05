"""Keep the WAL archive image usable by the alert-audit cluster's existing data owner."""

from pathlib import Path
import re

import yaml


ROOT = Path(__file__).parents[2]
DOCKERFILE = ROOT / "k8s/monitoring/Dockerfile.alert-audit-postgres"


def _cluster_owner() -> tuple[int, int]:
    documents = yaml.safe_load_all(
        (ROOT / "k8s/monitoring/alert-audit-postgres.yaml").read_text()
    )
    spec = next(item for item in documents if item["kind"] == "Cluster")["spec"]
    return spec["postgresUID"], spec["postgresGID"]


def test_archive_image_names_the_account_that_owns_the_audit_data() -> None:
    # Peer authentication failed on December 5 when no account had the data owner's UID.
    uid, gid = _cluster_owner()
    text = DOCKERFILE.read_text()
    assert f"groupmod --gid {gid} postgres" in text
    assert f"usermod --uid {uid} --gid {gid} postgres" in text
    assert re.search(rf"^USER {uid}:{gid}$", text, re.MULTILINE)


def test_archive_image_starts_from_the_pinned_cloudnativepg_barman_image() -> None:
    (base,) = re.findall(r"^FROM (\S+)$", DOCKERFILE.read_text(), re.MULTILINE)
    assert re.fullmatch(
        r"ghcr\.io/cloudnative-pg/postgresql:[0-9.]+-system-trixie@sha256:[0-9a-f]{64}", base
    )
    assert "barman-cloud-wal-archive --version" in DOCKERFILE.read_text()

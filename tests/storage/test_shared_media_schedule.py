"""Exercise scheduled mirror manifests and their real worker entry point."""

from __future__ import annotations

import copy
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
import yaml

from storage.recovery import shared_media_mirror as mirror
from storage.recovery import shared_media_schedule as schedule


ROOT = Path(__file__).resolve().parents[2]
IMAGE_REPOSITORY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-s3-mirror"
INPUTS = "a" * 64
IMAGE = IMAGE_REPOSITORY + "@sha256:" + "b" * 64
WEST_UID = "803d19fb-3f5e-4c01-a0f6-47682faaa819"
DESTINATION_UID = "bf336bc3-bfa1-45df-b678-9b492aa771e9"
WEST_NODES = ["west-a", "west-b"]
DESTINATION_NODES = ["mirror-a", "mirror-b", "mirror-c"]


def _baseline(region: str) -> dict:
    path = ROOT / f"storage/k8s/ihv-data-cephfs-{region}-mirror.yaml"
    (writer,) = [
        row for row in yaml.safe_load_all(path.read_text()) if row["kind"] == "CronJob"
    ]
    return writer


def _claim(name: str, uid: str) -> dict:
    return {
        "metadata": {"name": name, "namespace": "ihv-cenic", "uid": uid},
        "status": {"phase": "Bound"},
    }


def _receipt() -> dict:
    return {
        "status": "published",
        "image": IMAGE_REPOSITORY + ":inputs-" + INPUTS,
        "inputs_sha256": INPUTS,
        "immutable_image": IMAGE,
    }


@pytest.mark.parametrize(
    "region,destination", [("east", "ihv-data-cephfs-east-v1"), ("pacific", "ihv-data-cephfs")]
)
def test_render_preserves_writer_and_scopes_indexed_reader_mounts(
    region: str, destination: str
) -> None:
    """Keep the original writer identity and make only the relay writable to readers."""
    base = _baseline(region)
    (original_worker,) = base["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"]
    original_worker["args"] = ["--bwlimit", "175M"]
    saved = copy.deepcopy(base)
    destination_region = "us-east" if region == "east" else "us-west"
    manifest = schedule.render_schedule(
        base,
        _receipt(),
        INPUTS,
        [_claim("ihv-data-cephfs-west-v1", WEST_UID), _claim(destination, DESTINATION_UID)],
        WEST_NODES,
        DESTINATION_NODES,
        destination_region=destination_region,
    )
    assert base == saved
    assert manifest["kind"] == "List"
    writer, west, destination_reader = manifest["items"]
    assert writer["metadata"] == base["metadata"]
    assert (
        writer["spec"]["schedule"]
        == west["spec"]["schedule"]
        == destination_reader["spec"]["schedule"]
    )
    for cron in manifest["items"]:
        job = cron["spec"]["jobTemplate"]["spec"]
        pod = job["template"]["spec"]
        assert cron["spec"]["suspend"] and cron["spec"]["concurrencyPolicy"] == "Forbid"
        assert job["activeDeadlineSeconds"] == 72000
        assert pod["automountServiceAccountToken"] is False
        (worker,) = pod["containers"]
        assert worker["image"] == IMAGE
        assert "--verification-cronjob" in worker["args"]
        assert cron["metadata"]["name"] in worker["args"]
    writer_worker = writer["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    assert writer_worker["resources"]["limits"]["memory"] == "4Gi"
    assert writer_worker["args"][:2] == original_worker["args"]
    for cron, count, claim in ((west, 2, "source"), (destination_reader, 3, "mirror")):
        job = cron["spec"]["jobTemplate"]["spec"]
        assert job["completions"] == job["parallelism"] == count
        assert job["completionMode"] == "Indexed"
        pod = job["template"]["spec"]
        assert pod["nodeSelector"]["topology.kubernetes.io/region"] == (
            "us-west" if claim == "source" else destination_region
        )
        affinity = job["template"]["spec"]["affinity"]["podAntiAffinity"]
        (term,) = affinity["requiredDuringSchedulingIgnoredDuringExecution"]
        assert term["matchLabelKeys"] == ["batch.kubernetes.io/job-name"]
        (worker,) = job["template"]["spec"]["containers"]
        mounts = {mount["mountPath"]: mount for mount in worker["volumeMounts"]}
        assert mounts["/source"] == {"name": claim, "mountPath": "/source", "readOnly": True}
        assert mounts["/verification"] == {
            "name": "mirror",
            "mountPath": "/verification",
            "subPath": ".ihv-mirror/verification",
        }
        assert set(mounts) == {"/source", "/verification", "/tmp"}


@pytest.mark.parametrize("fault", ["archive", "unbound", "replacement", "duplicate-host"])
def test_reject_unqualified_schedule_inputs(fault: str) -> None:
    """Reject stale image inputs and ambiguous claim or reader placement inputs."""
    receipt = _receipt()
    claims = [
        _claim("ihv-data-cephfs-west-v1", WEST_UID),
        _claim("ihv-data-cephfs-east-v1", DESTINATION_UID),
    ]
    hosts = WEST_NODES.copy()
    if fault == "archive":
        receipt["inputs_sha256"] = "f" * 64
    elif fault == "unbound":
        claims[1]["status"]["phase"] = "Pending"
    elif fault == "replacement":
        claims[1]["metadata"]["uid"] = WEST_UID
    else:
        hosts.append(hosts[0])
    with pytest.raises(ValueError):
        schedule.render_schedule(
            _baseline("east"),
            receipt,
            INPUTS,
            claims,
            hosts,
            DESTINATION_NODES,
            destination_region="us-east",
        )


def test_scheduled_worker_joins_same_session_from_distinct_job_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Bind the writer and indexed reader to the same minute and destination."""
    observed: dict = {}

    def copy_media(*_, verification_relay, **_options):
        observed["writer"] = verification_relay.run

    def read_shards(_source, _relay, run, _role, _claim, slot, **_options):
        observed["reader"] = run, slot

    monkeypatch.setattr(mirror, "copy_media", copy_media)
    monkeypatch.setattr(mirror.verification, "read_shards", read_shards)
    monkeypatch.setattr(mirror.os, "statvfs", lambda _: SimpleNamespace(f_flag=os.ST_RDONLY))
    monkeypatch.setenv("IHV_MIRROR_NAMESPACE", "ihv-cenic")
    monkeypatch.setenv("IHV_MIRROR_JOB_NAME", "writer-29927823")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mirror",
            "copy",
            "--verification-cronjob",
            "writer",
            "--west-claim",
            WEST_UID,
            "--east-claim",
            DESTINATION_UID,
        ],
    )
    mirror.main()
    monkeypatch.setenv("IHV_MIRROR_JOB_NAME", "reader-29927823")
    monkeypatch.setenv("IHV_MIRROR_READER_INDEX", "2")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mirror",
            "read-shards",
            "--verification-cronjob",
            "reader",
            "--proof-role",
            "east",
            "--claim-uid",
            DESTINATION_UID,
            "--east-claim",
            DESTINATION_UID,
        ],
    )
    mirror.main()
    assert observed["writer"].startswith("20261126T050300Z-")
    assert observed["reader"] == (observed["writer"], 2)


@pytest.mark.parametrize(
    "job_name", ["wrong-owner-29927823", "mirror-manual", "mirror-029927823"]
)
def test_reject_job_without_native_scheduled_identity(
    job_name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Never join a relay from a manually named or mismatched Job."""
    monkeypatch.setenv("IHV_MIRROR_JOB_NAME", job_name)
    monkeypatch.setenv("IHV_MIRROR_NAMESPACE", "ihv-cenic")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mirror",
            "copy",
            "--verification-cronjob",
            "mirror",
            "--west-claim",
            WEST_UID,
            "--east-claim",
            DESTINATION_UID,
        ],
    )
    with pytest.raises(SystemExit, match="2"):
        mirror.main()

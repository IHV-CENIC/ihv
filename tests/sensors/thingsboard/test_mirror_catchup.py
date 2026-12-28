"""Tests of the catch-up Job of a hibernated ThingsBoard mirror."""

from __future__ import annotations

import pytest
import yaml

from common.io.nrp_preflight import check_manifest, manifest_warnings
from sensors.thingsboard import mirror_catchup
from sensors.thingsboard.mirror_catchup import (
    STORAGE_ENV,
    catchup_job,
    mirror_cluster,
    receiver_deployment,
)

FIRST = "0000000B00000090000000CD"


@pytest.mark.parametrize("region", ["east", "south-east", "pacific"])
def test_job_fills_only_the_wal_claim_of_the_mirror_in_its_region(region):
    """The Job mounts the mirror's WAL claim and runs where the mirror runs."""
    mirror = mirror_cluster(region)

    job = catchup_job(FIRST, mirror, receiver_deployment())

    pod = job["spec"]["template"]["spec"]
    (container,) = pod["containers"]
    assert job["metadata"]["name"] == f"thingsboard-postgres-{region}-catchup-00000090000000cd"
    assert job["metadata"]["namespace"] == "nrp-thingsboard"
    claims = [
        v["persistentVolumeClaim"]["claimName"]
        for v in pod["volumes"]
        if "persistentVolumeClaim" in v
    ]
    assert claims == [f"thingsboard-postgres-{region}-1-wal"]
    assert {"name": "wal", "mountPath": "/var/lib/postgresql/wal"} in container["volumeMounts"]
    assert pod["nodeSelector"] == mirror["spec"]["affinity"]["nodeSelector"]
    if "nodeAffinity" in mirror["spec"]["affinity"]:
        assert pod["affinity"]["nodeAffinity"] == mirror["spec"]["affinity"]["nodeAffinity"]
    else:
        assert "affinity" not in pod
    assert "tolerations" not in pod


def test_job_runs_the_catch_up_module_in_the_receiver_image_as_postgres():
    """The Job runs the module from the first missing segment, as uid 26, with no API token."""
    receiver = receiver_deployment()
    (wal_receive,) = receiver["spec"]["template"]["spec"]["containers"]

    job = catchup_job(FIRST, mirror_cluster("south-east"), receiver)

    pod = job["spec"]["template"]["spec"]
    (container,) = pod["containers"]
    assert container["image"] == wal_receive["image"]
    assert container["command"] == [
        "python3",
        "-m",
        "storage.recovery.walg.walg_catchup",
        "--first",
        FIRST,
        "--pg-wal",
        "/var/lib/postgresql/wal/pg_wal",
    ]
    assert pod["securityContext"] == {"runAsNonRoot": True, "runAsUser": 26, "runAsGroup": 26}
    assert pod["automountServiceAccountToken"] is False
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert job["spec"]["backoffLimit"] == 0


def test_job_takes_only_the_storage_settings_of_thereceiver_deployment():
    """The Job reads the archive with the receiver's keys, and gets no database settings."""
    receiver = receiver_deployment()
    (wal_receive,) = receiver["spec"]["template"]["spec"]["containers"]

    job = catchup_job(FIRST, mirror_cluster("east"), receiver)

    (container,) = job["spec"]["template"]["spec"]["containers"]
    assert {e["name"] for e in container["env"]} == STORAGE_ENV
    expected = [e for e in wal_receive["env"] if e["name"] in STORAGE_ENV]
    assert container["env"] == expected
    keys = [e for e in container["env"] if e["name"].startswith("AWS_") and "valueFrom" in e]
    assert {e["valueFrom"]["secretKeyRef"]["name"] for e in keys} == {
        "thingsboard-wal-archive-s3"
    }


@pytest.mark.parametrize("region", ["east", "south-east", "pacific"])
def test_job_meets_the_nrp_policy_checks(region):
    """The rendered Job has no preflight blocker and no warning."""
    job = catchup_job(FIRST, mirror_cluster(region), receiver_deployment())

    assert check_manifest(job) == []
    assert manifest_warnings(job) == []


def test_job_refuses_a_bad_segment_and_a_mirror_with_more_instances():
    """A first name that is no segment, or a mirror with two instances, gives no Job."""
    mirror = mirror_cluster("east")
    with pytest.raises(ValueError):
        catchup_job("nope", mirror, receiver_deployment())
    mirror["spec"]["instances"] = 2
    with pytest.raises(ValueError):
        catchup_job(FIRST, mirror, receiver_deployment())


def test_main_prints_the_job_of_the_named_region(capsys):
    """The command prints one Job from the committed manifests."""
    assert mirror_catchup.main(["--region", "pacific", "--first", FIRST]) == 0

    job = yaml.safe_load(capsys.readouterr().out)
    assert job["kind"] == "Job"
    assert job["metadata"]["labels"]["ihv-cenic/mirror"] == "thingsboard-postgres-pacific"

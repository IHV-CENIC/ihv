"""Exercise scheduled mirror manifests and their real worker entry point."""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
from subprocess import TimeoutExpired
import sys
from types import SimpleNamespace

import pytest
import yaml

from storage.recovery import shared_media_mirror as mirror
from storage.recovery import shared_media_rounds as rounds
from storage.recovery import shared_media_schedule as schedule


ROOT = Path(__file__).resolve().parents[2]
IMAGE_REPOSITORY = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-s3-mirror"
INPUTS = "a" * 64
IMAGE = IMAGE_REPOSITORY + "@sha256:" + "b" * 64
WEST_UID = "803d19fb-3f5e-4c01-a0f6-47682faaa819"
DESTINATION_UID = "bf336bc3-bfa1-45df-b678-9b492aa771e9"
WEST_NODES = ["west-a", "west-b"]
DESTINATION_NODES = ["mirror-a", "mirror-b", "mirror-c"]


def test_round_launcher_waits_for_the_next_assignment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Create only fresh Jobs with proof work under the same writer and deadline."""
    claims = [
        _claim("ihv-data-cephfs-west-v1", WEST_UID),
        _claim("ihv-data-cephfs-east-v1", DESTINATION_UID),
    ]
    plan = schedule.render_schedule(
        _baseline("east"),
        _receipt(),
        INPUTS,
        claims,
        WEST_NODES,
        DESTINATION_NODES,
        destination_region="us-east",
    )
    cron = plan["items"][0]
    prefix = cron["metadata"]["name"]
    start = datetime(2026, 11, 27, 10, 13, tzinfo=UTC)
    minute = int(start.timestamp()) // 60
    writer = {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": f"{prefix}-{minute}",
            "namespace": "ihv-cenic",
            "uid": "writer-uid",
            "annotations": {
                "batch.kubernetes.io/cronjob-scheduled-timestamp": start.isoformat(),
            },
            "ownerReferences": [
                {
                    "apiVersion": "batch/v1",
                    "kind": "CronJob",
                    "name": prefix,
                    "uid": "cron-uid",
                    "controller": True,
                },
            ],
        },
        "spec": copy.deepcopy(cron["spec"]["jobTemplate"]["spec"]),
        "status": {"active": 1, "startTime": start.isoformat()},
    }
    checked = start + timedelta(hours=1)
    workspace = tmp_path / mirror.verification.scheduled_session(
        writer["metadata"]["name"], prefix, "ihv-cenic", DESTINATION_UID
    )
    workspace.mkdir()
    (workspace / "binding.json").write_text(
        json.dumps([workspace.name, DESTINATION_UID, "8" * 32, "writer-uid"])
    )
    entries = {
        "west": [{"claim": WEST_UID, "pin": "a" * 64}] * 2,
        "east": [{"claim": DESTINATION_UID, "pin": "b" * 64}] * 3,
    }

    def jobs():
        return rounds.plan_reader_jobs(
            plan, writer, "writer-uid", claims, tmp_path, now=checked
        )

    assert not jobs()
    first = workspace / "1"
    first.mkdir()
    (first / "ready.json").write_text(json.dumps(entries))
    jobs1 = jobs()
    assert len(jobs1) == 2
    for job, role, count in zip(jobs1, ("west", "east"), (2, 3), strict=True):
        meta = job["metadata"]
        assert meta["ownerReferences"][0]["uid"] == "writer-uid"
        pod = job["spec"]["template"]["spec"]
        assert pod["automountServiceAccountToken"] is False
        (worker,) = pod["containers"]
        assert worker["image"] == IMAGE
        assert worker["args"][-4:] == [
            "--proof-round",
            "1",
            "--proof-deadline",
            (start + timedelta(hours=20)).isoformat(),
        ]
        job_prefix = worker["args"][worker["args"].index("--verification-cronjob") + 1]
        assert meta["name"] == f"{job_prefix}-{minute}"
        assert worker["args"][worker["args"].index("--proof-role") + 1] == role
        assert job["spec"]["completions"] == count
        assert job["spec"]["completionMode"] == "Indexed"
        assert 0 < job["spec"]["activeDeadlineSeconds"] < 19 * 3600
    # A published report means no replacement worker is needed for that role.
    for role, count in (("west", 2), ("east", 3)):
        for index in range(count):
            (first / f"{role}-{index}.report").touch()
    assert not jobs()
    second = workspace / "2"
    second.mkdir()
    (second / "ready.json").write_text(json.dumps(entries))
    jobs2 = jobs()
    assert {job["metadata"]["name"] for job in jobs2}.isdisjoint(
        job["metadata"]["name"] for job in jobs1
    )
    earlier = {job["metadata"]["name"]: job for job in jobs1}
    monkeypatch.setattr(
        rounds,
        "_kubectl",
        lambda _context, _namespace, _get, _job, name, *_: earlier.get(name),
    )
    assert not rounds._earlier_readers_complete("fixture", plan, jobs2[0])
    for job in earlier.values():
        job["status"] = {"conditions": [{"type": "Complete", "status": "True"}]}
    assert rounds._earlier_readers_complete("fixture", plan, jobs2[0])
    old_report = first / "west-0.report"
    old_report.unlink()
    with pytest.raises(ValueError, match="earlier round"):
        jobs()
    old_report.touch()
    claims[1]["metadata"]["uid"] = "replacement-claim"
    with pytest.raises(ValueError, match="claim UID"):
        jobs()
    claims[1]["metadata"]["uid"] = DESTINATION_UID
    assert not rounds.plan_reader_jobs(
        plan, writer, "writer-uid", claims, tmp_path, now=start + timedelta(hours=20)
    )
    writer["metadata"]["uid"] = "replacement-writer"
    with pytest.raises(ValueError, match="writer Job identity"):
        jobs()
    with pytest.raises(ValueError, match="relay binding"):
        rounds.plan_reader_jobs(
            plan, writer, "replacement-writer", claims, tmp_path, now=checked
        )


def test_reader_creation_reply_can_be_lost(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reuse only an exact reader Job after an ambiguous create response."""
    job = {
        "kind": "Job",
        "metadata": {"name": "reader", "namespace": "ihv-cenic"},
        "spec": {
            "activeDeadlineSeconds": 1800,
            "template": {
                "spec": {
                    "automountServiceAccountToken": False,
                    "containers": [{"args": ["--proof-deadline", "2026-11-27T11:00:00Z"]}],
                },
            },
        },
    }
    existing = None
    creates = 0

    def kubectl(context, namespace, *args, body=None):
        nonlocal existing, creates
        assert (context, namespace) == ("fixture", "ihv-cenic")
        if args[0] == "get":
            return existing
        assert args[0] == "create" and body == job
        creates += 1
        existing = copy.deepcopy(body)
        existing["metadata"]["creationTimestamp"] = "2026-11-27T10:00:00Z"
        raise TimeoutExpired("kubectl create", 10)

    monkeypatch.setattr(rounds, "_kubectl", kubectl)

    def clock():
        return datetime(2026, 11, 27, 10, 0, tzinfo=UTC)

    rounds._launch("fixture", "ihv-cenic", job, clock=clock)
    job["spec"]["activeDeadlineSeconds"] -= 100
    rounds._launch("fixture", "ihv-cenic", job, clock=clock)
    assert creates == 1
    assert existing is not None
    existing["spec"]["activeDeadlineSeconds"] = 3601
    with pytest.raises(ValueError, match="exceeds the writer"):
        rounds._launch("fixture", "ihv-cenic", job, clock=clock)
    existing["spec"]["activeDeadlineSeconds"] = 1800
    existing["spec"]["template"]["spec"]["automountServiceAccountToken"] = True
    with pytest.raises(ValueError, match="differs from the reviewed launch"):
        rounds._launch("fixture", "ihv-cenic", job, clock=clock)


@pytest.mark.parametrize(("seconds", "expected"), [(25, 20), (50, None)])
def test_reader_launch_bounds_duration_after_lookup(
    monkeypatch: pytest.MonkeyPatch, seconds: int, expected: int | None
) -> None:
    """Refresh the native deadline after a slow lookup or skip creation once it expires."""
    now = datetime(2026, 11, 27, 10, 59, seconds, tzinfo=UTC)
    job = {
        "kind": "Job",
        "metadata": {"name": "reader", "namespace": "ihv-cenic"},
        "spec": {
            "activeDeadlineSeconds": 90,
            "template": {
                "spec": {
                    "containers": [{"args": ["--proof-deadline", "2026-11-27T11:00:00Z"]}]
                }
            },
        },
    }
    submitted = []

    def kubectl(_context, _namespace, *args, body=None):
        if args[0] == "get":
            return None
        submitted.append(body["spec"]["activeDeadlineSeconds"])
        result = copy.deepcopy(body)
        result["metadata"]["creationTimestamp"] = now.isoformat()
        return result

    monkeypatch.setattr(rounds, "_kubectl", kubectl)
    result = rounds._launch("fixture", "ihv-cenic", job, clock=lambda: now)
    assert (result is None) == (expected is None)
    assert submitted == ([] if expected is None else [expected])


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
    writer_budget = {"cpu": "2", "memory": "4Gi", "ephemeral-storage": "2Gi"}
    assert writer_worker["resources"] == {"limits": writer_budget, "requests": writer_budget}
    assert writer_worker["args"][:2] == original_worker["args"]
    assert ("--parallel-destination-inventory" in writer_worker["args"]) == (region == "east")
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
        reader_budget = {"cpu": "1", "memory": "2Gi", "ephemeral-storage": "2Gi"}
        assert worker["resources"] == {"limits": reader_budget, "requests": reader_budget}
        assert "--parallel-destination-inventory" not in worker["args"]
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
        observed["uid"] = verification_relay.writer_uid

    def read_shards(_source, _relay, run, _role, _claim, slot, **_options):
        observed["reader"] = run, slot

    monkeypatch.setattr(mirror, "copy_media", copy_media)
    monkeypatch.setattr(mirror.verification, "read_shards", read_shards)
    monkeypatch.setattr(mirror.os, "statvfs", lambda _: SimpleNamespace(f_flag=os.ST_RDONLY))
    monkeypatch.setenv("IHV_MIRROR_NAMESPACE", "ihv-cenic")
    monkeypatch.setenv("IHV_MIRROR_JOB_NAME", "writer-29927823")
    monkeypatch.setenv("IHV_MIRROR_JOB_UID", "fixture-writer-uid")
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
    assert observed["uid"] == "fixture-writer-uid"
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

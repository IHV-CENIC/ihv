"""Check the claim archive launcher: claim guards, settings, the Job, and receipts."""

from __future__ import annotations

from datetime import UTC, datetime
import json
from pathlib import Path
from typing import Any

import pytest

from k8s.nodes.region_rules import north_america_expression, west_expression, west_preference
from storage.recovery.protection import claim_archive_job as launcher

REPO = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-alert-audit-backup"
PIN = f"{REPO}:20261201@sha256:{'a' * 64}"
OTHER_PIN = f"{REPO}@sha256:{'b' * 64}"
MANIFEST = f"""\
apiVersion: v1
kind: ConfigMap
metadata:
  name: ihv-alert-audit-backup-recipient
data:
  recipient.txt: "age1recovery\\n"
---
apiVersion: batch/v1
kind: CronJob
metadata:
  name: backup
spec:
  jobTemplate:
    spec:
      template:
        spec:
          containers:
          - name: backup
            image: {PIN}
"""
NOW = datetime(2026, 12, 24, 5, 6, tzinfo=UTC)


def claim(
    name: str, phase: str = "Bound", storage_class: str = "rook-ceph-block"
) -> dict[str, Any]:
    """Return a claim as kubectl gives it."""
    return {
        "metadata": {"name": name, "uid": f"uid-{name}"},
        "spec": {"storageClassName": storage_class},
        "status": {"phase": phase},
    }


def pod(name: str, claim_name: str, phase: str = "Running") -> dict[str, Any]:
    """Return a Pod that mounts one claim."""
    volume = {"name": "data", "persistentVolumeClaim": {"claimName": claim_name}}
    return {
        "metadata": {"name": name},
        "spec": {"volumes": [volume]},
        "status": {"phase": phase},
    }


@pytest.fixture
def cluster(monkeypatch) -> dict[str, Any]:
    """Answer kubectl reads of Pods and claims from a dictionary that a test fills."""
    state: dict[str, Any] = {"pods": [], "claims": {}, "calls": []}

    def run_json(*args: str, namespace: str | None = None, **_: Any) -> Any:
        state["calls"].append((args, namespace))
        if args[:2] == ("get", "pods"):
            return {"items": state["pods"]}
        assert args[:2] == ("get", "pvc")
        return state["claims"].get(args[2])

    monkeypatch.setattr(launcher.kubectl, "run_json", run_json)
    return state


def plan(**changes: Any) -> launcher.Plan:
    """Return a plan of two claims."""
    values: dict[str, Any] = {
        "namespace": "nrp-thingsboard",
        "name": "claim-archive-tb-12240506",
        "claim_uids": {"data-a-0": "uid-a", "data-b-0": "uid-b"},
        "prefix": "_backups/retained",
        "set_name": "tb",
        "image": PIN,
        "recipient": "age1recovery",
        "run_as": (101, 103),
    }
    values.update(changes)
    return launcher.Plan(**values)


def test_the_job_runs_the_archive_with_read_only_claims_in_the_west():
    """The Job mounts each claim read-only, runs as the owner, and requires us-west."""
    job = launcher.render_job(plan())
    spec = job["spec"]["template"]["spec"]
    (container,) = spec["containers"]
    assert container["command"] == [
        "python3",
        "-m",
        "storage.recovery.protection.claim_archive",
        "--set",
        "tb",
        "--prefix",
        "_backups/retained",
        "--claim=data-a-0=uid-a",
        "--claim=data-b-0=uid-b",
    ]
    assert container["image"] == PIN
    mounts = {mount["mountPath"]: mount for mount in container["volumeMounts"]}
    assert mounts["/claims/data-a-0"]["readOnly"] is True
    assert mounts["/claims/data-b-0"]["readOnly"] is True
    claims = [
        v["persistentVolumeClaim"] for v in spec["volumes"] if "persistentVolumeClaim" in v
    ]
    assert claims == [
        {"claimName": "data-a-0", "readOnly": True},
        {"claimName": "data-b-0", "readOnly": True},
    ]
    assert spec["securityContext"]["runAsUser"] == 101
    assert spec["securityContext"]["runAsGroup"] == 103
    assert spec["securityContext"]["runAsNonRoot"] is True
    assert container["resources"]["requests"] == container["resources"]["limits"]
    terms = spec["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ]
    assert terms
    for term in terms:
        assert west_expression() in term["matchExpressions"]
        assert north_america_expression() not in term["matchExpressions"]
    assert job["spec"]["backoffLimit"] == 0
    assert job["spec"]["activeDeadlineSeconds"] == launcher.DEADLINE_SECONDS
    assert spec["activeDeadlineSeconds"] == launcher.DEADLINE_SECONDS - 60
    labels = job["metadata"]["labels"]
    assert labels[launcher.MANAGER_LABEL] == "storage.recovery.protection.claim_archive_job"


def test_a_claim_outside_the_west_pools_makes_the_region_a_preference(cluster):
    """One claim of an East pool turns the West rule into a preference in North America."""
    cluster["claims"] = {
        "data-a-0": claim("data-a-0", storage_class="rook-cephfs"),
        "data-e-0": claim("data-e-0", storage_class="rook-ceph-block-east"),
    }
    assert launcher.claim_uids("ihv-cenic", ["data-a-0"])[1] is True
    assert launcher.claim_uids("ihv-cenic", ["data-a-0", "data-e-0"])[1] is False
    spec = launcher.render_job(plan(require_west=False))["spec"]["template"]["spec"]
    nodes = spec["affinity"]["nodeAffinity"]
    assert nodes["preferredDuringSchedulingIgnoredDuringExecution"] == [west_preference()]
    terms = nodes["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert terms
    for term in terms:
        assert west_expression() not in term["matchExpressions"]
        assert north_america_expression() in term["matchExpressions"]


def test_the_job_takes_s3_keys_only_by_secret_reference():
    """Each S3 key comes from the Secret of the namespace, and no value of it is in the Job."""
    for namespace, secret in launcher.S3_SECRETS.items():
        (container,) = launcher.render_job(plan(namespace=namespace))["spec"]["template"][
            "spec"
        ]["containers"]
        env = {item["name"]: item for item in container["env"]}
        for key in launcher.S3_KEYS:
            assert "value" not in env[key]
            assert env[key]["valueFrom"]["secretKeyRef"] == {"name": secret, "key": key}
        assert env["RECIPIENT"]["value"] == "age1recovery"
        assert env["POD_NAME"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.name"


def test_committed_settings_give_the_pin_and_the_recipient():
    """One committed file gives both the image digest and the recovery recipient."""
    assert launcher.committed_settings(MANIFEST) == (PIN, "age1recovery")


def test_the_committed_backup_manifest_gives_both_settings():
    """The tracked alert-audit-backup manifest pins one image and holds the recipient."""
    text = (Path(__file__).resolve().parents[4] / launcher.SOURCE).read_text()
    image, recipient = launcher.committed_settings(text)
    assert image.startswith(REPO)
    assert recipient.startswith("age1")


@pytest.mark.parametrize(
    "text",
    [
        MANIFEST.replace("age1recovery", "ssh-rsa key"),
        MANIFEST.replace("age1recovery", "age1one age1two"),
        MANIFEST.replace("ihv-alert-audit-backup-recipient", "other"),
        MANIFEST + f"---\nkind: Pod\nspec:\n  containers:\n  - image: {OTHER_PIN}\n",
    ],
    ids=["not-age", "two-words", "no-configmap", "two-pins"],
)
def test_committed_settings_refuse_a_file_without_one_answer(text):
    """A recipient that is not age, a missing ConfigMap, or two pins stop the launcher."""
    with pytest.raises(ValueError):
        launcher.committed_settings(text)


def test_claims_give_their_uids_in_order(cluster):
    """A bound claim gives its UID, and a Pod that has ended does not hold it."""
    cluster["claims"] = {"data-b-0": claim("data-b-0"), "data-a-0": claim("data-a-0")}
    cluster["pods"] = [pod("old-0", "data-a-0", phase="Succeeded")]
    found, west = launcher.claim_uids("nrp-thingsboard", ["data-b-0", "data-a-0"])
    assert list(found.items()) == [("data-b-0", "uid-data-b-0"), ("data-a-0", "uid-data-a-0")]
    assert west is True
    assert all(namespace == "nrp-thingsboard" for _, namespace in cluster["calls"])


@pytest.mark.parametrize(
    ("claims", "pods", "message"),
    [
        ({}, [], "does not exist"),
        ({"data-a-0": claim("data-a-0", "Pending")}, [], "is Pending, not Bound"),
        ({"data-a-0": claim("data-a-0")}, [pod("db-0", "data-a-0")], "is in use by db-0"),
        (
            {"data-a-0": claim("data-a-0")},
            [pod("db-0", "data-a-0", phase="Pending")],
            "is in use by db-0",
        ),
    ],
    ids=["absent", "pending", "running-pod", "pending-pod"],
)
def test_claims_refuse_one_that_is_absent_unbound_or_in_use(cluster, claims, pods, message):
    """The launcher archives retained claims only."""
    cluster["claims"], cluster["pods"] = claims, pods
    with pytest.raises(LookupError, match=message):
        launcher.claim_uids("nrp-thingsboard", ["data-a-0"])


def receipt(name: str, passed: bool = True) -> str:
    """Return the log line of one receipt."""
    body = {"claim": name, "key": f"_backups/retained/tb/{name}.tar.age", "passed": passed}
    return "RECEIPT " + json.dumps(body)


def args_of(tmp_path: Path, *extra: str) -> Any:
    """Return the parsed command line of a run of two claims."""
    return launcher.parse_args(
        [
            "-n",
            "nrp-thingsboard",
            "--claim",
            "data-a-0",
            "--claim",
            "data-b-0",
            "--prefix",
            "_backups/retained",
            "--set",
            "tb",
            "--run-as",
            "1001",
            "--out",
            str(tmp_path / "out"),
            *extra,
        ]
    )


def runner_with(lines: list[str], status: int = 0, calls: list[Any] | None = None) -> Any:
    """Return a runner that writes a follow log of the lines and returns the status."""

    def run(text: str, out: Path, *, dry_run: bool, timeout: float) -> int:
        if calls is not None:
            calls.append((json.loads(text), dry_run, timeout))
        if not dry_run:
            log = out / "follow" / "logs" / "claim-archive-x" / "archive.log"
            log.parent.mkdir(parents=True)
            log.write_text("\n".join(["data-a-0: 5 entries", *lines]) + "\n")
        return status

    return run


@pytest.fixture
def bound(cluster) -> dict[str, Any]:
    """Give two bound claims that no Pod mounts."""
    cluster["claims"] = {name: claim(name) for name in ("data-a-0", "data-b-0")}
    return cluster


def test_a_run_saves_the_job_and_each_receipt(bound, tmp_path, capsys):
    """The launcher saves the Job, follows it, and copies each receipt from the log."""
    calls: list[Any] = []
    lines = [receipt("data-a-0"), receipt("data-b-0"), "RECEIPT {broken"]
    args = args_of(tmp_path)
    status = launcher.job_main(
        args, read=lambda path: MANIFEST, now=lambda: NOW, runner=runner_with(lines, 0, calls)
    )
    assert status == 0
    (job, dry_run, timeout) = calls[0]
    assert job["metadata"]["name"] == "claim-archive-tb-12240506"
    assert dry_run is False
    assert timeout == launcher.DEADLINE_SECONDS + launcher.FOLLOW_MARGIN_SECONDS
    assert json.loads((args.out / "job.json").read_text()) == job
    receipts = [
        json.loads(line) for line in (args.out / "receipts.jsonl").read_text().splitlines()
    ]
    assert [item["claim"] for item in receipts] == ["data-a-0", "data-b-0"]
    out = capsys.readouterr().out
    assert "data-a-0: passed _backups/retained/tb/data-a-0.tar.age" in out


def test_a_run_without_a_passed_receipt_of_each_claim_fails(bound, tmp_path, capsys):
    """A Job that succeeds without a passed receipt of each claim gives status 1."""
    lines = [receipt("data-a-0"), receipt("data-b-0", passed=False)]
    status = launcher.job_main(
        args_of(tmp_path),
        read=lambda path: MANIFEST,
        now=lambda: NOW,
        runner=runner_with(lines),
    )
    assert status == 1
    captured = capsys.readouterr()
    assert "data-b-0: FAILED" in captured.out
    assert "without a passed receipt of each claim" in captured.err


def test_a_failed_job_keeps_its_follow_status(bound, tmp_path):
    """The class of the follow passes through when the Job fails."""
    status = launcher.job_main(
        args_of(tmp_path),
        read=lambda path: MANIFEST,
        now=lambda: NOW,
        runner=runner_with([receipt("data-a-0")], status=2),
    )
    assert status == 2


def test_render_only_and_dry_run_make_no_receipts(bound, tmp_path):
    """A render sends nothing, and a dry run passes its status without a follow."""
    calls: list[Any] = []
    args = args_of(tmp_path, "--render-only")
    runner = runner_with([], 0, calls)
    assert (
        launcher.job_main(args, read=lambda path: MANIFEST, now=lambda: NOW, runner=runner)
        == 0
    )
    assert calls == []
    assert (args.out / "job.json").exists()
    args = args_of(tmp_path / "second", "--dry-run", "--image", OTHER_PIN)
    assert (
        launcher.job_main(args, read=lambda path: MANIFEST, now=lambda: NOW, runner=runner)
        == 0
    )
    assert calls[0][1] is True
    assert calls[0][0]["spec"]["template"]["spec"]["containers"][0]["image"] == OTHER_PIN
    assert not (args.out / "receipts.jsonl").exists()


def test_a_refused_claim_stops_before_any_job(cluster, tmp_path, capsys):
    """A claim in use gives status 2, and nothing is saved or sent."""
    cluster["claims"] = {name: claim(name) for name in ("data-a-0", "data-b-0")}
    cluster["pods"] = [pod("db-0", "data-b-0")]
    calls: list[Any] = []
    args = args_of(tmp_path)
    status = launcher.job_main(
        args, read=lambda path: MANIFEST, now=lambda: NOW, runner=runner_with([], 0, calls)
    )
    assert status == 2
    assert calls == []
    assert not args.out.exists()
    assert "in use by db-0" in capsys.readouterr().err


def test_a_long_set_name_asks_for_a_shorter_one(bound, tmp_path, capsys):
    """The Job name must stay a DNS label."""
    args = args_of(tmp_path)
    args.set_name = "s" * 50
    status = launcher.job_main(
        args, read=lambda path: MANIFEST, now=lambda: NOW, runner=runner_with([])
    )
    assert status == 2
    assert "Give a shorter --set" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        ["--run-as", "0"],
        ["--run-as", "101:0"],
        ["--run-as", "postgres"],
        ["--image", f"docker.io/library/postgres@sha256:{'c' * 64}"],
        ["--image", f"{REPO}:latest"],
        ["--deadline", "60"],
        ["--deadline", "90000"],
        ["--render-only", "--dry-run"],
        ["--claim", "data-a-0"],
    ],
    ids=[
        "root",
        "root-group",
        "name",
        "other-image",
        "no-digest",
        "short",
        "long",
        "both-modes",
        "claim-twice",
    ],
)
def test_the_command_line_refuses_unsafe_settings(tmp_path, extra):
    """The Pod never runs as root, runs only a digest of the backup image, and ends in time."""
    with pytest.raises(SystemExit) as stopped:
        args_of(tmp_path, *extra)
    assert stopped.value.code == 2


def test_run_as_gives_one_id_to_both_user_and_group(tmp_path):
    """A single ID sets both the user and the group."""
    assert args_of(tmp_path).run_as == (1001, 1001)
    assert launcher.run_as("101:103") == (101, 103)


def test_main_parses_and_runs(monkeypatch, tmp_path):
    """main gives the parsed command line to the launcher."""
    got: list[Any] = []

    def fake_job(args: Any) -> int:
        got.append(args)
        return 0

    monkeypatch.setattr(launcher, "job_main", fake_job)
    argv = ["-n", "ihv-cenic", "--claim", "c-0", "--prefix", "_backups/x", "--set", "s"]
    assert launcher.main([*argv, "--run-as", "26", "--out", str(tmp_path / "o")]) == 0
    assert got[0].namespace == "ihv-cenic"

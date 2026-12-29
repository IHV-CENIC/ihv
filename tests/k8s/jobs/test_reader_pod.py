"""Behavior of ``k8s/jobs/reader_pod.py``: render, start, exec, fetch, and stop a reader."""

from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import json
from pathlib import Path
import subprocess
from typing import Any

import pytest

from common.io import kubectl
from common.io.kubectl import KubectlError
from k8s.jobs import reader_pod
from k8s.nodes.cluster_node_exclusions import MANIFEST, load_manifest
from k8s.nodes.region_rules import north_america_expression, west_expression, west_preference

RUN = inspect.signature(kubectl.run)
RUN_JSON = inspect.signature(kubectl.run_json)
ROOT = Path(__file__).resolve().parents[3]
A, B = ("sha256:" + letter * 64 for letter in "ab")
WEBHOOK = (
    'Error from server: admission webhook "pod.nrp-nautilus.io" denied the request: Your pods '
    "resources utilization is too low"
)


def error(text: str, code: int = 1, stdout: str = "") -> KubectlError:
    """Return a kubectl error whose standard error is ``text``."""

    return KubectlError(code, ["kubectl"], stdout, text)


def pod(phase: str = "Running", uid: str = "uid-1", profile: str = "aws") -> dict[str, Any]:
    """Return a reader Pod of a profile in a phase."""

    labels = {
        reader_pod.MANAGER_LABEL: reader_pod.MANAGER,
        reader_pod.PROFILE_LABEL: f"reader-{profile}",
    }
    return {
        "metadata": {"name": "rdr", "namespace": "ihv-cenic", "uid": uid, "labels": labels},
        "spec": {"nodeName": "node-a"},
        "status": {
            "phase": phase,
            "containerStatuses": [{"state": {"waiting": {"reason": "ImagePullBackOff"}}}],
        },
    }


class FakeKubectl:
    """A kubectl stand-in for one reader Pod.

    Attributes:
        pods: The Pod at each read. The last value repeats, and ``None`` means no Pod.
        calls: Arguments and options of each call.
        create_error: An error that the create raises, else ``None``.
        delete_error: An error that the delete raises, else ``None``.
        exec_replies: Replies of each exec, in order. An exception value raises, and a
            callable value runs and gives the reply.
        log: The log of the reader container. An exception value raises.
    """

    def __init__(self, pods: list[dict[str, Any] | None]) -> None:
        self.pods = pods
        self.reads = 0
        self.calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []
        self.create_error: Exception | None = None
        self.delete_error: Exception | None = None
        self.exec_replies: list[Any] = []
        self.log: Any = "AWS_SECRET_ACCESS_KEY=abc\n"

    def run_json(self, *args: str, **options: Any) -> Any:
        """Answer a read of the Pod."""

        RUN_JSON.bind(*args, **options)
        self.calls.append((args, options))
        assert args[:2] == ("get", "pod")
        value = self.pods[min(self.reads, len(self.pods) - 1)]
        self.reads += 1
        return value

    def run(self, *args: str, **options: Any) -> str:
        """Answer a create, an exec, a log read, or a delete."""

        RUN.bind(*args, **options)
        self.calls.append((args, options))
        if args[0] == "create":
            if self.create_error is not None:
                raise self.create_error
            sent = json.loads(options["input_text"])
            sent["metadata"]["uid"] = "uid-1"
            return json.dumps(sent)
        if args[0] == "exec":
            value = self.exec_replies.pop(0)
            if isinstance(value, Exception):
                raise value
            return str(value() if callable(value) else value)
        if args[0] == "logs":
            if isinstance(self.log, Exception):
                raise self.log
            return str(self.log)
        assert args[:2] == ("delete", "--raw")
        if self.delete_error is not None:
            raise self.delete_error
        return ""

    def named(self, verb: str) -> list[tuple[tuple[str, ...], dict[str, Any]]]:
        """Return the calls of one verb."""

        return [call for call in self.calls if call[0][0] == verb]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeKubectl:
    """Put a fake kubectl with a running aws reader in place of the real one."""

    stand_in = FakeKubectl([pod()])
    monkeypatch.setattr(kubectl, "context_id", lambda: "cluster-a")
    monkeypatch.setattr(kubectl, "run", stand_in.run)
    monkeypatch.setattr(kubectl, "run_json", stand_in.run_json)
    return stand_in


def receipt(folder: Path, uid: str = "uid-1") -> Path:
    """Record the original reader, as the start command does."""

    (folder / "context.json").write_text(json.dumps({"id": "cluster-a"}))
    (folder / "created.json").write_text(json.dumps(pod(uid=uid)))
    return folder


def request(**changes: Any) -> reader_pod.Request:
    """Return a request for an aws reader, with changes."""

    settings: dict[str, Any] = {
        "name": "rdr",
        "namespace": "ihv-cenic",
        "profile": "aws",
        "image": f"amazon/aws-cli:2.36.25@{A}",
        "ttl": 3600,
    }
    return reader_pod.Request(**{**settings, **changes})


def node_rules(rendered: dict[str, Any]) -> dict[str, Any]:
    """Return the node affinity of a rendered Pod."""

    return rendered["spec"]["affinity"]["nodeAffinity"]


@pytest.mark.parametrize("name", sorted(reader_pod.PROFILES))
def test_each_profile_pins_one_digest_in_its_tracked_source(name: str) -> None:
    """Each profile finds exactly one digest of its image in the file that it names."""

    profile = reader_pod.PROFILES[name]
    text = (ROOT / profile.source).read_text()
    image = reader_pod.pinned_image(profile, text)
    assert image.startswith(profile.image)
    assert image[len(profile.image)] in ":@"
    assert len(image.rsplit(":", 1)[1]) == 64


def test_a_pin_takes_any_tag_counts_once_in_each_spelling_and_two_pins_fail() -> None:
    """The source sets the tag. A Docker Hub prefix does not count, and a second pin fails."""

    profile = reader_pod.Profile("x.yaml", "python", "bash")
    spellings = (
        f"image: docker.io/library/python:9.1-slim@{A}\n"
        f'IMAGE = "python:9.1-slim@{A}"\n'
        f"image: mirror.example/python:9.1-slim@{B}\n"
        f"image: pythonista:1@{B}\n"
        "image: python:9.2-slim\n"
    )
    assert reader_pod.pinned_image(profile, spellings) == f"python:9.1-slim@{A}"
    hub_only = f"image: docker.io/library/python@{A}\n"
    assert reader_pod.pinned_image(profile, hub_only) == f"python@{A}"
    with pytest.raises(ValueError, match="It has 2"):
        reader_pod.pinned_image(profile, spellings + f"image: python:9.1-slim-extra@{B}\n")
    with pytest.raises(ValueError, match="It has 0"):
        reader_pod.pinned_image(profile, "image: python:9.1-slim\n")
    ours = reader_pod.PROFILES["dagster"]
    with pytest.raises(ValueError, match="It has 0"):
        reader_pod.pinned_image(ours, f"image: docker.io/{ours.image}@{A}\n")


@pytest.mark.parametrize(
    ("text", "seconds"), [("90", 90), ("30m", 1800), ("2h", 7200), ("2d", 172800)]
)
def test_a_ttl_takes_seconds_minutes_hours_or_days(text: str, seconds: int) -> None:
    """A time reads with its unit."""

    assert reader_pod.ttl_seconds(text) == seconds


@pytest.mark.parametrize("text", ["0", "49h", "3d", "2w", "1.5h", ""])
def test_a_ttl_outside_0_to_48_hours_or_with_an_unknown_unit_fails(text: str) -> None:
    """A zero time, a time above 48 h, an unknown unit, and no number are usage errors."""

    with pytest.raises(argparse.ArgumentTypeError):
        reader_pod.ttl_seconds(text)


@pytest.mark.parametrize(
    ("text", "valid"),
    [("rdr-1223", True), ("a" * 63, True), ("a" * 64, False), ("Rdr", False), ("-rdr", False)],
)
def test_a_pod_name_must_be_a_dns_label(text: str, valid: bool) -> None:
    """A name of lowercase letters, digits, and inner hyphens passes, up to 63 characters."""

    if valid:
        assert reader_pod.dns_label(text) == text
    else:
        with pytest.raises(argparse.ArgumentTypeError):
            reader_pod.dns_label(text)


def test_a_reader_mounts_its_claim_read_only_avoids_held_nodes_and_prefers_west() -> None:
    """By default, the claim is read-only, the registry holds apply, and West is preferred.

    The Pod also requires a North America region, so it never starts overseas.
    """

    rendered = reader_pod.render_pod(request(claim="scratch", mount="/data"))
    spec = rendered["spec"]
    (container,) = spec["containers"]
    assert container["command"] == ["sleep", "3600"]
    assert spec["activeDeadlineSeconds"] == 3600 + reader_pod.DEADLINE_MARGIN_SECONDS
    assert spec["automountServiceAccountToken"] is False
    assert container["resources"]["requests"] == container["resources"]["limits"]
    assert container["resources"]["requests"] == {"cpu": "500m", "memory": "1Gi"}
    assert spec["volumes"][0]["persistentVolumeClaim"] == {
        "claimName": "scratch",
        "readOnly": True,
    }
    assert container["volumeMounts"] == [
        {"name": "claim", "mountPath": "/data", "readOnly": True}
    ]
    assert "envFrom" not in container
    assert container["env"] == [
        {"name": "IHV_READER_UID", "valueFrom": {"fieldRef": {"fieldPath": "metadata.uid"}}}
    ]
    labels = rendered["metadata"]["labels"]
    assert labels[reader_pod.MANAGER_LABEL] == reader_pod.MANAGER
    assert labels[reader_pod.PROFILE_LABEL] == "reader-aws"
    rules = node_rules(rendered)
    (term,) = rules["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    held = set(load_manifest(MANIFEST)["profiles"][reader_pod.EXCLUSION_PROFILE])
    assert term["matchExpressions"] == [
        {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": sorted(held)},
        north_america_expression(),
    ]
    assert rules["preferredDuringSchedulingIgnoredDuringExecution"] == [west_preference()]


def test_a_writable_s3_reader_that_requires_west_gets_the_keys_and_a_west_rule() -> None:
    """``--writable``, ``--s3 write``, and ``--require-west`` change mount, keys, and region.

    Plain ``--s3`` gives the read-only keys.
    """

    rendered = reader_pod.render_pod(
        request(
            profile="rclone", claim="scratch", writable=True, s3="write", require_west=True
        )
    )
    (container,) = rendered["spec"]["containers"]
    assert container["volumeMounts"][0]["readOnly"] is False
    assert rendered["spec"]["volumes"][0]["persistentVolumeClaim"]["readOnly"] is False
    assert container["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    read_only = reader_pod.render_pod(request(s3="read"))["spec"]["containers"][0]
    assert read_only["envFrom"] == [{"secretRef": {"name": "s3-readonly-credentials"}}]
    assert container["env"][0]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    env = {row["name"]: row["value"] for row in container["env"][1:]}
    assert env == dict(reader_pod.PROFILES["rclone"].s3_env)
    assert env["RCLONE_CONFIG_S3_ENDPOINT"] == "$(S3_ENDPOINT_URL)"
    rules = node_rules(rendered)
    (term,) = rules["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
    assert term["matchExpressions"][-1] == west_expression()
    assert north_america_expression() not in term["matchExpressions"]
    assert "preferredDuringSchedulingIgnoredDuringExecution" not in rules


def test_start_sends_the_saved_bytes_and_waits_until_the_pod_runs(
    fake: FakeKubectl, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The create gets the bytes of ``pod.json``, and the start ends when the Pod runs."""

    fake.pods = [pod("Pending"), pod("Pending"), pod("Running")]
    sleeps: list[float] = []
    status = reader_pod.start(request(), tmp_path, clock=lambda: 0, sleep=sleeps.append)
    assert status == 0
    ((args, options),) = fake.named("create")
    assert "--dry-run=server" not in args
    assert options["input_text"] == (tmp_path / "pod.json").read_text()
    assert json.loads((tmp_path / "created.json").read_text())["metadata"]["uid"] == "uid-1"
    assert sleeps == [5, 5]
    assert "runs on node-a" in capsys.readouterr().out


def test_a_dry_run_asks_the_server_and_makes_nothing(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """``--dry-run`` sends a server dry run, saves its reply, and reads no Pod."""

    assert reader_pod.start(request(), tmp_path, dry_run=True) == 0
    ((args, _),) = fake.named("create")
    assert "--dry-run=server" in args
    assert (tmp_path / "dry-run.json").exists() and not (tmp_path / "created.json").exists()
    assert fake.reads == 0


@pytest.mark.parametrize(
    ("failure", "status"),
    [
        (error(WEBHOOK), 2),
        (error('pods "rdr" already exists (AlreadyExists)'), 2),
        (subprocess.TimeoutExpired(["kubectl"], 20), 1),
        (error("connection refused"), 1),
    ],
)
def test_a_refused_create_exits_2_and_another_failure_exits_1(
    fake: FakeKubectl, tmp_path: Path, failure: Exception, status: int
) -> None:
    """A webhook or API refusal is final, and a failed call can be tried again."""

    fake.create_error = failure
    assert reader_pod.start(request(), tmp_path) == status
    assert (tmp_path / "pod.json").exists()


@pytest.mark.parametrize(
    ("pods", "text"),
    [
        ([pod("Pending")], "Pending ImagePullBackOff"),
        ([pod("Failed")], "Failed"),
        ([pod(uid="uid-2")], "new UID"),
        ([None], "gone"),
    ],
)
def test_a_pod_that_does_not_run_exits_1_with_its_state(
    fake: FakeKubectl,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    pods: list[dict[str, Any] | None],
    text: str,
) -> None:
    """A Pod that waits past the deadline, ends, or changes UID fails the start."""

    fake.pods = pods
    times = iter([0, 0, 700, 700])
    status = reader_pod.start(
        request(), tmp_path, wait_seconds=600, clock=lambda: next(times), sleep=lambda _: None
    )
    assert status == 1
    err = capsys.readouterr().err
    assert text in err
    first = pods[0]
    if first is not None and first["metadata"]["uid"] == "uid-1":
        assert f"stop rdr -n ihv-cenic --out {tmp_path}" in err


def test_exec_runs_the_script_from_stdin_with_the_profile_shell_and_redacts(
    fake: FakeKubectl, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The script goes on stdin, the profile shell runs it, and the output is redacted."""

    fake.exec_replies = ["token=xyz\n"]
    status = reader_pod.run_script(
        "ihv-cenic", "rdr", "echo hi\n", ["a b", "c"], out=receipt(tmp_path)
    )
    assert status == 0
    ((args, options),) = fake.named("exec")
    assert args[:5] == ("exec", "-i", "rdr", "-c", reader_pod.CONTAINER)
    assert args[5:] == (
        "--",
        "sh",
        "-c",
        reader_pod.CHECK_UID + reader_pod.EXEC_WRAPPER,
        "reader",
        "uid-1",
        "bash",
        "a b",
        "c",
    )
    assert options["input_text"] == "echo hi\n"
    assert capsys.readouterr().out == "token=[REDACTED]\n"


def test_exec_returns_the_status_of_the_script_and_takes_an_interpreter(
    fake: FakeKubectl, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A failed script gives its own exit status, and ``--interpreter`` replaces the shell."""

    fake.exec_replies = [error("command terminated with exit code 3", 3, "password: x\n")]
    status = reader_pod.run_script(
        "ihv-cenic", "rdr", "", [], out=receipt(tmp_path), interpreter="python3"
    )
    assert status == 3
    ((args, _),) = fake.named("exec")
    assert args[11] == "python3"
    captured = capsys.readouterr()
    assert captured.out == "password: [REDACTED]\n"
    assert "exit code 3" in captured.err


@pytest.mark.parametrize("found", [None, {"metadata": {"name": "rdr", "labels": {}}}])
def test_exec_fetch_and_stop_refuse_a_pod_that_is_not_a_reader(
    fake: FakeKubectl, tmp_path: Path, found: dict[str, Any] | None
) -> None:
    """Only a Pod with the reader label takes an exec, a fetch, or a delete."""

    fake.pods = [found]
    receipt(tmp_path)
    with pytest.raises(LookupError):
        reader_pod.run_script("ihv-cenic", "rdr", "", [], out=tmp_path)
    with pytest.raises(LookupError):
        reader_pod.fetch("ihv-cenic", "rdr", "/f", tmp_path / "f", out=tmp_path)
    assert reader_pod.stop("ihv-cenic", "rdr", tmp_path) == (0 if found is None else 1)
    assert fake.named("exec") == [] and fake.named("delete") == []


def remote_file(data: bytes, *, changed: bool = False) -> list[Any]:
    """Return the exec replies of a fetch of ``data``: its size and hash, then its pieces."""

    digest = hashlib.sha256(data + (b"!" if changed else b"")).hexdigest()
    size = reader_pod.CHUNK_MIB * reader_pod.MIB
    pieces = [data[offset : offset + size] for offset in range(0, len(data), size)]
    return [f"{len(data)}\n{digest}  -\n"] + [base64.encodebytes(p).decode() for p in pieces]


def test_fetch_reads_pieces_and_renames_the_file_when_the_hash_agrees(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """A file of 8 MiB and 5 bytes comes in two pieces, at MiB 0 and 8."""

    data = bytes(range(256)) * (reader_pod.CHUNK_MIB * reader_pod.MIB // 256) + b"tail!"
    fake.exec_replies = remote_file(data)
    target = tmp_path / "copy.bin"
    size, digest = reader_pod.fetch(
        "ihv-cenic", "rdr", "/w/f.bin", target, out=receipt(tmp_path)
    )
    assert (size, digest) == (len(data), hashlib.sha256(data).hexdigest())
    assert target.read_bytes() == data
    assert not (tmp_path / "copy.bin.part").exists()
    calls = [args for args, _ in fake.named("exec")]
    assert calls[0][-4:] == (
        reader_pod.CHECK_UID + reader_pod.STAT_SCRIPT,
        "reader",
        "uid-1",
        "/w/f.bin",
    )
    assert fake.named("exec")[0][1]["timeout"] == reader_pod.HASH_SECONDS
    assert [call[-2:] for call in calls[1:]] == [("0", "8"), ("8", "8")]


def test_fetch_of_an_empty_file_reads_no_piece(fake: FakeKubectl, tmp_path: Path) -> None:
    """An empty file gives an empty copy after the size and hash read alone."""

    fake.exec_replies = remote_file(b"")
    reader_pod.fetch("ihv-cenic", "rdr", "/w/empty", tmp_path / "empty", out=receipt(tmp_path))
    assert (tmp_path / "empty").read_bytes() == b""
    assert len(fake.named("exec")) == 1


@pytest.mark.parametrize("fault", ["changed", "short", "long", "call"])
def test_a_fetch_that_does_not_match_leaves_no_copy(
    fake: FakeKubectl, tmp_path: Path, fault: str
) -> None:
    """A changed file, a piece of the wrong size, or a failed call leaves no file behind."""

    replies = remote_file(b"abcdef", changed=fault == "changed")
    if fault in ("short", "long"):
        replies[1] = base64.encodebytes(b"abc" if fault == "short" else b"abcdefgh").decode()
    if fault == "call":
        replies[1] = subprocess.TimeoutExpired(["kubectl"], 20)
    fake.exec_replies = replies
    text = {"changed": "SHA-256", "short": "piece at byte 0", "long": "piece at byte 0"}.get(
        fault
    )
    with pytest.raises((ValueError, subprocess.TimeoutExpired), match=text):
        reader_pod.fetch("ihv-cenic", "rdr", "/w/f", tmp_path / "f", out=receipt(tmp_path))
    assert not (tmp_path / "f").exists()
    assert not (tmp_path / "f.part").exists()


@pytest.mark.parametrize("existing", ["f", "f.part"])
def test_fetch_never_writes_over_or_deletes_a_local_file_that_it_did_not_make(
    fake: FakeKubectl, tmp_path: Path, existing: str
) -> None:
    """A target stops the fetch before any call. A part file of another fetch stays."""

    (tmp_path / existing).write_text("keep")
    fake.exec_replies = remote_file(b"abcdef")
    with pytest.raises(FileExistsError):
        reader_pod.fetch("ihv-cenic", "rdr", "/w/f", tmp_path / "f", out=receipt(tmp_path))
    assert (tmp_path / existing).read_text() == "keep"
    assert (fake.calls == []) == (existing == "f")


def test_a_target_that_appears_during_the_fetch_stays(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """A file made at the target while the pieces come stays as it is, and no part remains."""

    target = tmp_path / "f"
    replies = remote_file(b"abcdef")
    piece = replies[1]

    def appear() -> str:
        target.write_text("other")
        return piece

    fake.exec_replies = [replies[0], appear]
    with pytest.raises(FileExistsError):
        reader_pod.fetch("ihv-cenic", "rdr", "/w/f", target, out=receipt(tmp_path))
    assert target.read_text() == "other"
    assert not (tmp_path / "f.part").exists()


def test_stop_saves_the_state_and_log_then_deletes_with_the_uid(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """The final Pod and its redacted log are saved before a delete with a UID precondition."""

    receipt(tmp_path)
    assert reader_pod.stop("ihv-cenic", "rdr", tmp_path) == 0
    assert json.loads((tmp_path / "final.json").read_text())["metadata"]["uid"] == "uid-1"
    assert (tmp_path / "reader.log").read_text() == "AWS_SECRET_ACCESS_KEY=[REDACTED]\n"
    ((args, options),) = fake.named("delete")
    assert args[2] == "/api/v1/namespaces/ihv-cenic/pods/rdr"
    assert json.loads(options["input_text"])["preconditions"] == {"uid": "uid-1"}
    verbs = [args[0] for args, _ in fake.calls]
    assert verbs.index("logs") < verbs.index("delete")


def test_stop_deletes_a_pod_whose_container_never_started(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """A failed log read is saved as the log, and the delete still runs.

    An unscheduled Pod has no start time, so its deadline never stops it.
    """

    fake.pods = [pod("Pending")]
    fake.log = error('container "reader" is waiting to start: ContainerCreating (BadRequest)')
    receipt(tmp_path)
    assert reader_pod.stop("ihv-cenic", "rdr", tmp_path) == 0
    assert (tmp_path / "reader.log").read_text().startswith("[reader_pod: no log:")
    assert len(fake.named("delete")) == 1


def test_stop_writes_a_reader_stopped_event_after_the_delete(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """The event names the Pod and its UID, so the admin change watch knows the cause.

    On December 28 and 29 the stops of five readers failed the watch for about 1 hour each.
    """

    receipt(tmp_path)
    assert reader_pod.stop("ihv-cenic", "rdr", tmp_path) == 0
    verbs = [args[0] for args, _ in fake.calls]
    assert verbs.index("delete") < verbs.index("create")
    ((args, options),) = fake.named("create")
    assert args == ("create", "-f", "-", "-o", "name")
    assert options["namespace"] == "ihv-cenic"
    event = json.loads(options["input_text"])
    assert event["reason"] == reader_pod.STOP_REASON == "ReaderStopped"
    assert event["involvedObject"] == {
        "apiVersion": "v1",
        "kind": "Pod",
        "name": "rdr",
        "namespace": "ihv-cenic",
        "uid": "uid-1",
    }
    assert event["metadata"] == {"generateName": "rdr.", "namespace": "ihv-cenic"}


def test_stop_keeps_its_status_when_the_event_create_fails(
    fake: FakeKubectl, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The Pod is gone, so a refused event only prints a redacted note."""

    fake.create_error = error("Authorization: Bearer glpat-abcdefghijklmnopqrst forbidden")
    receipt(tmp_path)
    assert reader_pod.stop("ihv-cenic", "rdr", tmp_path) == 0
    err = capsys.readouterr().err
    assert "no ReaderStopped event" in err and "glpat-abcdefghijklmnopqrst" not in err


@pytest.mark.parametrize(
    ("failure", "status"),
    [(error("the UID in the precondition (Conflict)"), 0), (error("connection refused"), 1)],
)
def test_a_delete_of_a_new_pod_is_refused_and_another_failure_fails(
    fake: FakeKubectl, tmp_path: Path, failure: KubectlError, status: int
) -> None:
    """A UID conflict means the reader is gone. Another delete failure exits 1. Neither
    writes a stop event."""

    fake.delete_error = failure
    receipt(tmp_path)
    assert reader_pod.main(["stop", "rdr", "--out", str(tmp_path)]) == status
    assert not fake.named("create")


def test_main_starts_with_the_committed_pin_of_the_profile(
    fake: FakeKubectl, tmp_path: Path
) -> None:
    """``start`` reads the source of the profile and puts its digest in the Pod."""

    sources: list[str] = []

    def read_source(path: str) -> str:
        sources.append(path)
        return f"image: docker.io/{reader_pod.PROFILES['aws'].image}:1.0@{A}\n"

    out = tmp_path / "out"
    status = reader_pod.main(
        ["start", "rdr", "--profile", "aws", "--out", str(out), "--ttl", "30m", "--s3"],
        read_source=read_source,
    )
    assert status == 0
    assert sources == [reader_pod.PROFILES["aws"].source]
    (container,) = json.loads((out / "pod.json").read_text())["spec"]["containers"]
    assert container["image"] == f"{reader_pod.PROFILES['aws'].image}:1.0@{A}"
    assert container["command"] == ["sleep", "1800"]
    assert container["envFrom"] == [{"secretRef": {"name": "s3-readonly-credentials"}}]


@pytest.mark.parametrize(
    "argv",
    [
        ["start", "rdr", "--profile", "aws", "--out", "OUT", "--writable"],
        ["start", "rdr", "--profile", "aws", "--out", "FULL"],
        ["start", "rdr", "--profile", "colmap", "--out", "OUT"],
        ["fetch", "Rdr", "/a", "b"],
    ],
)
def test_usage_errors_exit_2(tmp_path: Path, argv: list[str]) -> None:
    """A writable mount without a claim, a used folder, a profile, or a name that fails."""

    (tmp_path / "FULL").mkdir()
    (tmp_path / "FULL" / "pod.json").write_text("{}")
    paths = [str(tmp_path / part) if part in ("OUT", "FULL") else part for part in argv]
    with pytest.raises(SystemExit) as stop:
        reader_pod.main(paths)
    assert stop.value.code == 2


@pytest.mark.parametrize("receipt", ["wrong", "missing", "render", "invalid"])
def test_stop_requires_proof_of_the_original_reader(
    fake: FakeKubectl, tmp_path: Path, receipt: str
) -> None:
    """An empty folder, a render or a different Pod cannot identify the task's reader."""

    (tmp_path / "context.json").write_text(json.dumps({"id": "cluster-a"}))
    if receipt == "wrong":
        (tmp_path / "created.json").write_text(json.dumps(pod(uid="original")))
    elif receipt == "render":
        (tmp_path / "pod.json").write_text(json.dumps(pod()))
    elif receipt == "invalid":
        (tmp_path / "created.json").write_text("null")
    assert reader_pod.stop("ihv-cenic", "rdr", tmp_path) == 1
    assert not fake.named("delete")
    assert not fake.named("logs")


@pytest.mark.parametrize("verb", ["exec", "fetch", "stop"])
@pytest.mark.parametrize(
    "change", ["replacement", "wrong-context", "missing", "wrong-namespace"]
)
def test_reader_refuses_an_unverified_identity(
    fake: FakeKubectl, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, verb: str, change: str
) -> None:
    """Even a labeled reader needs a create receipt from the same Pod and context."""

    out = tmp_path / "receipt"
    assert reader_pod.start(request(), out) == 0
    fake.calls.clear()
    if change == "replacement":
        fake.pods = [pod(uid="other")]
    elif change == "wrong-context":
        monkeypatch.setattr(kubectl, "context_id", lambda: "other-context")
    elif change == "wrong-namespace":
        receipt = json.loads((out / "created.json").read_text())
        receipt["metadata"]["namespace"] = "other"
        (out / "created.json").write_text(json.dumps(receipt))
    else:
        (out / "created.json").unlink()
    script = tmp_path / "script"
    script.write_text("echo ready")
    local = tmp_path / "copy"
    options = {"exec": ["--script", str(script)], "fetch": ["/file", str(local)], "stop": []}
    assert reader_pod.main([verb, "rdr", "--out", str(out), *options[verb]]) == 1
    assert not fake.named("exec")
    assert not fake.named("delete")
    assert not fake.named("logs")
    assert not local.exists()
    if change != "replacement":
        assert not fake.named("get")


@pytest.mark.parametrize("verb", ["exec", "fetch"])
def test_reader_needs_start_folder_before_contacting_the_pod(
    fake: FakeKubectl, tmp_path: Path, verb: str
) -> None:
    """No remote command can run without a receipt."""

    script = tmp_path / "script"
    script.write_text("echo ready")
    args = ["--script", str(script)] if verb == "exec" else ["/file", str(tmp_path / "copy")]
    fake.exec_replies = ["accepted"] if verb == "exec" else remote_file(b"data")
    with pytest.raises(SystemExit) as stopped:
        reader_pod.main([verb, "rdr", *args])
    assert stopped.value.code == 2
    assert not fake.calls


@pytest.mark.parametrize("uid", ["uid-1", "uid-2", ""])
def test_remote_checks_reader_uid_before_running_any_script(
    fake: FakeKubectl, tmp_path: Path, uid: str
) -> None:
    """A replacement between the lookup and exec must not run the script or read a file."""

    data = tmp_path / "fixture"
    data.write_text("test")
    script = 'printf "%s" "$1"'
    fake.exec_replies = ["", *remote_file(data.read_bytes())]
    folder = receipt(tmp_path)
    assert reader_pod.run_script("ihv-cenic", "rdr", script, ["hello"], out=folder) == 0
    reader_pod.fetch("ihv-cenic", "rdr", str(data), tmp_path / "copy", out=folder)
    calls = fake.named("exec")
    assert len(calls) == 3
    for i, (args, options) in enumerate(calls):
        result = subprocess.run(
            args[args.index("--") + 1 :],
            env={
                "IHV_READER_UID": uid,
                "TMPDIR": str(tmp_path),
                "PATH": "/bin:/usr/bin:/sbin:/usr/sbin",
            },
            input=options.get("input_text"),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if uid == "uid-1":
            assert result.returncode == 0, result.stderr
            if i == 0:
                assert result.stdout == "hello"
            elif i == 1:
                assert result.stdout.split() == [
                    "4",
                    hashlib.sha256(data.read_bytes()).hexdigest(),
                    "-",
                ]
            else:
                assert base64.b64decode(result.stdout) == data.read_bytes()
        else:
            assert result.returncode == 125 and not result.stdout
            assert "UID" in result.stderr

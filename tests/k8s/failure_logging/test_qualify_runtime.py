"""Tests of the probe Pods, the checks, and the steps of ``qualify_runtime``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Any
from unittest.mock import Mock

import pytest

from common.io.cluster_access import AccessRequest
from common.io.kubectl import KubectlError
from k8s.failure_logging import qualify_runtime
from k8s.failure_logging.qualify_runtime import (
    CONSUMERS,
    PROBE_COMMAND,
    SENDER_PROBE_ENV,
    SENDERS,
    Bundle,
)
from k8s.jobs import reader_pod
from k8s.jobs.derived_job import QUIET_ENV
from k8s.jobs.follow_job import EXIT_STATUS
from k8s.nodes.region_rules import north_america_expression, west_preference

ROOT = Path(__file__).resolve().parents[3]
RUNTIME = (
    f"gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:{'b' * 64}"
)
PYTHON = f"python:3.14.7-alpine3.24@sha256:{'c' * 64}"
RCLONE = f"rclone/rclone:1.75.0@sha256:{'d' * 64}"
NOW = datetime(2026, 12, 24, 3, 5, tzinfo=UTC)
NAMES = ("runtime-probe-python-1224030500", "runtime-probe-rclone-1224030500")
TEXTS = {
    "k8s/images/Dockerfile.failure-runtime": f"FROM {PYTHON}\n",
    reader_pod.PROFILES["rclone"].source: f"image: {RCLONE}\n",
}
GOOD_LOG = (
    "probe started 03:05:10Z\ncommand lacks the access key ID\ncommand lacks the secret key\n"
    "probe waits for TERM\ncommand got TERM 03:05:20Z\n"
)
LOGS = {sender: GOOD_LOG + (SENDERS[sender].alert_line or "") for sender in SENDERS}
# The failure time of each bundle, 20 seconds after the create.
FOLDER = "20261224T030520Z"
BUNDLES = {
    "python": {
        "metadata.env": "reason=wrapped command failed with exit code 143",
        "wrapped-command.env": "exit_code=143\nreceived_signal=15",
        "stdout.log": "command got TERM 03:05:20Z",
    },
    "rclone": {
        "metadata.env": "exit_code=143",
        "command.txt": f"/bin/sh\n{PROBE_COMMAND}",
        "stdout.log": "command got TERM 03:05:20Z",
    },
}


JOBS = {name: f"runtime-{name}-1224030500" for name in CONSUMERS}
STATUS = {str(outcome): status for outcome, status in EXIT_STATUS.items()}
# The folder of the bundle of the Bash wrapper, and of the later bundle of the archive.
BASH_FOLDER = "20261224T030530Z"
CONSUMER_LOGS = {
    "bash": (
        "restart validation stdout\nWrapped command failed with exit code 29\n"
        f"Persisted failure logs to s3://ihv-cenic/_logs/job/ihv-cenic/{JOBS['bash']}/"
        f"{BASH_FOLDER}/\n{SENDERS['python'].alert_line}\n"
    ),
    "archive": (
        "ihv-cenic: 2 Job failure states within the look-back window.\n"
        "nrp-thingsboard: 0 Job failure states within the look-back window.\n"
    ),
}
LISTING = "".join(
    f"{JOBS['bash']}\t{folder}\t{file}\t10\t2026-12-24T03:05:40Z\n"
    for folder, file in (
        (BASH_FOLDER, "metadata.txt"),
        (BASH_FOLDER, "job-logs.txt"),
        (BASH_FOLDER, "pods.txt"),
        ("20261224T030540Z", "job.json"),
    )
)


def readback_text(bundles: dict[str, dict[str, str]], folder: str = FOLDER) -> str:
    """Return the readback output of bundles by probe name, as the reader prints it."""

    lines = []
    for name, files in bundles.items():
        if not files:
            lines.append(f"=== {name}/")
        for file, text in files.items():
            lines += [f"=== {name}/{folder}/{file}", text, ""]
    return "\n".join(lines) + "\n"


class FakeCluster:
    """Answer each cluster call of a run from set logs and bundles, and record the calls."""

    def __init__(
        self,
        logs: dict[str, str] | None = None,
        bundles: dict[str, dict[str, str]] | None = None,
        *,
        refuse: Sequence[str] = (),
        stuck: Sequence[str] = (),
        broken: Sequence[str] = (),
        folder: str = FOLDER,
        consumer_logs: dict[str, str] | None = None,
        outcomes: dict[str, str] | None = None,
        listing: str = LISTING,
    ) -> None:
        """Keep the answers. Logs and bundles are by sender, and consumer logs by consumer.

        ``broken`` selects failed calls or mismatched identities. ``refuse`` can also name a
        consumer. ``outcomes`` gives the follow outcome of a consumer, else the passing one.
        """

        self.logs = LOGS | (logs or {})
        self.bundles = BUNDLES | (bundles or {})
        self.refuse = refuse
        self.stuck = stuck
        self.broken = broken
        self.folder = folder
        self.consumer_logs = CONSUMER_LOGS | (consumer_logs or {})
        self.outcomes = {name: CONSUMERS[name].outcome for name in CONSUMERS} | (
            outcomes or {}
        )
        self.listing = listing
        self.calls: list[tuple[Any, ...]] = []

    @staticmethod
    def sender(name: str) -> str:
        """Return the sender of a probe name, such as python of runtime-probe-python-1224."""

        return name.split("-")[2]

    def create(self, pod: dict[str, Any], *, dry_run: bool) -> dict[str, Any]:
        """Record the create, and refuse it or let it time out as set."""

        name = pod["metadata"]["name"]
        self.calls.append(("create", name, dry_run))
        if self.sender(name) in self.refuse:
            raise KubectlError(
                1,
                ["kubectl"],
                "",
                'admission webhook "pods.nrp" denied the request: utilization is too low',
            )
        if "interrupt-create" in self.broken:
            raise KeyboardInterrupt
        if "timeout" in self.broken:
            raise subprocess.TimeoutExpired(["kubectl"], 60)
        if "missing-uid" in self.broken:
            return pod
        return {**pod, "metadata": {**pod["metadata"], "uid": f"pod-{name}"}}

    def wait_running(self, namespace: str, name: str) -> dict[str, Any] | None:
        """Return a running Pod, or ``None`` for the senders in ``stuck``."""

        self.calls.append(("wait", name))
        if self.sender(name) in self.stuck:
            return None
        uid = "replacement" if "replace" in self.broken else f"pod-{name}"
        return {"metadata": {"uid": uid}, "spec": {"nodeName": "node-1"}}

    def follow(
        self, namespace: str, name: str, container: str, path: Path
    ) -> Callable[[], str]:
        """Record the follow, and return a call that writes and returns the set log."""

        self.calls.append(("follow", name, container))
        if "follow" in self.broken:
            raise OSError("kubectl did not start")

        def end() -> str:
            """Write and return the log."""

            log = self.logs[self.sender(name)]
            path.write_text(log)
            return log

        return end

    def delete(self, namespace: str, name: str, uid: str) -> float:
        """Record the delete, and fail it as set."""

        assert uid == f"pod-{name}"
        self.calls.append(("delete", name))
        if "delete" in self.broken:
            raise KubectlError(
                1, ["kubectl"], "", "error: timed out waiting for the condition"
            )
        return 12.0

    def save(self, namespace: str, name: str, uid: str, folder: Path) -> None:
        """Record the save."""

        self.calls.append(("save", name))

    def readback(self, namespace: str, names: Sequence[str], out: Path) -> str:
        """Record the readback, and print the set bundles of the names."""

        self.calls.append(("readback", tuple(names)))
        if "readback" in self.broken:
            raise RuntimeError("The reader did not start.")
        if "reader-refused" in self.broken:
            raise qualify_runtime.ReaderRefused("The server refused the reader.")
        return readback_text(
            {name: self.bundles.get(self.sender(name), {}) for name in names}, self.folder
        )

    def run_job(self, text: str, folder: Path, *, dry_run: bool) -> int:
        """Record the Job, and save the set log of its consumer as ``derived_job`` does."""

        name = json.loads(text)["metadata"]["name"]
        consumer = name.split("-")[1]
        self.calls.append(("job", name, dry_run))
        if consumer in self.refuse:
            # derived_job gives a refused create the status of a failed Job.
            return STATUS["failed"]
        if dry_run:
            return 0
        receipt = json.loads(text)
        if "missing-job-uid" not in self.broken:
            receipt["metadata"]["uid"] = f"job-{name}"
        if "different-job" in self.broken:
            receipt["metadata"]["name"] = "other"
        (folder / "created.json").write_text(json.dumps(receipt))
        logs = folder / "follow" / "logs" / f"{name}-abcde"
        logs.mkdir(parents=True)
        (logs / f"{CONSUMERS[consumer].container}.log").write_text(
            self.consumer_logs[consumer]
        )
        return STATUS[self.outcomes[consumer]]

    def bundle_listing(self, namespace: str, job: str, folder: Path) -> str:
        """Record the listing, and return the set one or fail as set."""

        self.calls.append(("listing", job))
        if "listing" in self.broken:
            raise RuntimeError("read_bundles exited with 1.")
        return self.listing

    def delete_job(self, namespace: str, name: str, uid: str) -> None:
        """Record the delete of a Job, and fail it as set."""

        assert uid == f"job-{name}"
        self.calls.append(("delete-job", name))
        if "delete-job" in self.broken:
            raise KubectlError(
                1, ["kubectl"], "", "error: timed out waiting for the condition"
            )


def launch(
    tmp_path: Path,
    cluster: FakeCluster | None,
    *argv: str,
    sleep: Callable[[float], None] = lambda seconds: None,
) -> int:
    """Run the command with fake committed files, a fixed time, and no sleep.

    A test of the probe Pods runs no consumer, unless it names consumers.
    """

    consumers = () if "--consumers" in argv else ("--consumers", "none")
    return qualify_runtime.main(
        ["run", "--image", RUNTIME, "--out", str(tmp_path / "out"), *consumers, *argv],
        cluster=cluster,
        now=lambda: NOW,
        text_of=TEXTS.__getitem__,
        sleep=sleep,
    )


def summary(tmp_path: Path) -> dict[str, Any]:
    """Return ``summary.json``, with its results by sender."""

    data = json.loads((tmp_path / "out/summary.json").read_text())
    assert data["image"] == RUNTIME
    return {**data, "results": {row["sender"]: row for row in data["results"]}}


def results(tmp_path: Path) -> dict[str, dict[str, Any]]:
    """Return the results of ``summary.json`` by sender."""

    return dict(summary(tmp_path)["results"])


def test_render_writes_a_quiet_probe_of_each_sender(tmp_path: Path) -> None:
    """Each probe copies the scripts of the new image and runs the probe under its wrapper."""

    status = qualify_runtime.main(
        ["render", "--image", RUNTIME, "--out", str(tmp_path / "out")],
        now=lambda: NOW,
        text_of=TEXTS.__getitem__,
    )

    assert status == 0
    for (sender, image), name in zip((("python", PYTHON), ("rclone", RCLONE)), NAMES):
        pod = json.loads((tmp_path / f"out/{sender}/pod.json").read_text())
        assert pod["metadata"]["name"] == name
        assert (
            pod["metadata"]["labels"][qualify_runtime.MANAGER_LABEL] == qualify_runtime.MANAGER
        )
        spec = pod["spec"]
        (init,) = spec["initContainers"]
        assert init["image"] == RUNTIME
        (container,) = spec["containers"]
        assert container["name"] == SENDERS[sender].container
        assert container["image"] == image
        assert container["command"][-1] == PROBE_COMMAND
        env = {row["name"]: row for row in container["env"]}
        for key, value in SENDER_PROBE_ENV.items():
            assert env[key]["value"] == value
        assert env["RESOURCE_NAME"]["value"] == name
        assert env["FAILURE_LOG_HIDE_S3_KEYS"]["value"] == "1"
        assert env["AWS_SECRET_ACCESS_KEY"]["valueFrom"]["secretKeyRef"] == {
            "name": "s3-credentials",
            "key": "AWS_SECRET_ACCESS_KEY",
        }
        affinity = spec["affinity"]["nodeAffinity"]
        assert affinity["preferredDuringSchedulingIgnoredDuringExecution"] == [
            west_preference()
        ]
        terms = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
        assert terms[0]["matchExpressions"][0]["operator"] == "NotIn"
        assert terms[0]["matchExpressions"][-1] == north_america_expression()


def test_the_sender_runs_and_each_channel_stays_off() -> None:
    """The probe env turns the sender on and keeps the quiet value of each channel."""

    assert SENDER_PROBE_ENV["SEND_FAILURE_ALERTS"] == "1"
    assert SENDER_PROBE_ENV["SEND_RECOVERY_ALERTS"] == "1"
    for key, value in QUIET_ENV.items():
        if key != "SEND_FAILURE_ALERTS":
            assert SENDER_PROBE_ENV[key] == value


def test_the_runtime_image_ships_the_probe_command() -> None:
    """The build copies only listed files, so the list must hold the probe command."""

    listed = (ROOT / "k8s/images/failure-runtime-sources.list").read_text().splitlines()
    path = PROBE_COMMAND.removeprefix(f"{qualify_runtime.SCRIPTS}/")
    assert path in listed
    assert (ROOT / path).is_file()


def test_run_passes_when_each_log_and_bundle_has_its_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each probe runs for the hold time, gets deleted, and passes. One reader reads both."""

    cluster = FakeCluster()
    sleeps: list[float] = []

    assert launch(tmp_path, cluster, "--hold", "3", sleep=sleeps.append) == 0

    assert sleeps == [3.0, 3.0]
    assert cluster.calls == [
        ("create", NAMES[0], False),
        ("wait", NAMES[0]),
        ("follow", NAMES[0], "backup"),
        ("delete", NAMES[0]),
        ("create", NAMES[1], False),
        ("wait", NAMES[1]),
        ("follow", NAMES[1], "copy"),
        ("delete", NAMES[1]),
        ("readback", NAMES),
    ]
    data = summary(tmp_path)
    assert data["readback"] == "Pass"
    rows = data["results"]
    assert {sender: row["result"] for sender, row in rows.items()} == {
        "python": "Pass",
        "rclone": "Pass",
    }
    assert rows["python"]["node"] == "node-1"
    assert rows["python"]["delete_seconds"] == 12.0
    receipt = json.loads((tmp_path / "out/python/created.json").read_text())
    assert receipt["metadata"]["uid"] == f"pod-{NAMES[0]}"
    assert rows["python"]["created"] == "20261224T030500Z"
    assert (tmp_path / "out/python/probe.log").read_text() == LOGS["python"]
    assert f"python {NAMES[0]} Pass" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("logs", "bundles", "sender", "failed"),
    [
        (
            {"python": LOGS["python"].replace("command got TERM", "x")},
            {},
            "python",
            ["log: command got TERM"],
        ),
        (
            {"rclone": LOGS["rclone"].replace("probe waits for TERM\n", "")},
            {},
            "rclone",
            ["log: probe waits for TERM"],
        ),
        ({"python": GOOD_LOG}, {}, "python", [f"log: {SENDERS['python'].alert_line}"]),
        ({"rclone": GOOD_LOG}, {}, "rclone", [f"log: {SENDERS['rclone'].alert_line}"]),
        (
            {"python": LOGS["python"].replace("lacks the secret", "sees the secret")},
            {},
            "python",
            ["log: command lacks the secret key"],
        ),
        ({}, {"rclone": {}}, "rclone", ["bundle: none"]),
        (
            {},
            {"python": {**BUNDLES["python"], "wrapped-command.env": "exit_code=143"}},
            "python",
            ["bundle wrapped-command.env: received_signal=15"],
        ),
        (
            {},
            {"rclone": {**BUNDLES["rclone"], "command.txt": "/bin/sh"}},
            "rclone",
            [f"bundle command.txt: {PROBE_COMMAND}"],
        ),
    ],
)
def test_a_missing_line_fails_its_sender(
    logs: dict[str, str],
    bundles: dict[str, dict[str, str]],
    sender: str,
    failed: list[str],
    tmp_path: Path,
) -> None:
    """A missing probe line, alert line, bundle, or bundle line fails a check."""

    assert launch(tmp_path, FakeCluster(logs, bundles)) == 1

    rows = results(tmp_path)
    assert rows[sender]["result"] == "Fail"
    assert rows[sender]["failed"] == failed
    other = "rclone" if sender == "python" else "python"
    assert rows[other]["result"] == "Pass"


@pytest.mark.parametrize(
    ("folder", "fails"), [("20261224T030000Z", False), ("20261224T025959Z", True)]
)
def test_a_bundle_of_an_older_probe_of_the_same_name_fails(
    folder: str, fails: bool, tmp_path: Path
) -> None:
    """A bundle more than 5 minutes older than the create is from another probe."""

    assert launch(tmp_path, FakeCluster(folder=folder)) == (1 if fails else 0)

    expected = [f"bundle: {folder} is older than the probe"] if fails else []
    assert results(tmp_path)["python"]["failed"] == expected


def test_a_refused_create_is_refused_and_the_other_sender_still_runs(tmp_path: Path) -> None:
    """The webhook refusal gives Refused and status 2, and the reader reads only the other."""

    cluster = FakeCluster(refuse=["python"])

    assert launch(tmp_path, cluster) == 2

    rows = results(tmp_path)
    assert rows["python"]["result"] == "Refused"
    assert "denied the request" in rows["python"]["error"]
    assert rows["rclone"]["result"] == "Pass"
    assert cluster.calls[-1] == ("readback", (NAMES[1],))
    assert ("delete", NAMES[0]) not in cluster.calls


@pytest.mark.parametrize("failure", ["timeout", "missing-uid"])
def test_uncertain_probe_creation_never_deletes_a_namesake(
    tmp_path: Path, failure: str
) -> None:
    """An uncertain create leaves evidence and no authority to delete a Pod by name."""

    cluster = FakeCluster(broken=[failure])

    assert launch(tmp_path, cluster, "--senders", "rclone") == 1

    assert results(tmp_path)["rclone"]["failed"] == ["create"]
    assert cluster.calls == [("create", NAMES[1], False)]
    launch_record = json.loads((tmp_path / "out/rclone/launch.json").read_text())
    assert launch_record["phase"] == "uncertain"
    assert launch_record["name"] == NAMES[1]
    assert not (tmp_path / "out/rclone/created.json").exists()


def test_probe_interrupt_leaves_the_create_unconfirmed(tmp_path: Path) -> None:
    """Keep the name for reconciliation when the create response never arrived."""

    cluster = FakeCluster(broken=["interrupt-create"])
    with pytest.raises(KeyboardInterrupt):
        launch(tmp_path, cluster, "--senders", "rclone")
    assert cluster.calls == [("create", NAMES[1], False)]
    receipt = json.loads((tmp_path / "out/rclone/launch.json").read_text())
    assert receipt["phase"] == "uncertain" and receipt["name"] == NAMES[1]
    assert not (tmp_path / "out/rclone/created.json").exists()


def test_replaced_probe_never_starts_a_log_stream(tmp_path: Path) -> None:
    """Never use a replacement as evidence for the accepted Pod."""

    cluster = FakeCluster(broken=["replace"])
    assert launch(tmp_path, cluster, "--senders", "rclone") == 1
    assert results(tmp_path)["rclone"]["failed"] == ["probe"]
    assert not any(call[0] == "follow" for call in cluster.calls)


@pytest.mark.parametrize("case", ["missing-job-uid", "different-job"])
def test_bash_cleanup_requires_the_job_receipt(tmp_path: Path, case: str) -> None:
    """A missing UID or different Job name must prevent deletion."""

    cluster = FakeCluster(broken=[case])
    assert launch(tmp_path, cluster, "--consumers", "bash") == 1
    assert results(tmp_path)["bash"]["failed"] == ["create"]
    assert not any(call[0] == "delete-job" for call in cluster.calls)


@pytest.mark.parametrize("decision", ["allowed", "denied", "unknown"])
def test_log_stream_checks_exact_access_and_pins_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decision: str
) -> None:
    """Ask for logs of this Pod only. Do not open the file or spawn on a denial."""

    client = Mock(prefix=["--context", "fixture"])
    client.check.return_value = decision
    monkeypatch.setattr(qualify_runtime, "operator_access", lambda: client)
    popen = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    path = tmp_path / "probe.log"
    cluster = qualify_runtime.Kubectl()
    if decision == "denied":
        with pytest.raises(KubectlError, match="denied"):
            cluster.follow("ns", "probe", "backup", path)
        popen.assert_not_called()
        assert not path.exists()
    else:
        end = cluster.follow("ns", "probe", "backup", path)
        end()
        assert popen.call_args.args[0] == [
            "kubectl",
            "--context",
            "fixture",
            "-n",
            "ns",
            "logs",
            "-f",
            "probe",
            "-c",
            "backup",
        ]
    client.check.assert_called_once_with(
        AccessRequest("get", "pods", "ns", name="probe", subresource="log")
    )


def test_a_probe_that_does_not_run_keeps_its_evidence_and_is_deleted(tmp_path: Path) -> None:
    """A Pod that never runs fails its run check, saves its state and logs, and goes away."""

    cluster = FakeCluster(stuck=["rclone"])

    assert launch(tmp_path, cluster) == 1

    assert results(tmp_path)["rclone"]["failed"] == ["running"]
    assert cluster.calls[-4:] == [
        ("wait", NAMES[1]),
        ("save", NAMES[1]),
        ("delete", NAMES[1]),
        ("readback", (NAMES[0],)),
    ]


def test_an_error_after_the_create_deletes_the_probe_and_the_run_goes_on(
    tmp_path: Path,
) -> None:
    """A follow that fails is a failed check, the Pod goes away, and the summary stays."""

    cluster = FakeCluster(broken=["follow"])

    assert launch(tmp_path, cluster) == 1

    rows = results(tmp_path)
    for sender in ("python", "rclone"):
        assert rows[sender]["failed"] == ["probe"]
        assert rows[sender]["error"] == "kubectl did not start"
    assert [call for call in cluster.calls if call[0] == "delete"] == [
        ("delete", NAMES[0]),
        ("delete", NAMES[1]),
    ]


def test_a_failed_delete_fails_its_check_and_the_run_goes_on(tmp_path: Path) -> None:
    """A delete that fails is a failed check with its error, and the next probe still runs."""

    cluster = FakeCluster(broken=["delete"])

    assert launch(tmp_path, cluster) == 1

    rows = results(tmp_path)
    for sender in ("python", "rclone"):
        assert rows[sender]["failed"] == ["delete"]
        assert rows[sender]["error"] == "error: timed out waiting for the condition"
    assert len([call for call in cluster.calls if call[0] == "delete"]) == 2


def test_a_failed_readback_fails_each_bundle_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without the readback, no bundle is known, so each sender fails."""

    assert launch(tmp_path, FakeCluster(broken=["readback"])) == 1

    data = summary(tmp_path)
    assert data["readback"] == "Fail"
    assert data["results"]["python"]["failed"] == ["bundle: none"]
    assert data["results"]["rclone"]["failed"] == ["bundle: none"]
    assert "readback: The reader did not start." in capsys.readouterr().err


def test_a_refused_reader_exits_2(tmp_path: Path) -> None:
    """The webhook can refuse the reader too, and that gives status 2, as for a probe."""

    assert launch(tmp_path, FakeCluster(broken=["reader-refused"])) == 2
    assert summary(tmp_path)["readback"] == "Refused"


def test_dry_run_sends_each_probe_to_the_server_only(tmp_path: Path) -> None:
    """A dry run creates nothing, follows nothing, and writes no summary."""

    cluster = FakeCluster()

    assert launch(tmp_path, cluster, "--dry-run", "--senders", "rclone") == 0
    assert cluster.calls == [("create", NAMES[1], True)]
    assert not (tmp_path / "out/summary.json").exists()


def test_a_dry_run_that_the_server_refuses_exits_2(tmp_path: Path) -> None:
    """A refusal of the dry run gives status 2."""

    assert launch(tmp_path, FakeCluster(refuse=["python"]), "--dry-run") == 2


def test_a_committed_file_without_one_pin_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The main image comes from a committed pin, so a missing pin stops the command."""

    status = qualify_runtime.main(
        ["render", "--image", RUNTIME, "--out", str(tmp_path / "out")],
        now=lambda: NOW,
        text_of=lambda path: "FROM python:3.14\n",
    )

    assert status == 2
    assert "must pin python with one digest" in capsys.readouterr().err


@pytest.mark.parametrize(
    "argv",
    [
        ["run", "--image", RUNTIME.replace("ihv-failure-runtime", "ihv-operations")],
        ["run", "--image", RUNTIME.split("@")[0] + ":latest"],
        ["run", "--image", RUNTIME, "--senders", "bash"],
        ["run", "--image", RUNTIME, "--senders", "python,python"],
        ["render", "--image", RUNTIME, "--dry-run"],
        ["run", "--image", RUNTIME, "--hold", "0"],
        ["run", "--image", RUNTIME, "--hold", "301"],
        ["run", "--image", RUNTIME, "--hold", "soon"],
    ],
)
def test_usage_errors_exit_2(argv: list[str], tmp_path: Path) -> None:
    """Another image, a tag, a bad sender list, a dry render, or a bad hold stops."""

    with pytest.raises(SystemExit) as stopped:
        qualify_runtime.main(
            [*argv, "--out", str(tmp_path / "out")], text_of=TEXTS.__getitem__
        )
    assert stopped.value.code == 2


def test_bundle_files_reads_the_folder_and_files_of_each_probe() -> None:
    """The parser keeps the folder and the lines of each file, and None for no bundle."""

    text = readback_text(
        {"a": {"one.log": "x\ny", "two.env": "z"}, "b": {}}, "20261224T030520Z"
    )

    assert qualify_runtime.bundle_files(text) == {
        "a": Bundle("20261224T030520Z", {"one.log": "x\ny\n", "two.env": "z\n"}),
        "b": None,
    }


def test_kubectl_create_and_delete_send_the_expected_commands(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A probe delete must specify the UID and preserve the Pod grace period."""

    calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run(*args: str, **options: Any) -> str:
        """Record the kubectl call."""

        calls.append((args, options))
        return '{"metadata": {"uid": "u"}}'

    monkeypatch.setattr(qualify_runtime.kubectl, "run", run)
    cluster = qualify_runtime.Kubectl(sleep=lambda seconds: None)
    pod = {"metadata": {"name": "p", "namespace": "ihv-cenic"}}

    assert cluster.create(pod, dry_run=True) == {"metadata": {"uid": "u"}}
    monkeypatch.setattr(qualify_runtime.kubectl, "run_json", lambda *args, **kwargs: None)
    cluster.delete("ihv-cenic", "p", "u")

    (create_args, create_options), (delete_args, delete_options) = calls
    assert create_args == ("create", "--dry-run=server", "-f", "-", "-o", "json")
    assert json.loads(create_options["input_text"]) == pod
    assert delete_args == ("delete", "--raw", "/api/v1/namespaces/ihv-cenic/pods/p", "-f", "-")
    body = json.loads(delete_options["input_text"])
    assert body["preconditions"] == {"uid": "u"}
    assert "gracePeriodSeconds" not in body


@pytest.mark.parametrize(("started", "stopped"), [(1, True), (2, False)])
def test_kubectl_readback_stops_a_reader_that_does_not_run(
    started: int, stopped: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reader that never runs gets stopped, and a refused reader raises ReaderRefused."""

    stops: list[str] = []

    def stop(namespace: str, name: str, folder: Path) -> int:
        """Record the stop."""

        stops.append(name)
        return 0

    monkeypatch.setattr(reader_pod, "head_text", lambda path: f"image: {RCLONE}\n")

    def start(request: reader_pod.Request, folder: Path) -> int:
        if started != 2:
            folder.mkdir()
            (folder / "created.json").write_text("{}")
        return started

    monkeypatch.setattr(reader_pod, "start", start)
    monkeypatch.setattr(reader_pod, "stop", stop)
    expected = qualify_runtime.ReaderRefused if started == 2 else RuntimeError

    with pytest.raises(expected):
        qualify_runtime.Kubectl().readback("ihv-cenic", [NAMES[0]], tmp_path)
    assert stops == ([f"{NAMES[0]}-read"] if stopped else [])


@pytest.mark.parametrize(
    ("keys", "line"), [({}, "lacks"), ({"AWS_ACCESS_KEY_ID": "k"}, "sees")]
)
def test_probe_command_exits_143_on_term(keys: dict[str, str], line: str) -> None:
    """The probe script tells whether it sees a key, and exits 143 when it gets TERM."""

    env = {"PATH": os.environ["PATH"], "PROBE_SECONDS": "30", **keys}
    # The block closes the pipe and reaps the script, and the kill stops a script that a
    # time-out left. Else a later gc.collect() reports them and fails another test.
    with subprocess.Popen(
        ["sh", str(ROOT / "k8s/failure_logging/probe_command.sh")],
        stdout=subprocess.PIPE,
        text=True,
        env=env,
    ) as process:
        try:
            assert process.stdout is not None
            seen = [process.stdout.readline()]
            # The script prints this line after it sets its trap. An empty line is the end of
            # output.
            while seen[-1] not in ("probe waits for TERM\n", ""):
                seen.append(process.stdout.readline())
            assert seen[-1] == "probe waits for TERM\n"
            # The script prints the line before it blocks in wait. A TERM before the block
            # can wait for the sleep, so the signal comes after a pause.
            time.sleep(0.5)
            process.send_signal(signal.SIGTERM)
            output, _ = process.communicate(timeout=10)
        finally:
            if process.poll() is None:
                process.kill()

    assert process.returncode == 143
    assert f"command {line} the access key ID\n" in seen
    assert "command got TERM" in output


def render_consumers(tmp_path: Path, *argv: str) -> tuple[int, dict[str, dict[str, Any]]]:
    """Render with the committed consumer manifests, and return the status and Jobs."""

    status = qualify_runtime.main(
        ["render", "--image", RUNTIME, "--out", str(tmp_path / "out"), *argv],
        now=lambda: NOW,
        text_of=TEXTS.__getitem__,
    )
    jobs = {
        name: json.loads(path.read_text())
        for name in CONSUMERS
        if (path := tmp_path / f"out/{name}/job.json").exists()
    }
    return status, jobs


def containers(job: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return each container and init container of a Job by name."""

    spec = job["spec"]["template"]["spec"]
    return {row["name"]: row for row in [*spec.get("initContainers", []), *spec["containers"]]}


def env_of(container: dict[str, Any]) -> dict[str, str]:
    """Return the plain values of the env of a container."""

    return {row["name"]: row.get("value", "") for row in container.get("env", [])}


def test_render_writes_a_copy_of_each_committed_consumer(tmp_path: Path) -> None:
    """Each copy takes the new runtime where the manifest names it, and keeps the rest."""

    status, jobs = render_consumers(tmp_path)

    assert status == 0
    assert set(jobs) == set(CONSUMERS)
    for name, job in jobs.items():
        assert job["metadata"]["name"] == JOBS[name]
        assert (
            job["spec"]["activeDeadlineSeconds"] == qualify_runtime.CONSUMER_DEADLINE_SECONDS
        )
        assert (
            containers(job)["install-runtime-scripts" if name == "bash" else "archive"][
                "image"
            ]
            == RUNTIME
        )
    bash = containers(jobs["bash"])["validation"]
    assert bash["image"].startswith("alpine/k8s:")
    assert bash["command"][0].endswith("/wrap_k8s_job_with_logging.sh")
    assert env_of(bash) | SENDER_PROBE_ENV == env_of(bash)
    assert env_of(bash)["RESOURCE_NAME"] == JOBS["bash"]
    assert jobs["bash"]["spec"]["template"]["spec"]["serviceAccountName"] == (
        "failure-log-validation"
    )
    archive = containers(jobs["archive"])["archive"]
    assert env_of(archive) | QUIET_ENV == env_of(archive)


def test_validate_delivery_keeps_the_channels_of_the_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With delivery, the Bash copy turns no channel off, and the command says so."""

    status, jobs = render_consumers(tmp_path, "--consumers", "bash", "--validate-delivery")

    assert status == 0
    assert set(jobs) == {"bash"}
    env = env_of(containers(jobs["bash"])["validation"])
    assert env["SEND_FAILURE_ALERTS"] == "1"
    assert env["RESOURCE_NAME"] == JOBS["bash"]
    for key in ("FAILURE_ALERT_NOTIFICATIONS_ENABLED", "SLACK_WEBHOOK_URL"):
        assert key not in env
    assert "sends a real email and Slack message" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv",
    [
        ("--consumers", "archive", "--validate-delivery"),
        ("--consumers", "bash,bash"),
        ("--consumers", "cron"),
    ],
)
def test_a_wrong_consumer_option_is_a_usage_error(
    tmp_path: Path, argv: tuple[str, ...]
) -> None:
    """Delivery needs the Bash copy, and each consumer is known and named once."""

    with pytest.raises(SystemExit) as stopped:
        launch(tmp_path, FakeCluster(), *argv)
    assert stopped.value.code == 2


def test_run_passes_when_each_consumer_has_its_outcome_lines_and_bundle(
    tmp_path: Path,
) -> None:
    """The Bash copy fails on purpose, and only it gets a bundle listing."""

    cluster = FakeCluster()

    assert launch(tmp_path, cluster, "--consumers", "bash,archive") == 0
    rows = results(tmp_path)
    assert {name: rows[name]["result"] for name in CONSUMERS} == dict.fromkeys(
        CONSUMERS, "Pass"
    )
    assert [call for call in cluster.calls if call[0] in ("job", "listing", "delete-job")] == [
        ("job", JOBS["bash"], False),
        ("listing", JOBS["bash"]),
        ("delete-job", JOBS["bash"]),
        ("job", JOBS["archive"], False),
    ]


@pytest.mark.parametrize(
    ("changes", "consumer", "failed"),
    [
        ({"outcomes": {"bash": "succeeded"}}, "bash", ["outcome: succeeded"]),
        ({"outcomes": {"archive": "failed"}}, "archive", ["outcome: failed"]),
        ({"outcomes": {"archive": "running"}}, "archive", ["outcome: running"]),
        (
            {"consumer_logs": {"bash": CONSUMER_LOGS["bash"].replace("Persisted", "Kept")}},
            "bash",
            ["log: Persisted failure logs to s3://", "bundle: the log names none"],
        ),
        (
            {"consumer_logs": {"bash": CONSUMER_LOGS["bash"].replace("SMTP", "Mail")}},
            "bash",
            [f"log: {SENDERS['python'].alert_line}"],
        ),
        (
            {"listing": LISTING.replace("pods.txt", "pods.json")},
            "bash",
            [f"bundle {BASH_FOLDER}: pods.txt"],
        ),
        (
            {"listing": LISTING.replace(BASH_FOLDER, "20261224T030540Z")},
            "bash",
            [f"bundle {BASH_FOLDER}: {file}" for file in CONSUMERS["bash"].bundle_files],
        ),
        ({"broken": ["listing"]}, "bash", ["bundle: listing"]),
        ({"broken": ["delete-job"]}, "bash", ["delete"]),
        (
            {"consumer_logs": {"archive": CONSUMER_LOGS["archive"].split("\n")[0]}},
            "archive",
            ["log: nrp-thingsboard: "],
        ),
    ],
)
def test_a_missing_outcome_line_or_file_fails_its_consumer(
    tmp_path: Path, changes: dict[str, Any], consumer: str, failed: list[str]
) -> None:
    """A copy fails on a wrong outcome, a missing log line, or a missing bundle file."""

    assert launch(tmp_path, FakeCluster(**changes), "--consumers", "bash,archive") == 1
    rows = results(tmp_path)
    assert rows[consumer]["result"] == "Fail"
    assert rows[consumer]["failed"] == failed
    other = next(name for name in CONSUMERS if name != consumer)
    assert rows[other]["result"] == "Pass"


def test_a_refused_consumer_is_refused_and_the_other_still_runs(tmp_path: Path) -> None:
    """A copy without a created Job, with the status of a failed Job, was refused."""

    cluster = FakeCluster(refuse=["bash"])

    assert launch(tmp_path, cluster, "--consumers", "bash,archive") == 2
    rows = results(tmp_path)
    assert rows["bash"]["result"] == "Refused"
    assert rows["archive"]["result"] == "Pass"
    assert ("listing", JOBS["bash"]) not in cluster.calls
    assert ("delete-job", JOBS["bash"]) not in cluster.calls


def test_delivery_fails_a_bash_copy_whose_sender_suppressed_the_alert(tmp_path: Path) -> None:
    """With delivery, the suppressed line means that the sender sent nothing."""

    sent = CONSUMER_LOGS["bash"].replace(f"{SENDERS['python'].alert_line}\n", "")
    argv = ("--consumers", "bash", "--validate-delivery")

    assert launch(tmp_path / "quiet", FakeCluster(), *argv) == 1
    assert results(tmp_path / "quiet")["bash"]["failed"] == [
        "log has: SMTP alerting suppressed"
    ]
    assert launch(tmp_path / "sent", FakeCluster(consumer_logs={"bash": sent}), *argv) == 0


def test_dry_run_sends_each_consumer_to_the_server_only(tmp_path: Path) -> None:
    """A dry run makes no Job, and a refused copy gives exit status 2."""

    cluster = FakeCluster()
    argv = ("--dry-run", "--senders", "rclone", "--consumers", "bash,archive")

    assert launch(tmp_path / "accepted", cluster, *argv) == 0
    assert cluster.calls[1:] == [("job", JOBS["bash"], True), ("job", JOBS["archive"], True)]
    assert launch(tmp_path / "refused", FakeCluster(refuse=["archive"]), *argv) == 2


@pytest.mark.parametrize(
    ("status", "error"), [(2, qualify_runtime.ReaderRefused), (1, RuntimeError)]
)
def test_bundle_listing_maps_the_status_of_read_bundles(
    tmp_path: Path, monkeypatch, status: int, error: type[Exception]
) -> None:
    """A refused reader stays refused, and another failure is an error."""

    calls: list[list[str]] = []

    def listed(argv: list[str]) -> int:
        """Record the arguments, and return the set status."""

        calls.append(argv)
        return status

    monkeypatch.setattr(qualify_runtime.read_bundles, "main", listed)

    with pytest.raises(error):
        qualify_runtime.Kubectl().bundle_listing("ihv-cenic", JOBS["bash"], tmp_path)
    assert calls == [
        [
            "--namespace",
            "ihv-cenic",
            "--job",
            JOBS["bash"],
            "--out",
            str(tmp_path),
            "--list-only",
        ]
    ]


def test_bundle_listing_returns_the_listing_of_read_bundles(
    tmp_path: Path, monkeypatch
) -> None:
    """After a listing, the call returns the text of ``listing.tsv``."""

    def listed(argv: list[str]) -> int:
        """Write the listing as read_bundles does."""

        (Path(argv[argv.index("--out") + 1]) / "listing.tsv").write_text(LISTING)
        return 0

    monkeypatch.setattr(qualify_runtime.read_bundles, "main", listed)

    assert qualify_runtime.Kubectl().bundle_listing("ihv-cenic", JOBS["bash"], tmp_path) == (
        LISTING
    )


def test_run_job_follows_the_copy_with_derived_job(tmp_path: Path, monkeypatch) -> None:
    """The real call passes the dry run and the follow limit to ``derived_job.run``."""

    calls: list[tuple[Any, ...]] = []

    def followed(text: str, out: Path, *, dry_run: bool, timeout: float) -> int:
        """Record the call, and return the status of a failed Job."""

        calls.append((text, out, dry_run, timeout))
        return 2

    monkeypatch.setattr(qualify_runtime.derived_job, "run", followed)

    assert qualify_runtime.Kubectl().run_job("{}", tmp_path, dry_run=True) == 2
    assert calls == [("{}", tmp_path, True, qualify_runtime.CONSUMER_FOLLOW_SECONDS)]


def test_delete_job_waits_for_the_job_and_its_pods(monkeypatch) -> None:
    """The real call deletes the Job with a wait and a time limit."""

    calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run(*args: str, **options: Any) -> str:
        """Record the kubectl call."""

        calls.append((args, options))
        return ""

    monkeypatch.setattr(qualify_runtime.kubectl, "run", run)

    get = Mock(side_effect=[{"metadata": {"uid": "accepted"}}, {"metadata": {"uid": "other"}}])
    monkeypatch.setattr(qualify_runtime.kubectl, "run_json", get)
    sleep = Mock()
    qualify_runtime.Kubectl(sleep=sleep).delete_job("ihv-cenic", JOBS["bash"], "accepted")
    ((args, options),) = calls
    path = f"/apis/batch/v1/namespaces/ihv-cenic/jobs/{JOBS['bash']}"
    assert args == ("delete", "--raw", path, "-f", "-")
    body = json.loads(options["input_text"])
    assert body["preconditions"] == {"uid": "accepted"}
    assert body["propagationPolicy"] == "Foreground"
    assert get.call_count == 2
    sleep.assert_called_once()


def test_null_create_reply_keeps_the_probe_unconfirmed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A malformed success response does not prove that this run owns a Pod."""

    monkeypatch.setattr(qualify_runtime.kubectl, "run", lambda *args, **kwargs: "null")
    with pytest.raises(ValueError, match="create"):
        qualify_runtime.Kubectl().create({"metadata": {"namespace": "ns"}}, dry_run=False)


def test_probe_delete_requires_a_uid_and_stops_waiting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not repeat a delete when the same UID remains after the timeout."""

    run = Mock(return_value="")
    monkeypatch.setattr(qualify_runtime.kubectl, "run", run)
    monkeypatch.setattr(
        qualify_runtime.kubectl, "run_json", lambda *args, **kwargs: {"metadata": {"uid": "u"}}
    )
    monkeypatch.setattr(qualify_runtime, "DELETE_SECONDS", 0)
    cluster = qualify_runtime.Kubectl()
    with pytest.raises(ValueError, match="UID"):
        cluster.delete("ns", "p", "")
    run.assert_not_called()
    with pytest.raises(subprocess.TimeoutExpired):
        cluster.delete("ns", "p", "u")
    run.assert_called_once()


@pytest.mark.parametrize("case", ["accepted", "interrupted", "failed-stop"])
def test_readback_uses_the_start_folder_and_reports_cleanup(
    case: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each readback uses the original receipt, even after an interrupted start."""

    folder = tmp_path / "reader"
    cleanup: list[Path] = []

    def start(request: reader_pod.Request, out: Path) -> int:
        out.mkdir()
        (out / "created.json").write_text("{}")
        if case == "interrupted":
            raise KeyboardInterrupt
        return 0

    def run(*args: Any, out: Path) -> int:
        assert out == folder
        print("verified")
        return 0

    def stop(namespace: str, name: str, out: Path) -> int:
        cleanup.append(out)
        return int(case == "failed-stop")

    monkeypatch.setattr(reader_pod, "head_text", lambda path: f"image: {RCLONE}\n")
    monkeypatch.setattr(reader_pod, "start", start)
    monkeypatch.setattr(reader_pod, "run_script", run)
    monkeypatch.setattr(reader_pod, "stop", stop)
    cluster = qualify_runtime.Kubectl()
    if case == "accepted":
        assert cluster.readback("ihv-cenic", NAMES, tmp_path) == "verified\n"
    else:
        with pytest.raises(KeyboardInterrupt if case == "interrupted" else RuntimeError):
            cluster.readback("ihv-cenic", NAMES, tmp_path)
    assert cleanup == [folder]

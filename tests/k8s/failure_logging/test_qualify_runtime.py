"""Tests of the probe Pods, the checks, and the steps of ``qualify_runtime``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import signal
import subprocess
from typing import Any

import pytest

from common.io.kubectl import KubectlError
from k8s.failure_logging import qualify_runtime
from k8s.failure_logging.qualify_runtime import (
    PROBE_COMMAND,
    SENDER_PROBE_ENV,
    SENDERS,
    Bundle,
)
from k8s.jobs import reader_pod
from k8s.jobs.derived_job import QUIET_ENV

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
    ) -> None:
        """Keep the answers. Logs and bundles are by sender.

        ``broken`` names the calls that fail: ``follow``, ``delete``, ``timeout`` for the
        create, ``readback``, and ``reader-refused``.
        """

        self.logs = LOGS | (logs or {})
        self.bundles = BUNDLES | (bundles or {})
        self.refuse = refuse
        self.stuck = stuck
        self.broken = broken
        self.folder = folder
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
        if "timeout" in self.broken:
            raise subprocess.TimeoutExpired(["kubectl"], 60)
        return pod

    def wait_running(self, namespace: str, name: str) -> dict[str, Any] | None:
        """Return a running Pod, or ``None`` for the senders in ``stuck``."""

        self.calls.append(("wait", name))
        return None if self.sender(name) in self.stuck else {"spec": {"nodeName": "node-1"}}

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

    def delete(self, namespace: str, name: str) -> float:
        """Record the delete, and fail it as set."""

        self.calls.append(("delete", name))
        if "delete" in self.broken:
            raise KubectlError(
                1, ["kubectl"], "", "error: timed out waiting for the condition"
            )
        return 12.0

    def save(self, namespace: str, name: str, folder: Path) -> None:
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


def launch(
    tmp_path: Path,
    cluster: FakeCluster | None,
    *argv: str,
    sleep: Callable[[float], None] = lambda seconds: None,
) -> int:
    """Run the command with fake committed files, a fixed time, and no sleep."""

    return qualify_runtime.main(
        ["run", "--image", RUNTIME, "--out", str(tmp_path / "out"), *argv],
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
        (preferred,) = affinity["preferredDuringSchedulingIgnoredDuringExecution"]
        assert preferred["preference"]["matchExpressions"][0]["values"] == ["us-west"]
        terms = affinity["requiredDuringSchedulingIgnoredDuringExecution"]["nodeSelectorTerms"]
        assert terms[0]["matchExpressions"][0]["operator"] == "NotIn"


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


def test_a_create_that_times_out_deletes_a_pod_that_the_server_made(tmp_path: Path) -> None:
    """The server can make the Pod after kubectl stops, so the command deletes the name."""

    cluster = FakeCluster(broken=["timeout"])

    assert launch(tmp_path, cluster, "--senders", "rclone") == 1

    assert results(tmp_path)["rclone"]["failed"] == ["create"]
    assert cluster.calls == [("create", NAMES[1], False), ("delete", NAMES[1])]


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
    """The real calls create from standard input and delete the name with its grace period."""

    calls: list[tuple[tuple[str, ...], dict[str, Any]]] = []

    def run(*args: str, **options: Any) -> str:
        """Record the kubectl call."""

        calls.append((args, options))
        return '{"metadata": {"uid": "u"}}'

    monkeypatch.setattr(qualify_runtime.kubectl, "run", run)
    cluster = qualify_runtime.Kubectl(sleep=lambda seconds: None)
    pod = {"metadata": {"name": "p", "namespace": "ihv-cenic"}}

    assert cluster.create(pod, dry_run=True) == {"metadata": {"uid": "u"}}
    cluster.delete("ihv-cenic", "p")

    (create_args, create_options), (delete_args, _) = calls
    assert create_args == ("create", "--dry-run=server", "-f", "-", "-o", "json")
    assert json.loads(create_options["input_text"]) == pod
    assert delete_args[:3] == ("delete", "pod", "p")
    assert "--ignore-not-found" in delete_args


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
    monkeypatch.setattr(reader_pod, "start", lambda request, folder: started)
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
            process.send_signal(signal.SIGTERM)
            output, _ = process.communicate(timeout=10)
        finally:
            if process.poll() is None:
                process.kill()

    assert process.returncode == 143
    assert f"command {line} the access key ID\n" in seen
    assert "command got TERM" in output

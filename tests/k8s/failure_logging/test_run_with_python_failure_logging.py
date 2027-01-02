"""Regression tests for the Python-native failure logging wrapper."""

from __future__ import annotations

import contextlib
import gc
import os
import re
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from k8s.failure_logging import failure_log_python_commands as failure_commands
from k8s.failure_logging import run_with_python_failure_logging as failure_wrapper
from tests.support.subprocess_test_support import RecordingTextCommandRunner


def test_python_wrapper_persists_with_the_canonical_package_module(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Invoke persistence through its package module without an executable override."""

    runner = RecordingTextCommandRunner()
    monkeypatch.setattr(failure_commands.subprocess, "run", runner)
    monkeypatch.setenv("PYTHONPATH", "external/package")

    failure_commands.persist_failure_logs(
        tmp_path,
        7,
        failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
    )

    assert runner.calls[0].args == [
        sys.executable,
        "-m",
        "k8s.failure_logging.persist_k8s_failure_logs",
        "statefulset",
        "demo-sts",
        "demo-ns",
        "--reason",
        "wrapped command failed with exit code 7",
        "--tail",
        "2000",
        "--include-dir",
        str(tmp_path),
    ]
    expected_environment = dict(os.environ)
    expected_environment["PYTHONSAFEPATH"] = "1"
    expected_environment["PYTHONPATH"] = (
        f"{Path(failure_commands.__file__).resolve().parents[2]}:external/package"
    )
    assert runner.calls[0].kwargs == {
        "check": False,
        "env": expected_environment,
        "timeout": None,
    }


def test_python_wrapper_records_alerts_with_the_canonical_package_module(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Invoke alerts through their package module without an executable override."""

    runner = RecordingTextCommandRunner()
    monkeypatch.setattr(failure_commands.subprocess, "run", runner)
    monkeypatch.delenv("PYTHONPATH", raising=False)

    failure_commands.record_alert_status(
        tmp_path,
        7,
        failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns"),
    )

    assert runner.calls[0].args == [
        sys.executable,
        "-m",
        "k8s.alerting.send_failure_alert",
        "statefulset",
        "demo-sts",
        "demo-ns",
        "--reason",
        "wrapped command failed with exit code 7",
        "--status",
        "failing",
        "--exit-code",
        "7",
        "--details-file",
        str(tmp_path / "stderr.log"),
    ]
    expected_environment = dict(os.environ)
    expected_environment["PYTHONSAFEPATH"] = "1"
    expected_environment["PYTHONPATH"] = str(
        Path(failure_commands.__file__).resolve().parents[2]
    )
    assert runner.calls[0].kwargs == {
        "check": False,
        "env": expected_environment,
        "timeout": None,
    }


def test_python_wrapper_separates_alert_identity_from_capture_target(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Use a stable alert owner without changing the concrete diagnostic target."""

    runner = RecordingTextCommandRunner()
    monkeypatch.setattr(failure_commands.subprocess, "run", runner)
    monkeypatch.setenv("ALERT_RESOURCE_TYPE", "cronjob")
    monkeypatch.setenv("ALERT_RESOURCE_NAME", "map-dagster-run-pod-health")
    monkeypatch.setenv("ALERT_RESOURCE_NAMESPACE", "ihv-cenic")
    capture_target = failure_commands.FailureLogTarget(
        "pod",
        "map-dagster-run-pod-health-12345-abcd",
        "ihv-cenic",
    )

    failure_commands.persist_failure_logs(tmp_path, 1, capture_target)
    failure_commands.record_alert_status(tmp_path, 1, capture_target)

    assert runner.calls[0].args[3:6] == [
        "pod",
        "map-dagster-run-pod-health-12345-abcd",
        "ihv-cenic",
    ]
    assert runner.calls[1].args[3:6] == [
        "cronjob",
        "map-dagster-run-pod-health",
        "ihv-cenic",
    ]


def test_python_wrapper_main_preserves_a_failed_child_status(monkeypatch) -> None:
    """Keep the child status while forwarding its resolved target to both helpers."""

    persisted: list[tuple[Path, int, failure_commands.FailureLogTarget]] = []
    alerted: list[tuple[Path, int, failure_commands.FailureLogTarget]] = []
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "persist_failure_logs",
        lambda *args: persisted.append(args),
    )
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "record_alert_status",
        lambda *args: alerted.append(args),
    )
    monkeypatch.setenv("K8S_NAMESPACE", "demo-ns")
    monkeypatch.setenv("RESOURCE_NAME", "demo-sts")
    monkeypatch.setenv("RESOURCE_TYPE", "statefulset")

    assert failure_wrapper.main(["--", sys.executable, "-c", "raise SystemExit(7)"]) == 7
    expected_target = failure_commands.FailureLogTarget("statefulset", "demo-sts", "demo-ns")
    assert persisted[0][1:] == (7, expected_target)
    assert alerted[0][1:] == (7, expected_target)


def test_python_wrapper_main_skips_persistence_after_success(monkeypatch) -> None:
    """Record an OK alert transition without persisting a successful child run."""

    persisted: list[object] = []
    alerted: list[tuple[Path, int, failure_commands.FailureLogTarget]] = []
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "persist_failure_logs",
        lambda *args: persisted.append(args),
    )
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands,
        "record_alert_status",
        lambda *args: alerted.append(args),
    )
    monkeypatch.setenv("POD_NAME", "demo-pod")

    assert failure_wrapper.main(["--", sys.executable, "-c", "raise SystemExit(0)"]) == 0
    assert persisted == []
    expected_target = failure_commands.FailureLogTarget("pod", "demo-pod", "ihv-cenic")
    assert alerted[0][1:] == (0, expected_target)


def test_python_wrapper_keeps_helper_commands_outside_process_lifecycle_owner() -> None:
    """Keep package command ownership in its direct module without wrapper re-exports."""

    source = Path(failure_wrapper.__file__).read_text(encoding="utf-8")
    commands_source = Path(failure_commands.__file__).read_text(encoding="utf-8")

    assert "PERSIST_PYTHON_K8S_LOGS_HELPER" not in source
    assert "FAILURE_ALERT_HELPER" not in source
    assert "class FailureLogTarget" not in source
    assert not hasattr(failure_wrapper, "FailureLogTarget")
    assert "k8s.failure_logging.persist_k8s_failure_logs" not in source
    assert "k8s.alerting.send_failure_alert" not in source
    assert "k8s.failure_logging.persist_k8s_failure_logs" in commands_source
    assert "k8s.alerting.send_failure_alert" in commands_source


def test_python_wrapper_manifest_consumers_use_the_package_entrypoint() -> None:
    """Launch the mounted wrapper as a package so its direct imports resolve."""

    repo_root = Path(__file__).resolve().parents[3]
    manifests = [
        repo_root / "ingestion/deploy/dagster/k8s/dagster-run-pod-health.yaml",
        repo_root / "notebooks/k8s/failure-log-validation-python-rclone/jobs.yaml",
        repo_root / "notebooks" / "k8s" / "jhub-hub-restart.yaml",
        repo_root / "storage" / "k8s" / "s3-to-cephfs-cronjob.yaml",
    ]
    for manifest in manifests:
        source = manifest.read_text(encoding="utf-8")
        assert "/k8s/failure_logging/run_with_python_failure_logging.py" not in source
        assert "k8s.failure_logging.run_with_python_failure_logging" in source

    # The hub restart runs its code from the image, not from the manifest.
    hub = (repo_root / "notebooks/k8s/jhub-hub-restart.yaml").read_text(encoding="utf-8")
    assert "k8s.nodes.scale_restart_with_current_exclusions" in hub
    assert "python -c" not in hub and "import " not in hub


def test_logging_helper_deadline_keeps_failure_status_available(tmp_path, monkeypatch, capsys):
    """A stalled diagnostic helper returns after its own bounded deadline."""
    (tmp_path / "slow_diagnostic.py").write_text("import time; time.sleep(10)\n")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("PERSIST_HELPER_TIMEOUT_SECONDS", "0.1")
    failure_commands._run_module(["slow_diagnostic"])
    assert "deadline" in capsys.readouterr().err


# SIGUSR1 makes a Python process print the stack of each thread, and then it continues.
_DUMP_STACKS = (
    "import faulthandler, signal; faulthandler.register(signal.SIGUSR1, all_threads=True)"
)


def _start_module_wrapper(
    tmp_path: Path, *command: str, **popen: Any
) -> subprocess.Popen[str]:
    """Start the wrapper module as its own process, with persistence and alerts off.

    The wrapper runs as its package module, as in our manifests, after a short launcher that
    lets ``_timeout_evidence`` read its stacks.

    Args:
        tmp_path: Temporary directory for the wrapper's bundle.
        command: The command for the wrapper to run.
        popen: Extra ``subprocess.Popen`` arguments, such as ``stdout``.
    """
    launcher = (
        f"{_DUMP_STACKS}; import runpy; runpy.run_module("
        "'k8s.failure_logging.run_with_python_failure_logging', run_name='__main__', "
        "alter_sys=True)"
    )
    return subprocess.Popen(
        [sys.executable, "-c", launcher, "--"] + list(command),
        env={
            **os.environ,
            "SEND_FAILURE_ALERTS": "0",
            "PERSIST_FAILURE_LOGS": "0",
            "TMPDIR": str(tmp_path),
        },
        stderr=subprocess.PIPE,
        text=True,
        **popen,
    )


_SIGNAL_SETS = {
    "SigPnd": "pnd",
    "ShdPnd": "shd",
    "SigBlk": "blk",
    "SigIgn": "ign",
    "SigCgt": "cgt",
}
_EVIDENCE_SIGNALS = {"TERM": signal.SIGTERM, "INT": signal.SIGINT, "USR1": signal.SIGUSR1}


def _signal_sets(status: Path, keys: tuple[str, ...] = tuple(_SIGNAL_SETS)) -> str:
    """Return the sets of a ``/proc`` status file that hold SIGTERM, SIGINT, and SIGUSR1.

    The sets are pending for the thread (pnd) or the process (shd), blocked, ignored, and
    caught. For example ``TERM=shd,blk,cgt`` is a caught SIGTERM that waits behind a mask.

    Args:
        status: A process or thread status file.
        keys: The status keys to read. A thread line needs only its own pending and blocked
            sets, because the others belong to the whole process.
    """
    masks = {}
    for line in status.read_text().splitlines():
        key, _, value = line.partition(":")
        if key in keys:
            masks[_SIGNAL_SETS[key]] = int(value, 16)
    return " ".join(
        f"{name}={','.join(s for s, mask in masks.items() if mask >> (number - 1) & 1) or '-'}"
        for name, number in _EVIDENCE_SIGNALS.items()
    )


def _thread_lines(process: Path) -> str:
    """Return one indented line with the wait channel and own signal sets of each thread."""
    lines = []
    for task in sorted(process.glob("task/[0-9]*"), key=lambda path: int(path.name)):
        with contextlib.suppress(OSError, ValueError):
            wchan = (task / "wchan").read_text().strip()
            signals = _signal_sets(task / "status", ("SigPnd", "SigBlk"))
            lines.append(f"\n  thread {task.name} wchan {wchan} {signals}")
    return "".join(lines)


def _process_states(root: int) -> dict[int, str]:
    """Return one state line for the root process and each of its descendants.

    A line holds the process ID, parent, state, thread count, CPU time, and executable name.
    It leaves out the command line. Linux states come from ``/proc``, because the CI image has
    no ``ps``. On Linux each line also holds the signal sets of the process, followed by one
    indented line per thread.
    """
    rows: dict[int, tuple[int, str]] = {}
    if Path("/proc/self/stat").exists():
        for stat in Path("/proc").glob("[0-9]*/stat"):
            with contextlib.suppress(OSError, ValueError):
                text = stat.read_text()
                name = text[text.index("(") + 1 : text.rindex(")")]
                fields = text[text.rindex(")") + 2 :].split()
                wchan = (stat.parent / "wchan").read_text().strip()
                rows[int(stat.parent.name)] = (
                    int(fields[1]),
                    f"pid {stat.parent.name} ppid {fields[1]} state {fields[0]} "
                    f"wchan {wchan} threads {fields[17]} utime {fields[11]} "
                    f"stime {fields[12]} name {name}",
                )
    else:
        listing = subprocess.run(
            ["ps", "-A", "-o", "pid=,ppid=,stat=,time=,comm="],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        for line in listing.stdout.splitlines():
            pid, ppid, _rest = line.split(None, 2)
            rows[int(pid)] = (int(ppid), " ".join(line.split()))
    states: dict[int, str] = {}
    pending = [root]
    while pending:
        pid = pending.pop()
        if pid in rows:
            states[pid] = rows[pid][1]
        pending += [child for child, (parent, _line) in rows.items() if parent == pid]
    if Path("/proc/self/status").exists():
        for pid, line in states.items():
            with contextlib.suppress(OSError, ValueError):
                process = Path("/proc") / str(pid)
                signals = _signal_sets(process / "status")
                states[pid] = f"{line} {signals}{_thread_lines(process)}"
    return states


def _timeout_evidence(process: subprocess.Popen[str]) -> str:
    """Record why a wrapper missed its deadline, then stop it and its descendants.

    The evidence holds the state of each process and the Python stacks that SIGUSR1 prints.
    The children print first, so the wrapper relays their stacks if its readers still run.
    SIGUSR1 ends a process that does not handle it, so each process must run ``_DUMP_STACKS``.
    The states are read again after SIGUSR1, so a process that missed it shows the signal as
    pending or shows that it ended.
    """
    states = _process_states(process.pid)
    for pid in reversed(list(states)):
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGUSR1)
        time.sleep(0.2)
    after = _process_states(process.pid)
    for pid in states:
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    try:
        _, stderr = process.communicate(timeout=5)
    except subprocess.TimeoutExpired as error:
        stderr = error.stderr
    if isinstance(stderr, bytes):
        stderr = stderr.decode(errors="replace")
    lines = list(states.values()) or [f"pid {process.pid} not found"]
    later = list(after.values()) or [f"pid {process.pid} not found"]
    return "\n".join(
        ["Processes:", *lines, "After SIGUSR1:", *later, "Wrapper stderr:", stderr or ""]
    )


@pytest.mark.parametrize("handle_signal, expected", [(True, 23), (False, 143)])
def test_wrapper_forwards_termination_to_its_original_child(
    request, tmp_path, handle_signal, expected
):
    """Kubernetes termination reaches the application and retains its chosen exit status.

    A wrapper that misses the deadline leaves its process states and stacks in the timeout
    summary.
    """
    handler = (
        "signal.signal(signal.SIGTERM, lambda *_: sys.exit(23)); " if handle_signal else ""
    )
    # Python runs a signal handler between bytecodes, and time.sleep checks for signals only
    # when a signal interrupts its sleep. A SIGTERM that arrives after the print and before the
    # sleep starts waits for the sleep to end, so the child sleeps 30 s in short parts.
    code = (
        f"import signal,sys,time; {_DUMP_STACKS}; "
        + handler
        + "print('ready',flush=True)\nfor _ in range(300): time.sleep(0.1)"
    )
    process = _start_module_wrapper(
        tmp_path, sys.executable, "-c", code, stdout=subprocess.PIPE
    )
    # Leaving the block closes the pipes, so a timeout here cannot fail a later test.
    with process:
        try:
            assert process.stdout is not None
            assert process.stdout.readline() == "ready\n"
            process.send_signal(signal.SIGTERM)
            try:
                _, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                evidence = _timeout_evidence(process)
                request.node.user_properties.append(("ihv_timeout_evidence", evidence))
                raise
            assert process.returncode == expected, stderr
            assert not list(tmp_path.iterdir())
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)


def test_timeout_evidence_shows_states_and_stacks_without_command_lines(tmp_path) -> None:
    """The evidence of a stalled wrapper names each process and shows both Python stacks."""
    marker = "command-line-text-stays-out"
    code = (
        f"import time; {_DUMP_STACKS}; print('ready', flush=True); time.sleep(30)  # {marker}"
    )
    process = _start_module_wrapper(
        tmp_path, sys.executable, "-c", code, stdout=subprocess.PIPE
    )
    with process:
        assert process.stdout is not None
        assert process.stdout.readline() == "ready\n"
        evidence = _timeout_evidence(process)
    before, rest = evidence.split("After SIGUSR1:")
    processes = [line for line in before.splitlines()[1:] if not line.startswith(" ")]
    assert len(processes) == 2, evidence
    assert f"pid {process.pid} " in processes[0] or processes[0].startswith(f"{process.pid} ")
    assert str(process.pid) in rest.split("Wrapper stderr:")[0], evidence
    if Path("/proc/self/status").exists():
        # The wrapper forwards SIGTERM and SIGINT, unless the test worker ignores SIGINT.
        # Faulthandler catches SIGUSR1.
        assert re.search(r" TERM=cgt INT=(cgt|ign) USR1=cgt", processes[0]), evidence
        assert "\n  thread " in before, evidence
    assert "_wait_for_command" in evidence, evidence
    assert 'File "<string>", line 1 in <module>' in evidence, evidence
    assert marker not in evidence
    assert process.returncode == -signal.SIGKILL


@pytest.fixture
def terminate_when_ready(tmp_path):
    """Send a signal to this process once the wrapped command creates its ready file.

    A guard handler stays installed outside ``main()``, so a wrapper that stops handling the
    signal too early fails the test instead of ending the test run. Teardown joins the sender
    before it restores the handler.
    """
    ready = tmp_path / "ready"
    stray: list[int] = []
    previous = signal.signal(signal.SIGTERM, lambda signum, _frame: stray.append(signum))
    senders: list[threading.Thread] = []

    def send_when_ready(delay: float, signum: int) -> None:
        deadline = time.monotonic() + 10
        while not ready.exists():
            if time.monotonic() >= deadline:
                return
            time.sleep(0.02)
        time.sleep(delay)
        os.kill(os.getpid(), signum)

    def start(delay: float = 0.0, signum: int = signal.SIGTERM) -> None:
        sender = threading.Thread(target=send_when_ready, args=(delay, signum), daemon=True)
        senders.append(sender)
        sender.start()

    yield ready, start, stray
    for sender in senders:
        sender.join(15)
    signal.signal(signal.SIGTERM, previous)


def _capture_persisted_logs(
    monkeypatch, during: Callable[[], None] | None = None
) -> list[tuple[int, str, str]]:
    """Record each persisted exit status with the bundle's stdout log and metadata.

    Args:
        monkeypatch: Pytest monkeypatch fixture.
        during: Optional action to run inside the persistence step.
    """
    persisted: list[tuple[int, str, str]] = []

    def persist(bundle_dir: Path, exit_code: int, _target: object) -> None:
        if during is not None:
            during()
        stdout = bundle_dir / "stdout.log"
        persisted.append(
            (
                exit_code,
                stdout.read_text() if stdout.exists() else "",
                (bundle_dir / "wrapped-command.env").read_text(),
            )
        )

    monkeypatch.setattr(failure_wrapper._failure_log_commands, "persist_failure_logs", persist)
    monkeypatch.setattr(
        failure_wrapper._failure_log_commands, "record_alert_status", lambda *_args: None
    )
    return persisted


def test_wrapper_kills_a_command_that_ignores_termination_after_the_grace(
    monkeypatch, terminate_when_ready
) -> None:
    """A command that ignores SIGTERM is killed after the grace, and its log is persisted."""
    ready, start, stray = terminate_when_ready
    persisted = _capture_persisted_logs(monkeypatch)
    monkeypatch.setenv("FAILURE_LOG_TERM_GRACE_SECONDS", "1")
    command = f"trap '' TERM; echo before; touch '{ready}'; sleep 30"
    start()
    started = time.monotonic()

    assert failure_wrapper.main(["--", "sh", "-c", command]) == 137
    assert 1 <= time.monotonic() - started < 8
    assert [entry[:2] for entry in persisted] == [(137, "before\n")]
    assert "received_signal=15" in persisted[0][2]
    assert stray == []


def test_wrapper_persists_the_tail_when_a_child_keeps_the_output_open(
    monkeypatch, terminate_when_ready
) -> None:
    """After SIGTERM, a child that keeps the output pipe open cannot block the bounded tail."""
    ready, start, stray = terminate_when_ready
    persisted = _capture_persisted_logs(monkeypatch)
    monkeypatch.setenv("PERSIST_LOG_MAX_BYTES", "4096")
    command = f"echo before; touch '{ready}'; sleep 30 & exit 3"
    # The command exits at once, and its sleep child keeps stdout open.
    start(delay=0.5)
    started = time.monotonic()

    assert failure_wrapper.main(["--", "sh", "-c", command]) == 3
    assert time.monotonic() - started < 8
    assert [entry[:2] for entry in persisted] == [(3, "before\n")]
    assert stray == []


def test_wrapper_does_not_wait_for_a_child_that_left_the_process_group(
    monkeypatch, terminate_when_ready
) -> None:
    """A child in its own session keeps a pipe open, and the wrapper still persists in time."""
    ready, start, stray = terminate_when_ready
    persisted = _capture_persisted_logs(monkeypatch)
    pid_file = ready.with_name("escaped.pid")
    escape = (
        f"{sys.executable} -c 'import os, sys, time; os.setsid(); "
        f"open(sys.argv[1], \"w\").write(str(os.getpid())); time.sleep(12)' '{pid_file}'"
    )
    command = f"echo before; touch '{ready}'; {escape} & exit 3"
    threads_before = set(threading.enumerate())
    start(delay=0.5)
    started = time.monotonic()
    try:
        assert failure_wrapper.main(["--", "sh", "-c", command]) == 3
        assert time.monotonic() - started < 8
        assert [entry[:2] for entry in persisted] == [(3, "before\n")]
        assert stray == []
    finally:
        if pid_file.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(pid_file.read_text()), signal.SIGKILL)
    # The readers that the wrapper left must close their pipes when the child exits. Under
    # "-W error", an unclosed pipe found by the collection below fails this test.
    readers = [thread for thread in threading.enumerate() if thread not in threads_before]
    for reader in readers:
        reader.join(5)
    assert not any(reader.is_alive() for reader in readers)
    del readers
    gc.collect()


def test_wrapper_persists_the_log_when_the_command_exits_0_after_termination(
    monkeypatch, terminate_when_ready
) -> None:
    """A deadline stops the Job even when the command exits 0, so the log is kept."""
    ready, start, stray = terminate_when_ready
    persisted = _capture_persisted_logs(monkeypatch)
    command = f"trap 'exit 0' TERM; echo before; touch '{ready}'; sleep 30 & wait"
    # A TERM that comes before the shell blocks in wait can wait for the sleep, so the signal
    # comes after a pause, as in the other tests of a background child.
    start(delay=0.5)

    assert failure_wrapper.main(["--", "sh", "-c", command]) == 0
    assert [entry[:2] for entry in persisted] == [(0, "before\n")]
    assert "received_signal=15" in persisted[0][2]
    assert stray == []


def test_wrapper_keeps_handling_termination_while_it_persists_the_log(
    monkeypatch, terminate_when_ready
) -> None:
    """A SIGTERM during the upload cannot end the wrapper before the upload finishes."""
    _ready, _start, stray = terminate_when_ready
    persisted = _capture_persisted_logs(
        monkeypatch, during=lambda: os.kill(os.getpid(), signal.SIGTERM)
    )

    assert failure_wrapper.main(["--", "sh", "-c", "exit 4"]) == 4
    assert [entry[0] for entry in persisted] == [4]
    assert stray == []


def test_wrapper_forwards_an_interrupt_to_the_command(tmp_path) -> None:
    """Ctrl-C in a manual run reaches the command in its own process group."""
    ready = tmp_path / "ready"
    pid_file = tmp_path / "command.pid"
    command = f"trap 'exit 9' INT; echo $$ > '{pid_file}'; touch '{ready}'; sleep 30 & wait"
    process = _start_module_wrapper(
        tmp_path, "sh", "-c", command, stdout=subprocess.DEVNULL, start_new_session=True
    )
    with process:
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.02)
            # The pause lets the shell block in wait, so the trap runs at once.
            time.sleep(0.5)
            process.send_signal(signal.SIGINT)
            _, stderr = process.communicate(timeout=10)
            assert process.returncode == 9, stderr
        finally:
            # The command runs in its own session, so stop that group as well as the wrapper.
            for group in (
                process.pid,
                int(pid_file.read_text()) if pid_file.exists() else None,
            ):
                if group is not None:
                    with contextlib.suppress(ProcessLookupError, PermissionError):
                        os.killpg(group, signal.SIGKILL)
            process.wait(timeout=5)


def test_wrapper_leaves_an_ignored_interrupt_ignored(
    monkeypatch, terminate_when_ready
) -> None:
    """A wrapper started with SIGINT ignored, as in a background job, keeps ignoring it."""
    ready, start, stray = terminate_when_ready
    persisted = _capture_persisted_logs(monkeypatch)
    previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        start(signum=signal.SIGINT)
        assert (
            failure_wrapper.main(["--", "sh", "-c", f"touch '{ready}'; sleep 0.5; exit 5"])
            == 5
        )
    finally:
        signal.signal(signal.SIGINT, previous)
    assert [entry[:2] for entry in persisted] == [(5, "")]
    assert "received_signal" not in persisted[0][2]
    assert stray == []


@pytest.mark.parametrize(
    ("hide", "seen"),
    [("1", "None None"), ("0", "demo-access demo-secret"), (None, "demo-access demo-secret")],
)
def test_wrapper_hides_the_upload_keys_from_the_command_on_request(
    monkeypatch, hide: str | None, seen: str
) -> None:
    """Only FAILURE_LOG_HIDE_S3_KEYS=1 hides the keys from the command. The upload has them."""
    upload_keys: list[tuple[str | None, str | None]] = []
    persisted = _capture_persisted_logs(
        monkeypatch,
        during=lambda: upload_keys.append(
            (os.environ.get("AWS_ACCESS_KEY_ID"), os.environ.get("AWS_SECRET_ACCESS_KEY"))
        ),
    )
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "demo-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    if hide is None:
        monkeypatch.delenv("FAILURE_LOG_HIDE_S3_KEYS", raising=False)
    else:
        monkeypatch.setenv("FAILURE_LOG_HIDE_S3_KEYS", hide)
    show_keys = (
        "import os\n"
        "print(os.environ.get('AWS_ACCESS_KEY_ID'), os.environ.get('AWS_SECRET_ACCESS_KEY'))\n"
        "raise SystemExit(6)\n"
    )

    assert failure_wrapper.main(["--", sys.executable, "-c", show_keys]) == 6
    assert persisted[0][:2] == (6, f"{seen}\n")
    assert upload_keys == [("demo-access", "demo-secret")]

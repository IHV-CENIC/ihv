"""Apply the user GPU idle budget to a native process and its descendants."""

import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import time

from ingestion.workflows.splat_execution_budget import (
    GpuIdleBudget,
    StageMeter,
    pod_startup_wait,
)
from k8s.runtime.k8s_service_account import (
    KubernetesApiError,
    KubernetesServiceAccountClient,
)


class DeviceTrace:
    """Read the rows that the worker's ``nvidia-smi`` appends to its CSV trace.

    Each row holds the time, the GPU UUID, the utilization and the used memory. The reader
    keeps the highest used memory it has read and the number of rows that gave one.

    Args:
        path: Trace file, which may not exist yet.
    """

    def __init__(self, path):
        self.path = Path(path)
        self._position = 0
        self._buffer = ""
        self.peak_used_mib = None
        self.samples = 0

    def read(self):
        """Read the rows added since the last call, and return True when one shows GPU use."""
        if not self.path.exists():
            return False
        with self.path.open() as source:
            source.seek(self._position)
            self._buffer += source.read()
            self._position = source.tell()
        lines = self._buffer.split("\n")
        self._buffer = lines.pop()
        active = False
        for row in csv.reader(lines):
            if len(row) != 4:
                continue
            try:
                active = active or float(row[2].strip().split()[0]) > 0
            except (ValueError, IndexError):
                continue
            try:
                used = float(row[3].strip().split()[0])
            except (ValueError, IndexError):
                continue
            self.samples += 1
            if self.peak_used_mib is None or used > self.peak_used_mib:
                self.peak_used_mib = used
        return active

    def record(self):
        """Return the peak used memory in MiB and the number of memory samples."""
        return {"peak_used_mib": self.peak_used_mib, "samples": self.samples}


def read_own_pod(
    *, client_factory=KubernetesServiceAccountClient.from_environment, environ=os.environ
):
    """Get this Pod from the API server by its downward-API name and namespace.

    Args:
        client_factory: Builds the service-account client.
        environ: Supplies ``POD_NAMESPACE`` and ``POD_NAME``.

    Returns:
        The Pod in API form.

    Raises:
        KeyError: The Pod identity is absent from ``environ``.
        OSError: The projected token is absent or the API server is unreachable.
        KubernetesApiError: The API server refused the read.
    """
    path = f"/api/v1/namespaces/{environ['POD_NAMESPACE']}/pods/{environ['POD_NAME']}"
    return client_factory().request(path, timeout=10)


def measure_startup_idle(read_pod, *, utc_now=lambda: datetime.now(timezone.utc)):
    """Return the GPU idle seconds before this process started, and log the record.

    Kubernetes binds the GPU at scheduling. Image pulls and volume mounts then run before
    this process can observe the device. When the read fails, the clock starts with Python
    as before, and the owner release still bounds the time before the container starts.

    Args:
        read_pod: Returns this Pod in API form.
        utc_now: Returns the current UTC time after the read.

    Returns:
        Seconds since scheduling, or ``0.0`` when the scheduling time is unknown.
    """
    try:
        status = read_pod().get("status") or {}
        wait = pod_startup_wait(status, now=utc_now())
    except (KeyError, OSError, KubernetesApiError, ValueError) as error:
        record = {"state": "unknown", "error": type(error).__name__}
    else:
        record = (
            {"state": "unknown", "error": "NoSchedulingTime"}
            if wait is None
            else {
                "state": wait.state,
                "waited_seconds": wait.waited_seconds,
                "mounts_ready_seconds": wait.mounts_ready_seconds,
            }
        )
    print(json.dumps({"gpu_startup": record}), flush=True)
    return record.get("waited_seconds", 0.0)


def run_guarded(
    command,
    *,
    log,
    trace,
    policy,
    timeout,
    poll_seconds=1,
    startup_idle_seconds=0.0,
    receipt=None,
):
    """Run a command and stop it when the GPU stays idle past the hard limit.

    When the worker ends for any reason, the guard logs one ``gpu_allocation`` record and
    writes it to ``receipt``. The record keeps the outcome, the idle spans from scheduling,
    the CPU and memory figures of the container, and the peak used GPU memory of the trace.
    The trace samples every two seconds and includes the CUDA context, so it can miss a short
    peak that the allocator figures of the command's ``phase_profile`` record keep.

    Args:
        command: Worker command and arguments.
        log: Stream for the worker's combined output.
        trace: CSV file of GPU utilization and memory samples that the worker appends.
        policy: ``soft_seconds`` and ``hard_seconds`` of the idle budget.
        timeout: Compute seconds allowed after this process starts.
        poll_seconds: Seconds between idle checks.
        startup_idle_seconds: GPU idle time before this process started, from
            :func:`measure_startup_idle`.
        receipt: Optional path of the JSON allocation receipt.

    Raises:
        ValueError: The policy or the startup idle time is invalid.
        TimeoutError: The GPU stayed idle for the hard limit.
        subprocess.TimeoutExpired: The compute timeout ended.
        subprocess.CalledProcessError: The worker failed.
    """
    if not (math.isfinite(startup_idle_seconds) and startup_idle_seconds >= 0):
        raise ValueError("The startup idle time must be finite and not negative")
    device = DeviceTrace(trace)
    started = time.monotonic()
    clock = GpuIdleBudget(
        started_at=started - startup_idle_seconds,
        soft_seconds=policy["soft_seconds"],
        hard_seconds=policy["hard_seconds"],
    )
    meter = StageMeter()
    outcome = "guard_error"
    warned = False
    process = subprocess.Popen(
        command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
    )
    try:
        while True:
            try:
                code = process.wait(timeout=poll_seconds)
                if code:
                    outcome = "worker_failed"
                    raise subprocess.CalledProcessError(code, command)
                outcome = "completed"
                return
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            active = device.read()
            state = clock.observe(now=now, gpu_active=active)
            if active:
                warned = False
            idle = now - clock.last_active_at
            if state == "soft_limit" and not warned:
                print(
                    json.dumps({"warning": "continuous_gpu_idle_soft_limit", "seconds": idle}),
                    flush=True,
                )
                warned = True
            if state == "hard_limit":
                outcome = "gpu_idle_hard_limit"
                raise TimeoutError("Continuous GPU idle hard limit reached")
            if now - started >= timeout:
                outcome = "compute_timeout"
                raise subprocess.TimeoutExpired(command, timeout)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
        # The worker can append rows after the last poll, and they can hold the peak.
        try:
            device.read()
        except OSError as error:
            print(json.dumps({"warning": "gpu_trace_unread", "error": str(error)}), flush=True)
        record = {
            "outcome": outcome,
            "exit_code": process.returncode,
            "gpu_idle": {
                "policy": {key: policy[key] for key in ("soft_seconds", "hard_seconds")},
                "startup_idle_seconds": startup_idle_seconds,
                "spans": clock.idle_spans(now=time.monotonic()),
            },
            "resources": meter.receipt(),
            "gpu_memory": device.record(),
        }
        print(json.dumps({"gpu_allocation": record}), flush=True)
        if receipt is not None:
            try:
                Path(receipt).write_text(json.dumps(record, indent=2) + "\n")
            except OSError as error:
                print(json.dumps({"warning": "receipt_unwritten", "error": str(error)}))

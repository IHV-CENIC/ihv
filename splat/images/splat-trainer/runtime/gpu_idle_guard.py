"""Apply the user GPU idle budget to a native process and its descendants."""

import csv
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from ingestion.workflows.splat_execution_budget import GpuIdleBudget


def run_guarded(command, *, log, trace, policy, timeout, poll_seconds=1):
    trace = Path(trace)
    started = time.monotonic()
    clock = GpuIdleBudget(
        started_at=started,
        soft_seconds=policy["soft_seconds"],
        hard_seconds=policy["hard_seconds"],
    )
    position = 0
    buffer = ""
    warned = False
    process = subprocess.Popen(
        command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
    )
    try:
        while True:
            try:
                code = process.wait(timeout=poll_seconds)
                if code:
                    raise subprocess.CalledProcessError(code, command)
                return
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            active = False
            if trace.exists():
                with trace.open() as source:
                    source.seek(position)
                    buffer += source.read()
                    position = source.tell()
                lines = buffer.split("\n")
                buffer = lines.pop()
                for row in csv.reader(lines):
                    if len(row) != 4:
                        continue
                    try:
                        observed_active = float(row[2].strip().split()[0]) > 0
                    except ValueError:
                        continue
                    active = active or observed_active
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
                raise TimeoutError("Continuous GPU idle hard limit reached")
            if now - started >= timeout:
                raise subprocess.TimeoutExpired(command, timeout)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()

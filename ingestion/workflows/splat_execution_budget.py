"""Plan container CPU capacity and nested limits for incremental Splat reconstruction.

A native registration interval is a cooperative stop request. Model finalization, staging,
validation and Kubernetes scheduling need separate time. These limits do not alter solver
iterations, frame selection or geometry acceptance. Callers retain shared Job construction.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
import math
import os
from pathlib import Path
import resource
import time
from typing import Any

# The trainer samples GPU utilization every two seconds, so shorter gaps are sampling noise.
IDLE_SPAN_RECORD_SECONDS = 60


def _overhead_allowance(observed_overhead_seconds: float) -> int:
    """Return threefold the measured overhead, with a 900-second floor."""
    if (
        isinstance(observed_overhead_seconds, bool)
        or not math.isfinite(observed_overhead_seconds)
        or observed_overhead_seconds < 0
    ):
        raise ValueError("observed_overhead_seconds must be finite and nonnegative")
    return max(900, math.ceil(3 * observed_overhead_seconds))


def incremental_mapping_budget(
    *,
    registration_seconds: int = 300,
    finalization_seconds: int = 1800,
    observed_overhead_seconds: float = 300,
    scheduling_seconds: int = 1800,
    job_deadline_seconds: int | None = None,
) -> dict[str, int]:
    """Keep the Job deadline outside the native interval and durable handoff budget.

    Args:
        registration_seconds: Native cooperative registration interval, in seconds.
        finalization_seconds: Additional native cleanup time, at least 300 seconds.
        observed_overhead_seconds: Measured staging, validation and publication wall time.
        scheduling_seconds: Allowance for scheduling and container startup.
        job_deadline_seconds: Optional explicit outer cap, never below the computed minimum.

    Returns:
        Native timeout, outer deadline and each allowance in seconds. Overhead receives
        threefold headroom with a 900-second floor. The default outer cap rounds up to
        15 minutes. These are initial conservative allowances, not completion estimates.

    Raises:
        ValueError: A duration is invalid or the explicit deadline truncates the budget.
    """
    for name, value, minimum in (
        ("registration_seconds", registration_seconds, 1),
        ("finalization_seconds", finalization_seconds, 300),
        ("scheduling_seconds", scheduling_seconds, 0),
    ):
        if type(value) is not int or value < minimum:
            raise ValueError(f"{name} must be an integer of at least {minimum}")
    overhead = _overhead_allowance(observed_overhead_seconds)
    native = registration_seconds + finalization_seconds
    minimum_deadline = native + overhead + scheduling_seconds
    if job_deadline_seconds is not None and (
        type(job_deadline_seconds) is not int or job_deadline_seconds < minimum_deadline
    ):
        raise ValueError(
            f"job_deadline_seconds must be an integer of at least {minimum_deadline}"
        )
    return {
        "registration_seconds": registration_seconds,
        "finalization_seconds": finalization_seconds,
        "mapper_timeout_seconds": native,
        "staging_validation_publication_seconds": overhead,
        "scheduling_seconds": scheduling_seconds,
        "job_deadline_seconds": (
            job_deadline_seconds
            if job_deadline_seconds is not None
            else math.ceil(minimum_deadline / 900) * 900
        ),
    }


def mapping_budget_within(
    run_seconds: int,
    *,
    finalization_seconds: int = 1800,
    observed_overhead_seconds: float = 300,
) -> dict[str, int]:
    """Fit the native registration interval inside a fixed run deadline.

    The Pod deadline of a mapping Job counts from the Pod's start, and the Job's scheduling
    wait lies outside it. So the budget has no scheduling allowance, and the run deadline is
    the whole Job deadline of :func:`incremental_mapping_budget`.

    Args:
        run_seconds: The run deadline of the mapping Pod, in seconds.
        finalization_seconds: Additional native cleanup time, at least 300 seconds.
        observed_overhead_seconds: Measured staging, validation and publication wall time.

    Returns:
        The :func:`incremental_mapping_budget` result, with ``job_deadline_seconds`` equal to
        ``run_seconds``.

    Raises:
        ValueError: The run deadline leaves no registration interval.
    """
    if type(run_seconds) is not int:
        raise ValueError("run_seconds must be an integer")
    registration = (
        run_seconds - finalization_seconds - _overhead_allowance(observed_overhead_seconds)
    )
    if registration < 1:
        raise ValueError(f"run_seconds {run_seconds} leaves no registration interval")
    return incremental_mapping_budget(
        registration_seconds=registration,
        finalization_seconds=finalization_seconds,
        observed_overhead_seconds=observed_overhead_seconds,
        scheduling_seconds=0,
        job_deadline_seconds=run_seconds,
    )


def container_cpu_budget(*, cgroup_root: Path = Path("/sys/fs/cgroup")) -> dict[str, Any]:
    """Read the visible Linux cgroup-v2 quota and process affinity before CPU work.

    Args:
        cgroup_root: Mounted container cgroup directory containing ``cpu.max``.

    Returns:
        Host visibility, allowed CPUs, quota and a conservative CPU-bound thread budget.
        Fractional quotas round down, with one worker as the minimum. This is a starting
        budget for all active CPU-bound pools, not a limit on thread creation or a scaling
        guarantee. Ancestor limits outside the visible mount can impose further restrictions.

    Raises:
        ValueError: Linux affinity or a valid visible cgroup-v2 quota is unavailable.
    """
    try:
        affinity_reader = getattr(os, "sched_getaffinity", None)
        if affinity_reader is None:
            raise ValueError("Linux process affinity is unavailable")
        affinity = sorted(affinity_reader(0))
        quota_text = (cgroup_root / "cpu.max").read_text().strip()
        quota, period_text = quota_text.split()
        period = int(period_text)
        quota_cores = None if quota == "max" else int(quota) / period
        if not affinity or period <= 0 or (quota_cores is not None and quota_cores <= 0):
            raise ValueError("Invalid CPU quota or affinity")
    except (AttributeError, OSError, ValueError, ZeroDivisionError) as error:
        raise ValueError("Cannot establish the visible container CPU budget") from error
    capacity = min(len(affinity), quota_cores) if quota_cores is not None else len(affinity)
    return {
        "host_logical_cpus": os.cpu_count(),
        "affinity_cpus": affinity,
        "quota_cores": quota_cores,
        "cpu_max": quota_text,
        "thread_budget": max(1, math.floor(capacity)),
        "scope": "visible_container_cpu_limits_not_measured_scaling",
    }


def container_memory_budget(*, cgroup_root: Path = Path("/sys/fs/cgroup")) -> dict[str, Any]:
    """Read the visible cgroup-v2 memory limit, peak and current page cache for a receipt.

    The peak can include page cache from reads and writes, so the receipt also keeps the
    current anonymous and file bytes of ``memory.stat``.

    Args:
        cgroup_root: Mounted container cgroup directory.

    Returns:
        The raw ``memory.max`` text and the byte counts. An absent file, or an unlimited
        ``max``, gives ``None``.
    """

    def read(name: str) -> str | None:
        try:
            return (cgroup_root / name).read_text().strip()
        except OSError:
            return None

    def count(text: str | None) -> int | None:
        return int(text) if text is not None and text.isdigit() else None

    limit = read("memory.max")
    lines = (read("memory.stat") or "").splitlines()
    stat = {key: value for key, _, value in (line.partition(" ") for line in lines)}
    return {
        "memory_max": limit,
        "memory_max_bytes": count(limit),
        "memory_peak_bytes": count(read("memory.peak")),
        "anon_bytes": count(stat.get("anon")),
        "file_bytes": count(stat.get("file")),
    }


def process_tree_cpu_seconds() -> float:
    """Return user and system CPU seconds of this process and its waited-for children."""
    return sum(
        usage.ru_utime + usage.ru_stime
        for usage in (
            resource.getrusage(resource.RUSAGE_SELF),
            resource.getrusage(resource.RUSAGE_CHILDREN),
        )
    )


@dataclass
class StageMeter:
    """Measure the CPU use of one stage and read its container budgets for the receipt.

    Create the meter when the stage starts and call :meth:`receipt` when it ends.

    Args:
        cgroup_root: Mounted container cgroup directory.
        wall_clock: Monotonic seconds.
        cpu_clock: CPU seconds of the process tree.
    """

    cgroup_root: Path = Path("/sys/fs/cgroup")
    wall_clock: Callable[[], float] = time.monotonic
    cpu_clock: Callable[[], float] = process_tree_cpu_seconds
    _started: tuple[float, float] = field(init=False)

    def __post_init__(self) -> None:
        """Start both clocks."""
        self._started = (self.wall_clock(), self.cpu_clock())

    def receipt(self) -> dict[str, Any]:
        """Return the CPU budget, the measured parallelism, and the memory figures.

        Returns:
            ``measured_cpu_parallelism`` is CPU seconds over wall seconds since the start.
            An unreadable CPU budget becomes an ``error`` entry and keeps the receipt.
        """
        wall = self.wall_clock() - self._started[0]
        cpu = self.cpu_clock() - self._started[1]
        try:
            budget: dict[str, Any] = container_cpu_budget(cgroup_root=self.cgroup_root)
        except ValueError as error:
            budget = {"error": str(error)}
        return {
            "cpu_budget": budget,
            "cpu_seconds": cpu,
            "measured_cpu_parallelism": cpu / wall if wall > 0 else None,
            "memory": container_memory_budget(cgroup_root=self.cgroup_root),
            "peak_rss_kib": {
                "self": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "children": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            },
        }


@dataclass
class GpuIdleBudget:
    """Track continuous GPU inactivity across all phases of one allocation.

    Args:
        started_at: Monotonic start time of the allocated worker.
        soft_seconds: Warning threshold, default 300 seconds.
        hard_seconds: Stop threshold, at most the user's 900-second hard policy.
    """

    started_at: float
    soft_seconds: float = 300
    hard_seconds: float = 900
    last_active_at: float = field(init=False)
    _last_observed_at: float = field(init=False)
    _spans: list[dict[str, Any]] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        """Reject invalid policy and initialize one clock for the entire allocation."""
        if not all(
            math.isfinite(v) for v in (self.started_at, self.soft_seconds, self.hard_seconds)
        ):
            raise ValueError("GPU idle times must be finite")
        if not 0 < self.soft_seconds < self.hard_seconds <= 900:
            raise ValueError("GPU idle policy requires 0 < soft < hard <= 900 seconds")
        self.last_active_at = self._last_observed_at = self.started_at

    def observe(self, *, now: float, gpu_active: bool) -> str:
        """Return the idle state; only observed GPU activity resets the clock.

        Args:
            now: Current monotonic time, never before the previous observation.
            gpu_active: Whether the allocated GPU reports positive utilization.

        Returns:
            ``within_budget``, ``soft_limit`` or ``hard_limit``.

        Raises:
            ValueError: Time is nonfinite or moves backwards.
        """
        if not math.isfinite(now) or now < self._last_observed_at:
            raise ValueError("GPU idle observations must use increasing finite time")
        self._last_observed_at = now
        if gpu_active:
            span = self._span(now)
            if span is not None:
                self._spans.append(span)
            self.last_active_at = now
        idle = now - self.last_active_at
        if idle >= self.hard_seconds:
            return "hard_limit"
        if idle >= self.soft_seconds:
            return "soft_limit"
        return "within_budget"

    def idle_spans(self, *, now: float) -> list[dict[str, Any]]:
        """Return each idle span of at least one minute, from the allocation start.

        Args:
            now: Current monotonic time. An idle span still open at ``now`` ends the list
                with ``open`` set.

        Returns:
            Spans with ``start_seconds`` after ``started_at`` and their length in seconds.
        """
        span = self._span(now)
        return [*self._spans, *([] if span is None else [{**span, "open": True}])]

    def _span(self, now: float) -> dict[str, Any] | None:
        """Return the idle span that ends at ``now`` when it is long enough to record."""
        seconds = now - self.last_active_at
        if seconds < IDLE_SPAN_RECORD_SECONDS:
            return None
        return {"start_seconds": self.last_active_at - self.started_at, "seconds": seconds}


@dataclass(frozen=True)
class GpuStartupWait:
    """Idle time of a GPU Pod between scheduling and the start of a main container.

    Attributes:
        state: ``within_budget``, ``soft_limit`` or ``hard_limit``.
        waited_seconds: Seconds since scheduling, never negative.
        mounts_ready_seconds: Seconds until ``PodReadyToStartContainers``, which also
            includes sandbox and network setup. ``None`` while that is incomplete.
    """

    state: str
    waited_seconds: float
    mounts_ready_seconds: float | None


def gpu_startup_wait(
    *, scheduled_at: datetime, now: datetime, ready_at: datetime | None = None
) -> GpuStartupWait:
    """Apply the GPU idle limits to the time before a main container starts.

    Kubernetes binds the GPU when it schedules the Pod. Image pulls, volume mounts and init
    containers then run before the worker clock in :class:`GpuIdleBudget` can start. Owners
    outside the container measure this interval from the scheduling time. The guarded
    trainer reads the same time from its own Pod and continues the interval in its idle
    clock, so one bound spans the allocation. A worker without that read starts at zero.

    Args:
        scheduled_at: Time of the Pod's ``PodScheduled=True`` transition.
        now: Current time on a clock comparable with the API server.
        ready_at: Time of the ``PodReadyToStartContainers=True`` transition, if any.

    Returns:
        The idle state and the measured wait.
    """
    waited = max(0.0, (now - scheduled_at).total_seconds())
    state = GpuIdleBudget(started_at=0.0).observe(now=waited, gpu_active=False)
    ready = None if ready_at is None else max(0.0, (ready_at - scheduled_at).total_seconds())
    return GpuStartupWait(state=state, waited_seconds=waited, mounts_ready_seconds=ready)


def api_time(value: str) -> datetime:
    """Parse an API server timestamp such as ``2026-12-12T23:00:00Z``."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def pod_startup_wait(status: Mapping[str, Any], *, now: datetime) -> GpuStartupWait | None:
    """Measure the startup wait from the true conditions of a Pod status in API form.

    The COLMAP owner reads other Pods with this function, and the trainer reads its own Pod.

    Args:
        status: The ``status`` object of a Pod as the API server returns it.
        now: Current time on a clock comparable with the API server.

    Returns:
        The wait since ``PodScheduled`` became true, or ``None`` before scheduling.
    """
    true_at = {
        condition["type"]: api_time(condition["lastTransitionTime"])
        for condition in status.get("conditions") or []
        if condition.get("status") == "True" and condition.get("lastTransitionTime")
    }
    scheduled_at = true_at.get("PodScheduled")
    if scheduled_at is None:
        return None
    return gpu_startup_wait(
        scheduled_at=scheduled_at, now=now, ready_at=true_at.get("PodReadyToStartContainers")
    )


def gpu_compute_budget() -> dict[str, int]:
    """Allow queueing and productive GPU work without extending continuous idle limits.

    Returns:
        Separate scheduling, staging, solver and publication allowances with a 135-minute
        outer Job cap. The productive solve can exceed the 900-second idle limit.
    """
    return {
        "scheduling_seconds": 1800,
        "input_timeout_seconds": 900,
        "solver_timeout_seconds": 3600,
        "publication_seconds": 900,
        "cleanup_seconds": 300,
        "job_deadline_seconds": 8100,
        "gpu_idle_soft_seconds": 300,
        "gpu_idle_hard_seconds": 900,
    }


if __name__ == "__main__":
    import json

    print(json.dumps(container_cpu_budget(), sort_keys=True))

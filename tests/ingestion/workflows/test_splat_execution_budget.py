"""Keep outer Splat deadlines longer than native work and durable handoff."""

import pytest

from ingestion.workflows.splat_execution_budget import (
    incremental_mapping_budget,
    mapping_budget_within,
)


def test_short_registration_batch_keeps_time_for_finalization_and_handoff():
    """A short native interval must not shorten staging or finalization allowances."""
    budget = incremental_mapping_budget(registration_seconds=180)
    assert budget["mapper_timeout_seconds"] == 1980
    assert budget["job_deadline_seconds"] >= 180 + 1800 + 900 + 1800
    assert budget["job_deadline_seconds"] % 900 == 0


def test_slow_measured_io_expands_deadline_without_changing_native_work():
    """Measured staging and audit cost receives threefold headroom outside native work."""
    budget = incremental_mapping_budget(
        registration_seconds=300, observed_overhead_seconds=1200
    )
    assert budget["mapper_timeout_seconds"] == 2100
    assert budget["job_deadline_seconds"] >= 300 + 1800 + 3600 + 1800


def test_explicit_deadline_can_extend_but_cannot_truncate_a_phase():
    """Reject an explicit Job cap that leaves no time for the accepted native interval."""
    with pytest.raises(ValueError, match="at least"):
        incremental_mapping_budget(registration_seconds=1800, job_deadline_seconds=1800)
    assert (
        incremental_mapping_budget(job_deadline_seconds=14400)["job_deadline_seconds"] == 14400
    )


@pytest.mark.parametrize(
    "settings",
    [
        {"registration_seconds": 0},
        {"registration_seconds": True},
        {"finalization_seconds": 299},
        {"observed_overhead_seconds": -1},
        {"observed_overhead_seconds": float("nan")},
        {"observed_overhead_seconds": float("inf")},
        {"scheduling_seconds": -1},
        {"job_deadline_seconds": 2.5},
    ],
)
def test_invalid_budgets_fail_before_job_submission(settings):
    """Reject invalid durations rather than submitting an unsafe or unbounded Job."""
    with pytest.raises(ValueError):
        incremental_mapping_budget(**settings)


def test_the_eight_hour_mapping_deadline_holds_the_native_interval_and_the_handoff():
    """Fit registration, finalization and the handoff allowance in the 8-hour run deadline."""
    budget = mapping_budget_within(28800)
    assert budget["job_deadline_seconds"] == 28800
    assert budget["scheduling_seconds"] == 0
    assert budget["registration_seconds"] == 28800 - 1800 - 900
    assert budget["mapper_timeout_seconds"] == 28800 - 900
    assert budget == incremental_mapping_budget(
        registration_seconds=26100, scheduling_seconds=0, job_deadline_seconds=28800
    )


def test_slow_measured_io_shortens_the_interval_inside_a_fixed_deadline():
    """Give measured overhead its threefold allowance from the native interval."""
    budget = mapping_budget_within(28800, observed_overhead_seconds=1200)
    assert budget["staging_validation_publication_seconds"] == 3600
    assert budget["mapper_timeout_seconds"] == 28800 - 3600


@pytest.mark.parametrize("run_seconds", [2700, 1800, 2700.0, True])
def test_a_deadline_without_a_registration_interval_fails_before_job_submission(run_seconds):
    """Reject a run deadline that the finalization and handoff allowances fill."""
    with pytest.raises(ValueError):
        mapping_budget_within(run_seconds)


def test_cpu_budget_uses_container_affinity_instead_of_host_count(tmp_path, monkeypatch):
    """A pod with eight allowed CPUs must not derive 64 workers from the host count."""
    from ingestion.workflows.splat_execution_budget import container_cpu_budget

    monkeypatch.setattr("os.cpu_count", lambda: 64)
    monkeypatch.setattr("os.sched_getaffinity", lambda _: set(range(8)), raising=False)
    (tmp_path / "cpu.max").write_text("max 100000\n")
    result = container_cpu_budget(cgroup_root=tmp_path)
    assert result["host_logical_cpus"] == 64
    assert result["thread_budget"] == 8
    assert result["quota_cores"] is None


@pytest.mark.parametrize("quota,expected", [("200000 100000", 2), ("50000 100000", 1)])
def test_cpu_quota_restricts_a_wider_affinity(tmp_path, monkeypatch, quota, expected):
    """Quota is shared CPU time, so cap CPU-bound workers despite wider CPU visibility."""
    from ingestion.workflows.splat_execution_budget import container_cpu_budget

    monkeypatch.setattr("os.sched_getaffinity", lambda _: set(range(64)), raising=False)
    (tmp_path / "cpu.max").write_text(quota)
    assert container_cpu_budget(cgroup_root=tmp_path)["thread_budget"] == expected


@pytest.mark.parametrize("quota", ["nonsense", "0 100000", "100000 0", "-1 100000"])
def test_invalid_visible_cpu_quota_is_not_treated_as_unlimited(tmp_path, monkeypatch, quota):
    """Fail before work if a visible quota cannot establish a valid CPU budget."""
    from ingestion.workflows.splat_execution_budget import container_cpu_budget

    monkeypatch.setattr("os.sched_getaffinity", lambda _: set(range(8)), raising=False)
    (tmp_path / "cpu.max").write_text(quota)
    with pytest.raises(ValueError):
        container_cpu_budget(cgroup_root=tmp_path)


def test_gpu_idle_clock_does_not_restart_between_staging_and_native_solver():
    """A phase transition must not grant another idle interval to an allocated GPU."""
    from ingestion.workflows.splat_execution_budget import GpuIdleBudget

    watch = GpuIdleBudget(started_at=0)
    assert watch.observe(now=214, gpu_active=False) == "within_budget"
    assert watch.observe(now=300, gpu_active=False) == "soft_limit"
    assert watch.observe(now=899, gpu_active=False) == "soft_limit"
    assert watch.observe(now=900, gpu_active=False) == "hard_limit"


def test_actual_gpu_activity_resets_only_the_continuous_idle_clock():
    """Productive GPU computation can continue while later idle work remains bounded."""
    from ingestion.workflows.splat_execution_budget import GpuIdleBudget

    watch = GpuIdleBudget(started_at=10)
    assert watch.observe(now=5000, gpu_active=True) == "within_budget"
    assert watch.observe(now=5299, gpu_active=False) == "within_budget"
    assert watch.observe(now=5300, gpu_active=False) == "soft_limit"
    assert watch.observe(now=5900, gpu_active=False) == "hard_limit"


def test_gpu_idle_clock_keeps_each_long_idle_span_from_the_allocation_start():
    """A receipt shows when the GPU waited, including the open span at the end."""
    from ingestion.workflows.splat_execution_budget import GpuIdleBudget

    watch = GpuIdleBudget(started_at=100)
    watch.observe(now=190, gpu_active=True)
    watch.observe(now=200, gpu_active=True)
    watch.observe(now=230, gpu_active=False)
    watch.observe(now=290, gpu_active=True)
    watch.observe(now=300, gpu_active=False)
    assert watch.idle_spans(now=400) == [
        {"start_seconds": 0, "seconds": 90},
        {"start_seconds": 100, "seconds": 90},
        {"start_seconds": 190, "seconds": 110, "open": True},
    ]


def test_gpu_idle_clock_omits_short_gaps_between_trace_samples():
    """Gaps below one minute come from the two-second trace interval, not real waits."""
    from ingestion.workflows.splat_execution_budget import GpuIdleBudget

    watch = GpuIdleBudget(started_at=0)
    for second in range(2, 600, 2):
        watch.observe(now=second, gpu_active=True)
    assert watch.idle_spans(now=630) == []


def test_memory_budget_reads_the_container_limit_peak_and_page_cache(tmp_path):
    """The receipt separates anonymous memory from page cache in the cgroup figure."""
    from ingestion.workflows.splat_execution_budget import container_memory_budget

    (tmp_path / "memory.max").write_text("8589934592\n")
    (tmp_path / "memory.peak").write_text("5000\n")
    (tmp_path / "memory.stat").write_text("anon 3000\nfile 2000\nkernel 10\nmalformed\n")
    assert container_memory_budget(cgroup_root=tmp_path) == {
        "memory_max": "8589934592",
        "memory_max_bytes": 8589934592,
        "memory_peak_bytes": 5000,
        "anon_bytes": 3000,
        "file_bytes": 2000,
    }


def test_unlimited_or_unreadable_memory_reads_as_unknown(tmp_path):
    """A receipt records an absent limit or file as null and keeps the stage result."""
    from ingestion.workflows.splat_execution_budget import container_memory_budget

    (tmp_path / "memory.max").write_text("max\n")
    assert container_memory_budget(cgroup_root=tmp_path) == {
        "memory_max": "max",
        "memory_max_bytes": None,
        "memory_peak_bytes": None,
        "anon_bytes": None,
        "file_bytes": None,
    }
    assert container_memory_budget(cgroup_root=tmp_path / "absent")["memory_max"] is None


def test_stage_meter_reports_measured_cpu_parallelism_and_budgets(tmp_path, monkeypatch):
    """CPU seconds over wall seconds show how much of the CPU budget a stage used."""
    from ingestion.workflows import splat_execution_budget as budget

    affinity = {0, 1, 2, 3}
    monkeypatch.setattr(budget.os, "sched_getaffinity", lambda pid: affinity, raising=False)
    (tmp_path / "cpu.max").write_text("200000 100000\n")
    (tmp_path / "memory.max").write_text("max\n")
    wall = iter([10.0, 14.0])
    cpu = iter([1.0, 7.0])
    meter = budget.StageMeter(
        cgroup_root=tmp_path, wall_clock=lambda: next(wall), cpu_clock=lambda: next(cpu)
    )
    receipt = meter.receipt()
    assert receipt["cpu_seconds"] == 6.0
    assert receipt["measured_cpu_parallelism"] == 1.5
    assert receipt["cpu_budget"]["thread_budget"] == 2
    assert receipt["memory"]["memory_max"] == "max"
    assert set(receipt["peak_rss_kib"]) == {"self", "children"}


def test_stage_meter_keeps_the_receipt_when_the_cpu_budget_is_unreadable(tmp_path):
    """A host without a visible cgroup quota still gets measured CPU use."""
    from ingestion.workflows.splat_execution_budget import StageMeter

    receipt = StageMeter(cgroup_root=tmp_path / "absent").receipt()
    assert receipt["cpu_budget"] == {
        "error": "Cannot establish the visible container CPU budget"
    }
    assert receipt["cpu_seconds"] >= 0


def test_gpu_startup_clock_starts_when_the_pod_is_scheduled():
    """Image pulls and mounts count from scheduling, before the worker clock can start."""
    from datetime import datetime, timedelta, timezone

    from ingestion.workflows.splat_execution_budget import gpu_startup_wait

    scheduled = datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc)
    for waited, state in ((299, "within_budget"), (300, "soft_limit"), (900, "hard_limit")):
        wait = gpu_startup_wait(
            scheduled_at=scheduled, now=scheduled + timedelta(seconds=waited)
        )
        assert (wait.state, wait.waited_seconds, wait.mounts_ready_seconds) == (
            state,
            waited,
            None,
        )
    ready = gpu_startup_wait(
        scheduled_at=scheduled,
        now=scheduled + timedelta(seconds=600),
        ready_at=scheduled + timedelta(seconds=40),
    )
    assert ready.mounts_ready_seconds == 40
    # A clock behind the API server must not count a negative wait.
    early = gpu_startup_wait(scheduled_at=scheduled, now=scheduled - timedelta(seconds=5))
    assert (early.state, early.waited_seconds) == ("within_budget", 0.0)


def test_pod_startup_wait_reads_true_api_conditions():
    """Owners and workers read the same scheduling and mount times from a Pod status."""
    from datetime import datetime, timezone

    from ingestion.workflows.splat_execution_budget import pod_startup_wait

    def condition(kind, status, at):
        return {"type": kind, "status": status, "lastTransitionTime": f"2026-12-12T{at}Z"}

    now = datetime(2026, 12, 12, 23, 10, tzinfo=timezone.utc)
    status = {
        "conditions": [
            condition("PodScheduled", "True", "23:00:00"),
            condition("PodReadyToStartContainers", "True", "23:01:30"),
            condition("Ready", "False", "23:00:00"),
        ]
    }
    wait = pod_startup_wait(status, now=now)
    assert (wait.state, wait.waited_seconds, wait.mounts_ready_seconds) == (
        "soft_limit",
        600,
        90,
    )
    status["conditions"][1]["status"] = "False"
    assert pod_startup_wait(status, now=now).mounts_ready_seconds is None
    unscheduled = {"conditions": [condition("PodScheduled", "False", "23:00:00")]}
    assert pod_startup_wait(unscheduled, now=now) is None
    assert pod_startup_wait({}, now=now) is None


def test_gpu_outer_budget_covers_queue_input_solver_and_publication():
    """The outer cap must not cut off the accepted native compute interval."""
    from ingestion.workflows.splat_execution_budget import gpu_compute_budget

    budget = gpu_compute_budget()
    assert budget["input_timeout_seconds"] == 900
    assert budget["solver_timeout_seconds"] == 3600
    assert budget["job_deadline_seconds"] >= sum(
        budget[key]
        for key in (
            "scheduling_seconds",
            "input_timeout_seconds",
            "solver_timeout_seconds",
            "publication_seconds",
            "cleanup_seconds",
        )
    )

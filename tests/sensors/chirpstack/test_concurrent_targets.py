"""Coverage for shared concurrent ChirpStack target result collection."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.chirpstack.concurrent_targets import collect_target_results


def test_target_results_capture_operational_errors_and_sort_by_name() -> None:
    """Retain caller projections while normalizing completion-order output."""

    errors: list[tuple[str, str]] = []

    def operation(target: str) -> dict[str, object]:
        """Return one successful result or a handled target failure."""

        if target == "Broken":
            raise ValueError("unavailable")
        return {"name": target, "status": "complete"}

    def error_result(target: str, error: Exception) -> dict[str, object]:
        """Record and project a workflow-specific target failure."""

        errors.append((target, type(error).__name__))
        return {"name": target, "status": "error", "message": str(error)}

    assert collect_target_results(("Zulu", "Broken", "Alpha"), operation, error_result) == [
        {"name": "Alpha", "status": "complete"},
        {"name": "Broken", "status": "error", "message": "unavailable"},
        {"name": "Zulu", "status": "complete"},
    ]
    assert errors == [("Broken", "ValueError")]


def test_target_results_propagate_unhandled_failures() -> None:
    """Do not turn programming failures into operational result records."""

    def operation(_target: str) -> dict[str, object]:
        """Raise a failure outside the shared handled-error contract."""

        raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        collect_target_results(("Target",), operation, lambda _target, _error: {})


def test_fleet_orchestrators_use_the_shared_target_collector() -> None:
    """Prevent duplicated executor and future collection loops from returning."""

    root = Path(__file__).parents[3] / "sensors/chirpstack/milesight"
    for module_name in (
        "history/em500_local_history_resume.py",
        "reliability_rollout.py",
        "status/probe_em500_status.py",
        "history/verify_em500_local_history.py",
    ):
        source = (root / module_name).read_text(encoding="utf-8")
        assert "collect_target_results(" in source
        assert "ThreadPoolExecutor" not in source
        assert "as_completed" not in source

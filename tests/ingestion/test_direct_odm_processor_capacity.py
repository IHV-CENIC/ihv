"""Bound scheduled processor reservations while leaving verified entries ready."""

from types import SimpleNamespace
import pytest
from tests.support.direct_odm_batch_runner_test_support import BatchApiDouble
from ingestion.odm import direct_odm_batch_kubernetes as transport
from ingestion.odm.direct_odm_batch_transitions import advance_execution_state
from ingestion.odm.direct_odm_metadata_job import (
    ORIENTATION_PREFLIGHT_VERSION,
    odm_metadata_job_name,
)
from ingestion.odm.direct_odm_local_job import local_odm_job_name


def test_processor_capacity_defers_then_advances_without_changing_inputs() -> None:
    """A ready entry waits for a free processor slot, then submits with its entry unchanged."""
    entry = {
        "dataset_id": "capacity-control",
        "set_prefix": "IHV/SORTED/control",
        "asset_class": "drone_rgb_image",
        "file_count": 2,
        "total_size": 2048,
        "workspace_mode": "node_local",
    }
    execution = {
        "state": "odm_metadata_submitted",
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
    }
    api = BatchApiDouble()
    api.states[("ihv-cenic", odm_metadata_job_name(entry["dataset_id"]))] = "succeeded"
    rows = [
        {"metadata": {"name": "busy-" + str(i)}, "spec": {}, "status": {}} for i in range(3)
    ]
    api.list_namespaced_job = lambda **kwargs: {"items": rows}
    context = SimpleNamespace(batch_api=api, batch_id="capacity", submit=True)
    advance_execution_state(entry, execution, {}, {}, context=context)
    assert not api.created
    assert execution["state"] == "odm_metadata_submitted"
    assert execution["waiting_for_processor_capacity"] is True
    rows[0]["status"] = {"conditions": [{"type": "Complete", "status": "True"}]}
    advance_execution_state(entry, execution, {}, {}, context=context)
    assert len(api.created) == 1 and execution["state"] == "local_odm_submitted"
    assert "waiting_for_processor_capacity" not in execution
    assert entry["dataset_id"] == "capacity-control" and entry["file_count"] == 2


@pytest.mark.parametrize("model", [False, True])
def test_processor_reservations_count_pending_and_terminating_until_released(
    model: bool,
) -> None:
    """A processor Job reserves a slot until it ends or is suspended with no Pod ending."""

    def item(name, *, status=None, suspend=False):
        row = {
            "metadata": {"name": name},
            "spec": {"suspend": suspend},
            "status": status or {},
        }
        if not model:
            return row
        return SimpleNamespace(
            metadata=SimpleNamespace(name=name),
            spec=SimpleNamespace(suspend=suspend),
            status=SimpleNamespace(**row["status"]),
        )

    rows = [
        item("pending"),
        item("failed-pod", status={"failed": 1}),
        item("terminating", status={"terminating": 1}, suspend=True),
        item("paused", suspend=True),
        item("complete", status={"conditions": [{"type": "Complete", "status": "True"}]}),
        item("failed", status={"conditions": [{"type": "Failed", "status": "True"}]}),
    ]
    calls = []

    def listing(**kwargs):
        calls.append(kwargs)
        return {"items": rows} if not model else SimpleNamespace(items=rows)

    api = SimpleNamespace(list_namespaced_job=listing)
    assert transport.processor_reservations(api) == {
        "pending": True,
        "failed-pod": True,
        "terminating": True,
        "paused": False,
        "complete": False,
        "failed": False,
    }
    assert calls[0]["namespace"] == "ihv-cenic"
    assert (
        calls[0]["label_selector"]
        == "app.kubernetes.io/name=map-direct-odm-batch,ihv.cenic/stage=direct-odm"
    )


def test_processor_reservations_include_every_page_and_fail_closed_on_api_error() -> None:
    """Reservations read every page of processor Jobs and raise on an API error."""
    calls = []

    def listing(**kwargs):
        calls.append(kwargs)
        if kwargs.get("_continue") == "next":
            return {"items": [{"metadata": {"name": "second"}, "spec": {}, "status": {}}]}
        return {
            "items": [{"metadata": {"name": "first"}, "spec": {}, "status": {}}],
            "metadata": {"continue": "next"},
        }

    assert transport.processor_reservations(SimpleNamespace(list_namespaced_job=listing)) == {
        "first": True,
        "second": True,
    }
    assert calls[1]["_continue"] == "next"

    def denied(**kwargs):
        raise PermissionError("denied")

    with pytest.raises(PermissionError):
        transport.processor_reservations(SimpleNamespace(list_namespaced_job=denied))


def test_existing_processor_is_adopted_while_all_slots_are_reserved() -> None:
    """An interrupted journal write does not block adoption of its existing Job."""
    from tests.support.direct_odm_batch_runner_test_support import BatchApiError

    entry = {
        "dataset_id": "already-created",
        "set_prefix": "IHV/SORTED/control",
        "asset_class": "drone_rgb_image",
        "file_count": 2,
        "total_size": 2048,
        "workspace_mode": "node_local",
    }
    execution = {
        "state": "odm_metadata_submitted",
        "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
    }
    api = BatchApiDouble()
    api.states[("ihv-cenic", odm_metadata_job_name(entry["dataset_id"]))] = "succeeded"
    names = [local_odm_job_name(entry["dataset_id"]), "other-one", "other-two"]
    api.list_namespaced_job = lambda **_: {
        "items": [{"metadata": {"name": n}, "spec": {}, "status": {}} for n in names]
    }

    def conflict(**_):
        raise BatchApiError(409)

    api.create_namespaced_job = conflict
    advance_execution_state(
        entry,
        execution,
        {},
        {},
        context=SimpleNamespace(batch_api=api, batch_id="adopt", submit=True),
    )
    assert execution["state"] == "local_odm_submitted"
    assert execution["direct_odm_job_name"] == names[0]
    assert not api.created


def test_one_tick_cannot_submit_a_fourth_processor() -> None:
    """Newly submitted pending Jobs consume slots before another entry advances."""
    api = BatchApiDouble()
    context = SimpleNamespace(batch_api=api, batch_id="wave", submit=True)
    states = []
    for i in range(4):
        entry = {
            "dataset_id": "wave-" + str(i),
            "set_prefix": "IHV/SORTED/control",
            "asset_class": "drone_rgb_image",
            "file_count": 2,
            "total_size": 2048,
        }
        execution = {
            "state": "odm_metadata_submitted",
            "odm_metadata_orientation_version": ORIENTATION_PREFLIGHT_VERSION,
        }
        api.states[("ihv-cenic", odm_metadata_job_name(entry["dataset_id"]))] = "succeeded"
        advance_execution_state(entry, execution, {}, {}, context=context)
        states.append(execution["state"])
    assert len(api.created) == 3
    assert states == ["odm_submitted"] * 3 + ["odm_metadata_submitted"]

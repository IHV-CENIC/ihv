"""Contracts for Prometheus-to-SMTP alert selection and delivery."""

from __future__ import annotations

import json
from unittest.mock import Mock

import pytest

from k8s.failure_logging.k8s_failure_alert_state import resource_key
from k8s.monitoring import prometheus_alert_contract
from k8s.monitoring import prometheus_alert_email_bridge as bridge
from k8s.monitoring import prometheus_alert_routing as routing
from k8s.monitoring import prometheus_failure_capture as capture
from tests.support.prometheus_alert_test_support import firing_alert


class _FakeStore:
    """Hold alert state in memory and keep every write for later assertions.

    Attributes:
        state: Current alert state, replaced on each write.
        writes: Deep copy of each written state, in write order.
    """

    def __init__(self, state: dict[str, object] | None = None) -> None:
        """Store a deep copy of the starting state and start an empty write log."""
        self.state = json.loads(json.dumps(state or {"version": 1, "resources": {}}))
        self.writes: list[dict[str, object]] = []

    def load(self) -> dict[str, object]:
        """Return a deep copy of the current alert state."""
        return json.loads(json.dumps(self.state))

    def write(self, state: dict[str, object]) -> None:
        """Replace the state with a deep copy and record the write."""
        self.state = json.loads(json.dumps(state))
        self.writes.append(json.loads(json.dumps(state)))


def _routed(state: dict[str, object]) -> dict[str, object]:
    """Mark a state as already migrated to severity routing."""
    return {
        **state,
        routing.ROUTING_STATE_KEY: {"immediate_severity": routing.IMMEDIATE_SEVERITY},
    }


def test_bridge_namespace_list_preserves_blank_default_and_stable_deduplication(
    monkeypatch,
) -> None:
    """Keep the bridge's historical blank default while sharing list normalization."""

    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", "   ")
    assert bridge._namespaces() == bridge.DEFAULT_NAMESPACES

    monkeypatch.setenv(
        "PROMETHEUS_ALERT_NAMESPACES",
        " ihv-cenic, nrp-thingsboard,ihv-cenic ",
    )
    assert bridge._namespaces() == ("ihv-cenic", "nrp-thingsboard")


def test_bridge_selects_only_firing_owned_ihv_alert_series() -> None:
    """Select firing IHV alerts in owned namespaces only, and keep that rule off the bridge."""

    alerts = [
        firing_alert("IHVWorkloadMemoryWarning"),
        firing_alert("IHVWorkloadMemoryCritical", state="pending"),
        firing_alert("OtherTeamAlert"),
        firing_alert("IHVWrongNamespace", namespace="other"),
        firing_alert("IHVWrongTeam", team="other"),
    ]

    selected = prometheus_alert_contract.firing_alerts(
        alerts,
        namespaces=("nrp-thingsboard",),
        team="ihv",
    )

    assert list(selected) == [
        ("nrp-thingsboard", "IHVWorkloadMemoryWarning[pod=influxdb-standby-0]")
    ]
    assert (
        prometheus_alert_contract.alert_reason(next(iter(selected.values())))
        == "summary: description"
    )
    assert prometheus_alert_contract.__all__ == [
        "ALERT_RESOURCE_TYPE",
        "alert_reason",
        "alert_resource_name",
        "alert_series_key",
        "firing_alerts",
        "previous_firing_alerts",
    ]
    for moved_name in (
        "_alert_reason",
        "_alert_resource_name",
        "_firing_alerts",
        "_previous_firing_alerts",
        "_string_mapping",
    ):
        assert not hasattr(bridge, moved_name)


def test_bridge_sends_new_failure_and_resolved_recovery_through_shared_sender(
    monkeypatch,
) -> None:
    """Send one failure for a new alert and one recovery for an alert that stopped."""

    monkeypatch.setattr(
        bridge.prometheus_alert_query, "_scoped_rule_alerts", lambda settings: []
    )
    old_name = "IHVInfluxDBQueryErrorsWarning[service=primary]"
    current_alert = firing_alert(
        "IHVWorkloadMemoryCritical",
        pod="thingsboard-native-core-abc",
        severity="critical",
    )
    state = _routed(
        {
            "version": 1,
            "resources": {
                resource_key(
                    "nrp-thingsboard",
                    prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                    old_name,
                ): {
                    "namespace": "nrp-thingsboard",
                    "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                    "resource_name": old_name,
                    "status": "failing",
                },
                resource_key(
                    "nrp-thingsboard",
                    bridge.BRIDGE_RESOURCE_TYPE,
                    bridge.BRIDGE_RESOURCE_NAME,
                ): {
                    "namespace": "nrp-thingsboard",
                    "resource_type": bridge.BRIDGE_RESOURCE_TYPE,
                    "resource_name": bridge.BRIDGE_RESOURCE_NAME,
                    "status": "failing",
                },
            },
        }
    )
    calls: list[dict[str, object]] = []

    class FakeStore:
        """Return the prepared alert state without recording writes."""

        def load(self) -> dict[str, object]:
            """Return a deep copy of the current alert state."""

            return json.loads(json.dumps(state))

    monkeypatch.setattr(bridge, "_state_store", lambda: FakeStore())
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: [current_alert],
    )
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "1")

    assert bridge.run_bridge() == 0
    assert [(call["resource_type"], call["status"]) for call in calls] == [
        (bridge.BRIDGE_RESOURCE_TYPE, "ok"),
        (prometheus_alert_contract.ALERT_RESOURCE_TYPE, "failing"),
        (prometheus_alert_contract.ALERT_RESOURCE_TYPE, "ok"),
    ]
    assert calls[1]["resource_name"] == (
        "IHVWorkloadMemoryCritical[pod=thingsboard-native-core-abc]"
    )
    assert calls[2]["resource_name"] == old_name
    assert calls[1]["details"] == current_alert
    assert "details_file" not in calls[1]


def test_transition_dispatch_delegates_json_artifacts_to_the_shared_sender(
    monkeypatch,
) -> None:
    """Pass firing-record JSON to the sender without creating a bridge-owned file."""

    calls: list[tuple[object, object]] = []
    direct_calls: list[object] = []
    details = {"labels": {"alertname": "IHVWorkloadMemoryWarning"}}

    monkeypatch.setattr(
        bridge,
        "_send_transition_with_json_details",
        lambda transition, payload: calls.append((transition, payload)) or 7,
    )
    monkeypatch.setattr(
        bridge,
        "send_transition",
        lambda transition: direct_calls.append(transition) or 0,
    )

    assert (
        bridge._send_transition(
            namespace="ihv-cenic",
            resource_type=prometheus_alert_contract.ALERT_RESOURCE_TYPE,
            resource_name="IHVWorkloadMemoryWarning[pod=map-1]",
            status="failing",
            reason="memory pressure",
            details=details,
        )
        == 7
    )
    assert direct_calls == []
    assert len(calls) == 1
    transition, payload = calls[0]
    assert payload == details
    assert transition.namespace == "ihv-cenic"
    assert transition.state_owner_namespace == bridge.DEFAULT_NAMESPACE
    assert transition.state_owner_resource_type == "cronjob"
    assert transition.state_owner_resource_name == bridge.DEFAULT_STATE_OWNER_NAME


def test_bridge_requires_consecutive_missing_reads_before_recovery(monkeypatch) -> None:
    """Wait for the configured count of empty reads before the bridge sends a recovery."""

    monkeypatch.setattr(
        bridge.prometheus_alert_query, "_scoped_rule_alerts", lambda settings: []
    )
    resource_name = "IHVCronJobRunFailed[cronjob=archive-deadman]"
    state = _routed(
        {
            "version": 1,
            "resources": {
                resource_key(
                    "nrp-thingsboard",
                    prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                    resource_name,
                ): {
                    "namespace": "nrp-thingsboard",
                    "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                    "resource_name": resource_name,
                    "status": "failing",
                }
            },
        }
    )
    store = _FakeStore(state)
    calls: list[dict[str, str]] = []
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: [])
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert calls == []
    assert set(store.state["prometheus_alert_recovery_candidates"].values()) == {2}

    assert bridge.run_bridge() == 0
    assert [(call["resource_name"], call["status"]) for call in calls] == [
        (resource_name, "ok")
    ]
    assert "prometheus_alert_recovery_candidates" not in store.state


def test_bridge_cancels_pending_recovery_when_series_reappears(monkeypatch) -> None:
    """Reset the pending recovery count when the alert series comes back."""

    alert = firing_alert("IHVCronJobRunFailed", pod="archive-deadman", severity="critical")
    resource_name = prometheus_alert_contract.alert_resource_name(alert)
    state = _routed(
        {
            "version": 1,
            "resources": {
                resource_key(
                    "nrp-thingsboard",
                    prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                    resource_name,
                ): {
                    "namespace": "nrp-thingsboard",
                    "resource_type": prometheus_alert_contract.ALERT_RESOURCE_TYPE,
                    "resource_name": resource_name,
                    "status": "failing",
                }
            },
        }
    )
    store = _FakeStore(state)
    fetched: list[list[dict[str, object]]] = [[], [alert], []]
    calls: list[dict[str, str]] = []
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: fetched.pop(0))
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert calls == []
    assert set(store.state["prometheus_alert_recovery_candidates"].values()) == {1}


def test_bridge_records_api_outage_without_failing_each_scheduled_job(
    monkeypatch,
) -> None:
    """Report one outage after repeated query failures and keep every job exit code at zero."""

    calls: list[dict[str, str]] = []
    store = _FakeStore()
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: (_ for _ in ()).throw(OSError("temporary network failure")),
    )
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert [bridge.run_bridge() for _ in range(3)] == [0, 0, 0]
    assert len(calls) == 1
    assert calls[0]["resource_type"] == bridge.BRIDGE_RESOURCE_TYPE
    assert calls[0]["status"] == "failing"
    assert "3 consecutive scheduled checks" in calls[0]["reason"]
    assert store.state["prometheus_alert_fetch"] == {"consecutive_failures": 3}


def test_bridge_clears_transient_query_failure_without_outage_transition(
    monkeypatch,
) -> None:
    """Clear a single failed query without sending an outage message."""

    store = _FakeStore(
        {
            "version": 1,
            "resources": {},
            "prometheus_alert_fetch": {"consecutive_failures": 1},
        }
    )
    calls: list[dict[str, str]] = []
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: [])
    monkeypatch.setattr(
        bridge,
        "_send_transition",
        lambda **values: calls.append(values) or 0,
    )

    assert bridge.run_bridge() == 0
    assert "prometheus_alert_fetch" not in store.state
    assert calls == []


@pytest.mark.parametrize("query_outage", [False, True])
def test_bridge_archives_controller_events_outside_notification_state(
    monkeypatch, query_outage
):
    """Capture controller evidence even when no Prometheus alert can drive an email."""
    store = _FakeStore()
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", "ihv-cenic")
    monkeypatch.setenv("PROMETHEUS_ALERT_TEAM", "ihv")
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "3")
    query = (
        Mock(side_effect=OSError("Prometheus unavailable"))
        if query_outage
        else Mock(return_value=[])
    )
    monkeypatch.setattr(bridge, "_fetch_alerts", query)
    controller_events = {
        ("ihv-cenic", "event-a"): {"native_event": {"reason": "FailedCreate"}}
    }
    intake = Mock(return_value=controller_events)
    capture = Mock(return_value=(True, False))
    send = Mock()
    monkeypatch.setattr(bridge, "controller_failure_alerts", intake)
    monkeypatch.setattr(bridge, "capture_job_failure_alerts", capture)
    monkeypatch.setattr(bridge, "_send_transition", send)

    assert bridge.run_bridge() == 0
    intake.assert_called_once_with(cursor="")
    assert capture.call_args.args[0] == {}
    assert capture.call_args.kwargs["controller_events"] == controller_events
    send.assert_not_called()


def test_controller_intake_at_capacity_keeps_email_delivery(monkeypatch):
    """Defer the archive-only observation without blocking a firing alert transition."""
    store = _FakeStore()
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", "ihv-cenic,nrp-thingsboard")
    monkeypatch.setenv("PROMETHEUS_ALERT_TEAM", "ihv")
    monkeypatch.setenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", "1")
    monkeypatch.setattr(capture, "_CONTROLLER_STATE_BUDGET", 1)
    original = firing_alert("IHVFixtureAlert", severity="critical")
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: [original])
    candidate = {
        "labels": {
            "namespace": "ihv-cenic",
            "team": "ihv",
            "job_name": "colmap-sfm-staged",
            "alertname": "IHVBatchJobControllerRejection",
            "event_uid": "event-a",
        },
        "activeAt": "2026-11-26T14:50:00Z",
        "native_event": {},
    }
    intake = capture.ControllerEventPage(
        {prometheus_alert_contract.alert_series_key(candidate): candidate}, following="later"
    )
    monkeypatch.setattr(bridge, "controller_failure_alerts", Mock(return_value=intake))
    send = Mock()
    monkeypatch.setattr(bridge, "_send_transition", send)

    assert bridge.run_bridge() == 0
    send.assert_called_once()
    assert send.call_args.kwargs["details"] == original
    assert capture.controller_event_cursor(store.state) == "later"
    assert store.state[capture.STATE_KEY]["pending"] == {}


def test_bridge_propagates_api_outage_transition_failure(monkeypatch) -> None:
    """Return the sender's failure code when the outage message does not go out."""

    store = _FakeStore()
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "1")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(
        bridge,
        "_fetch_alerts",
        lambda: (_ for _ in ()).throw(OSError("temporary network failure")),
    )
    monkeypatch.setattr(bridge, "_send_transition", lambda **values: 1)

    assert bridge.run_bridge() == 1


def test_delivery_validation_uses_shared_sender_for_failure_and_recovery(
    monkeypatch,
) -> None:
    """Send the paired test failure and recovery through the shared sender."""

    calls: list[tuple[bridge.AlertTransition, bridge.AlertTransition]] = []
    monkeypatch.setattr(
        bridge,
        "_send_delivery_validation_pair",
        lambda failure, recovery: calls.append((failure, recovery)) or 0,
    )

    assert bridge.main(["--validate-delivery"]) == 0
    assert len(calls) == 1
    failure, recovery = calls[0]
    assert failure.status == "failing"
    assert recovery.status == "ok"
    assert failure.resource_name == "intentional-delivery-test"
    assert recovery.resource_name == failure.resource_name


@pytest.mark.parametrize("rule_state", ["firing", "pending", "unavailable"])
def test_bridge_does_not_recover_when_rule_still_reports_active(
    monkeypatch, rule_state
) -> None:
    """Do not send recovery after missing samples while the rule remains active."""
    alert = firing_alert("IHVPodMemoryUnderutilized", pod="map-postgis-0", severity="critical")
    name = prometheus_alert_contract.alert_resource_name(alert)
    store = _FakeStore(
        _routed(
            {
                "version": 1,
                "resources": {
                    resource_key("nrp-thingsboard", "prometheus-alert", name): {
                        "namespace": "nrp-thingsboard",
                        "resource_type": "prometheus-alert",
                        "resource_name": name,
                        "status": "failing",
                    },
                },
            }
        )
    )
    calls = []
    alert["state"] = rule_state

    def rules(settings):
        if rule_state == "unavailable":
            raise OSError("rule endpoint unavailable")
        return [alert]

    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "3")
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(bridge, "_fetch_alerts", lambda: [])
    monkeypatch.setattr(bridge, "_send_transition", lambda **values: calls.append(values) or 0)
    monkeypatch.setattr(bridge.prometheus_alert_query, "_scoped_rule_alerts", rules)
    for _ in range(6):
        assert bridge.run_bridge() == 0
    assert calls == []

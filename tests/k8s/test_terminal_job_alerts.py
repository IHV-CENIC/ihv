"""Keep one terminal failure acknowledged across scrape gaps and bridge restarts."""

from __future__ import annotations

import copy

import pytest

from k8s.failure_logging.k8s_failure_alert_state import record_status
from k8s.monitoring import prometheus_alert_email_bridge as bridge
from k8s.runtime.k8s_service_account import KubernetesApiError
from tests.k8s.test_prometheus_alert_email_bridge import _FakeStore
from tests.support.prometheus_alert_test_support import firing_alert


def _alert():
    return {
        "labels": {
            "namespace": "ihv-cenic",
            "team": "ihv",
            "alertname": "IHVBatchJobFailed",
            "job_name": "video-splat-terminal-test",
            "runbook": "ihv-monitoring",
        },
        "state": "firing",
        "activeAt": "2026-11-18T00:00:00Z",
    }


def _job(uid="uid-a", *, failed=True):
    return {
        "metadata": {
            "namespace": "ihv-cenic",
            "name": "video-splat-terminal-test",
            "uid": uid,
        },
        "status": {"conditions": [{"type": "Failed", "status": str(failed)}]},
    }


def _harness(monkeypatch):
    store, accepted = _FakeStore(), []
    current = {"alerts": [_alert()], "job": _job(), "smtp_error": False}
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", "ihv-cenic")
    monkeypatch.setenv("PROMETHEUS_ALERT_RECOVERY_CONFIRMATIONS", "1")
    monkeypatch.delenv("PROMETHEUS_ALERT_CAPTURE_JOB_FAILURES", raising=False)
    monkeypatch.setattr(bridge, "_state_store", lambda: store)
    monkeypatch.setattr(
        bridge.prometheus_alert_query,
        "fetch_firing_alerts",
        lambda **kwargs: copy.deepcopy(current["alerts"]),
    )
    monkeypatch.setattr(
        bridge.prometheus_alert_query, "_scoped_rule_alerts", lambda settings: []
    )

    def send(**values):
        if current["smtp_error"]:
            raise OSError("SMTP unavailable")
        accepted.append(values)
        state = store.load()
        record_status(
            state,
            namespace=values["namespace"],
            resource_type=values["resource_type"],
            resource_name=values["resource_name"],
            status=values["status"],
            exit_code="",
            reason=values["reason"],
        )
        store.write(state)
        return 0

    monkeypatch.setattr(bridge, "_send_transition", send)
    return store, current, accepted


def _native(monkeypatch, current):
    from k8s.monitoring import prometheus_terminal_job_alerts as terminal

    class Client:
        def request(self, path):
            assert path == "/apis/batch/v1/namespaces/ihv-cenic/jobs/video-splat-terminal-test"
            result = current["job"]
            if isinstance(result, Exception):
                raise result
            return copy.deepcopy(result)

    monkeypatch.setattr(
        terminal.KubernetesServiceAccountClient, "from_environment", lambda: Client()
    )


def test_terminal_uid_survives_empty_polls_and_notifies_replacement(monkeypatch):
    """Send once per UID across missing metrics, new activeAt values and restarts."""
    store, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    assert bridge.run_bridge() == 0
    current["alerts"] = []
    for _ in range(4):
        assert bridge.run_bridge() == 0
    # Reloading the shared store on every invocation models independent CronJob processes.
    current["alerts"] = [_alert()]
    current["alerts"][0]["activeAt"] = "2026-11-19T01:00:00Z"
    current["alerts"][0]["labels"]["prometheus_replica"] = "other-replica"
    assert bridge.run_bridge() == 0
    assert len(accepted) == 1
    assert "job_uid=uid-a" in accepted[0]["resource_name"]
    assert accepted[0]["status"] == "failing"
    assert len(store.state["resources"]) == 1
    current["job"] = _job("uid-b", failed=False)
    assert bridge.run_bridge() == 0
    assert len(accepted) == 1
    current["job"] = _job("uid-b")
    assert bridge.run_bridge() == 0
    assert len(accepted) == 2
    assert "job_uid=uid-b" in accepted[1]["resource_name"]
    assert all(r["status"] == "failing" for r in store.state["resources"].values())


@pytest.mark.parametrize(
    "job", [_job(failed=False), KubernetesApiError("GET", "/job", 404, "gone")]
)
def test_stale_metric_cannot_notify_a_running_or_missing_job(monkeypatch, job):
    """Require a native terminal failure before accepting the metric as a new event."""
    _, current, accepted = _harness(monkeypatch)
    current["job"] = job
    _native(monkeypatch, current)
    assert bridge.run_bridge() == 0
    assert not accepted


def test_failed_smtp_does_not_acknowledge_a_terminal_uid(monkeypatch):
    """Retry the same UID after failed delivery and retain its accepted acknowledgment."""
    _, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    current["smtp_error"] = True
    with pytest.raises(OSError, match="SMTP"):
        bridge.run_bridge()
    current["alerts"] = []
    current["smtp_error"] = False
    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    assert len(accepted) == 1


def test_available_replica_delivers_only_new_confirmed_terminal_failures(monkeypatch):
    """Keep outage and recovery state while accepting a native failure once."""
    fetch = bridge.prometheus_alert_query.fetch_firing_alerts
    store, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    monkeypatch.setattr(bridge.prometheus_alert_query, "fetch_firing_alerts", fetch)
    monkeypatch.setenv(
        "PROMETHEUS_ALERT_QUERY_URLS", "http://replica-0/query,http://replica-1/query"
    )
    monkeypatch.setenv(
        "PROMETHEUS_ALERT_RULES_URLS", "http://replica-0/rules,http://replica-1/rules"
    )
    monkeypatch.setenv("PROMETHEUS_ALERT_FETCH_ATTEMPTS", "1")
    monkeypatch.setenv("PROMETHEUS_ALERT_CONSECUTIVE_FAILURES", "10")
    store.state["prometheus_alert_recovery_candidates"] = {"existing-alert": 1}

    def response(settings):
        if "replica-0" in settings.query_url:
            raise OSError("replica unavailable")
        return [_alert(), firing_alert("IHVMemory", namespace="ihv-cenic")]

    monkeypatch.setattr(bridge.prometheus_alert_query, "_query_firing_alerts", response)
    current["job"] = _job(failed=False)
    assert bridge.run_bridge() == 0
    assert not accepted
    current["job"] = _job()
    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0

    assert [call["resource_name"] for call in accepted] == [
        "IHVBatchJobFailed[job_name=video-splat-terminal-test,job_uid=uid-a]"
    ]
    assert store.state["prometheus_alert_fetch"] == {"consecutive_failures": 3}
    assert store.state["prometheus_alert_recovery_candidates"] == {"existing-alert": 1}
    assert "prometheus_terminal_job_pending" not in store.state


def test_unavailable_query_retries_previously_confirmed_terminal_delivery(monkeypatch):
    """Drain a durable terminal failure while both upstream queries are unavailable."""
    store, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    current["smtp_error"] = True
    with pytest.raises(OSError, match="SMTP"):
        bridge.run_bridge()
    current["smtp_error"] = False

    def unavailable(**kwargs):
        raise OSError("all replicas unavailable")

    monkeypatch.setattr(
        bridge.prometheus_alert_query,
        "fetch_firing_alerts",
        unavailable,
    )

    assert bridge.run_bridge() == 0
    assert len(accepted) == 1
    assert "job_uid=uid-a" in accepted[0]["resource_name"]
    assert "prometheus_terminal_job_pending" not in store.state


@pytest.mark.parametrize("failure", [403, 500, "invalid_identity"])
def test_native_read_errors_preserve_prior_acknowledgments(monkeypatch, failure):
    """Treat denied, failed or mismatched native reads as unavailable observations."""
    store, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    assert bridge.run_bridge() == 0
    prior = copy.deepcopy(store.state["resources"])
    if isinstance(failure, int):
        current["job"] = KubernetesApiError("GET", "/job", failure, "unavailable")
    else:
        current["job"]["metadata"]["name"] = "different-job"
    assert bridge.run_bridge() == 0
    assert store.state["resources"] == prior
    assert len(accepted) == 1


def test_pending_incarnation_survives_replacement_before_delivery(monkeypatch):
    """Deliver the verified old UID and the new UID without conflating their events."""
    _, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    current["smtp_error"] = True
    with pytest.raises(OSError):
        bridge.run_bridge()
    current["job"] = _job("uid-b")
    current["smtp_error"] = False
    assert bridge.run_bridge() == 0
    assert {call["resource_name"] for call in accepted} == {
        "IHVBatchJobFailed[job_name=video-splat-terminal-test,job_uid=uid-a]",
        "IHVBatchJobFailed[job_name=video-splat-terminal-test,job_uid=uid-b]",
    }
    assert bridge.run_bridge() == 0
    assert len(accepted) == 2


def test_accepted_uid_is_not_resent_after_a_post_acceptance_crash(monkeypatch):
    """Recover an uncleared pending entry using the durable accepted acknowledgment."""
    _, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    send = bridge._send_transition

    def crash(**values):
        send(**values)
        raise RuntimeError("crash after acknowledgment")

    monkeypatch.setattr(bridge, "_send_transition", crash)
    with pytest.raises(RuntimeError, match="after acknowledgment"):
        bridge.run_bridge()
    monkeypatch.setattr(bridge, "_send_transition", send)
    current["alerts"] = []
    assert bridge.run_bridge() == 0
    assert len(accepted) == 1


def test_terminal_identity_uses_native_uid_instead_of_alert_label(monkeypatch):
    """Do not let a changing or spoofed transport label rearm a Job failure."""
    _, current, accepted = _harness(monkeypatch)
    _native(monkeypatch, current)
    for uid in ["spoof-a", "spoof-b"]:
        current["alerts"][0]["labels"]["job_uid"] = uid
        current["alerts"][0]["labels"]["runbook"] = uid
        current["alerts"][0]["labels"]["instance"] = uid
        assert bridge.run_bridge() == 0
    assert len(accepted) == 1
    assert "job_uid=uid-a" in accepted[0]["resource_name"]


def test_real_sender_persists_uid_only_after_smtp_acceptance(monkeypatch):
    """Exercise the shared sender, audit outbox and durable UID state across a gap."""
    from k8s.failure_logging import k8s_failure_alert_audit as audit
    from k8s.failure_logging import k8s_failure_alert_delivery as delivery
    from k8s.failure_logging import k8s_failure_alert_smtp as smtp
    from k8s.failure_logging import send_k8s_failure_alert as sender

    real_dispatch = bridge._send_transition
    store, current, _ = _harness(monkeypatch)
    _native(monkeypatch, current)
    monkeypatch.setattr(bridge, "_send_transition", real_dispatch)
    monkeypatch.setattr(
        sender, "_load_transition_state", lambda **kwargs: (store.load(), store)
    )
    monkeypatch.setattr(
        sender, "_persist_transition_state", lambda owner, state: owner.write(state)
    )
    monkeypatch.setattr(
        delivery, "persist_transition_state", lambda owner, state: owner.write(state)
    )
    monkeypatch.setattr(sender, "_notify_webhook", lambda *args, **kwargs: None)
    monkeypatch.setattr(sender, "_configured_audit_settings", lambda: object())
    monkeypatch.setattr(audit, "record_delivery", lambda *args: None)
    for name, value in {
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "25",
        "SMTP_SECURITY": "none",
        "SMTP_FROM": "sender@example.test",
        "ALERT_EMAIL_TO": "recipient@example.test",
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "1",
        "SEND_RECOVERY_ALERTS": "1",
    }.items():
        monkeypatch.setenv(name, value)
    messages = []

    def send(message, settings):
        if not messages:
            messages.append("rejected")
            raise OSError("SMTP unavailable")
        messages.append(message["Message-ID"])

    monkeypatch.setattr(smtp, "send_message", send)
    with pytest.raises(OSError, match="SMTP"):
        bridge.run_bridge()
    assert not store.state["resources"]
    current["alerts"] = []
    assert bridge.run_bridge() == 0
    assert bridge.run_bridge() == 0
    current["alerts"] = [_alert()]
    assert bridge.run_bridge() == 0
    assert len(messages) == 2
    assert len(store.state["resources"]) == 1

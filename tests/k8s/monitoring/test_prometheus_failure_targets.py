"""Verify which batch failures and Job-controller rejections the capture accepts."""

from unittest.mock import Mock

import pytest

from k8s.monitoring import prometheus_failure_targets as targets
from k8s.runtime.k8s_service_account import KubernetesApiError
from tests.support.prometheus_alert_test_support import (
    batch_failure_alert,
    controller_rejection_event,
)


def test_controller_rejections_keep_exact_event_identity():
    """Select only Splat Job controller failures and keep replacement identities separate."""
    first = controller_rejection_event()
    updated = {**first, "count": 2, "lastTimestamp": "2026-11-26T14:51:00Z"}
    second = controller_rejection_event("event-b", "job-b")
    client = Mock()
    client.request.return_value = {
        "items": [
            first,
            second,
            {**first, "reason": "SuccessfulCreate"},
            {**first, "reportingComponent": "other"},
            {**first, "involvedObject": {**first["involvedObject"], "name": "other"}},
        ]
    }
    found = targets.controller_failure_alerts(client).alerts
    assert len(found) == 2
    client.request.assert_called_once_with(
        "/api/v1/namespaces/ihv-cenic/events",
        query={"fieldSelector": "involvedObject.kind=Job,reason=FailedCreate", "limit": "64"},
        timeout=5,
    )
    client.request.return_value = {"items": [updated]}
    (identity,) = targets.controller_failure_alerts(client).alerts
    assert identity in found
    assert found[identity]["native_event"] == first


def test_controller_list_restarts_an_expired_page():
    """Restart once from a replacement native snapshot when a cursor expires."""
    client = Mock()
    client.request.side_effect = [
        KubernetesApiError("GET", "/events", 410, "expired"),
        {"items": [controller_rejection_event()]},
    ]
    page = targets.controller_failure_alerts(client, cursor="expired")
    assert page.cursor == "" and page.following == "" and len(page.alerts) == 1
    first, second = client.request.call_args_list
    assert first.kwargs["query"]["continue"] == "expired"
    assert "continue" not in second.kwargs["query"]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("namespace", "other"),
        ("team", "other"),
        ("job_name", "../../secrets"),
        ("job_name", "another-job"),
        ("alertname", "IHVWorkloadMemoryWarning"),
    ],
)
def test_capture_rejects_unowned_targets(key, value):
    """Do not let alert labels authorize arbitrary Kubernetes reads."""
    candidate = batch_failure_alert()
    candidate["labels"][key] = value
    assert targets.failure_target(candidate) is None

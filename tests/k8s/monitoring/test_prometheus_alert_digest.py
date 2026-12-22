"""Collect warning alert history into one digest every four hours."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
from typing import Any

import pytest

from k8s.alerting import audit
from k8s.alerting import smtp
from k8s.alerting import webhook
from k8s.monitoring import prometheus_alert_digest as digest
from k8s.monitoring import prometheus_alert_history
from k8s.monitoring import prometheus_alert_query as query
from k8s.monitoring.prometheus_alert_scope import AlertScope


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def _minutes(start: str, end: str) -> list[float]:
    """Return one sample time per minute from ``start`` through ``end`` (UTC)."""
    first, last = _utc(start), _utc(end)
    count = int((last - first).total_seconds() // 60) + 1
    return [(first + timedelta(minutes=index)).timestamp() for index in range(count)]


# 07:05 PST on December 3 closes the 03:00 to 07:00 PST digest window.
NOW = _utc("2026-12-03T15:05:00")
WINDOW = digest.DigestWindow(
    start=_utc("2026-12-03T11:00:00"), end=_utc("2026-12-03T15:00:00"), capped=False
)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-03T15:05:00", "2026-12-03T15:00:00"),
        ("2026-12-03T15:00:00", "2026-12-03T15:00:00"),
        ("2026-12-03T14:59:59", "2026-12-03T11:00:00"),
        ("2026-12-03T10:30:00", "2026-12-03T07:00:00"),
        ("2026-07-01T14:00:30", "2026-07-01T14:00:00"),
        ("2026-03-08T10:30:00", "2026-03-08T10:00:00"),
        ("2026-03-08T09:59:00", "2026-03-08T07:00:00"),
    ],
)
def test_slot_time_follows_pacific_digest_hours(now: str, expected: str) -> None:
    """Close each window at 03, 07, 11, 15, 19, or 23 o'clock Pacific, across DST."""
    assert digest.slot_time(_utc(now)) == _utc(expected)
    assert digest.DIGEST_HOURS == (3, 7, 11, 15, 19, 23)


def test_first_window_covers_one_slot() -> None:
    """Start the first digest at the previous slot when state has no record."""
    assert digest.digest_window({}, NOW) == WINDOW


def test_window_starts_where_the_last_digest_ended() -> None:
    """Cover a missed run from the last delivered digest."""
    state = {digest.STATE_KEY: {"covered_until": "2026-12-03T03:00:00+00:00"}}
    assert digest.digest_window(state, NOW) == digest.DigestWindow(
        start=_utc("2026-12-03T03:00:00"), end=WINDOW.end, capped=False
    )


def test_window_is_capped_at_24_hours() -> None:
    """Limit a long outage to the last 24 hours and say so."""
    state = {digest.STATE_KEY: {"covered_until": "2026-11-30T15:00:00+00:00"}}
    assert digest.digest_window(state, NOW) == digest.DigestWindow(
        start=_utc("2026-12-02T15:00:00"), end=WINDOW.end, capped=True
    )


def test_rerun_after_delivery_has_no_window() -> None:
    """Return no window when the current slot is already covered."""
    state = {digest.STATE_KEY: {"covered_until": WINDOW.end.isoformat()}}
    assert digest.digest_window(state, NOW + timedelta(minutes=50)) is None


def _history() -> list[tuple[dict[str, str], list[float]]]:
    """Return three warning series with gaps, a carried start, and a recovery."""
    return [
        (
            {
                "alertname": "IHVPodCPUUnderutilized",
                "namespace": "ihv-cenic",
                "pod": "map-postgis-0",
                "runbook": "ihv-monitoring",
                "severity": "warning",
                "team": "ihv",
            },
            _minutes("2026-12-03T11:01:00", "2026-12-03T11:30:00"),
        ),
        (
            {
                "alertname": "IHVCronJobRunFailed",
                "cronjob": "influxdb-watchdog",
                "namespace": "nrp-thingsboard",
                "runbook": "ihv-monitoring",
                "severity": "warning",
                "team": "ihv",
            },
            _minutes("2026-12-03T11:10:00", "2026-12-03T11:20:00")
            + _minutes("2026-12-03T14:00:00", "2026-12-03T15:00:00"),
        ),
        (
            {
                "alertname": "IHVWorkloadRestarted",
                "namespace": "nrp-thingsboard",
                "pod": "thingsboard-0",
                "severity": "warning",
                "team": "ihv",
            },
            _minutes("2026-12-03T12:00:00", "2026-12-03T12:05:00")
            + _minutes("2026-12-03T12:09:00", "2026-12-03T12:10:00"),
        ),
    ]


SUMMARIES = {
    "IHVCronJobRunFailed": "IHV CronJob run failed",
    "IHVWorkloadRestarted": "Workload restarted",
}


def test_history_summary_counts_windows_minutes_and_firing_state() -> None:
    """Split windows at gaps over five minutes and put still-firing series first."""
    rows = digest.summarize_history(_history(), window=WINDOW, summaries=SUMMARIES)

    assert [(row.alertname, row.still_firing) for row in rows] == [
        ("IHVCronJobRunFailed", True),
        ("IHVPodCPUUnderutilized", False),
        ("IHVWorkloadRestarted", False),
    ]
    failed, cpu, restarted = rows
    assert (failed.namespace, failed.target) == (
        "nrp-thingsboard",
        "cronjob=influxdb-watchdog",
    )
    assert (failed.windows, failed.firing_minutes) == (2, 72)
    assert failed.first_start == _utc("2026-12-03T11:09:00")
    assert failed.summary == "IHV CronJob run failed"
    assert cpu.started_before and cpu.summary == ""
    assert (cpu.windows, cpu.firing_minutes) == (1, 30)
    assert (restarted.windows, restarted.firing_minutes) == (1, 8)
    assert restarted.first_start == _utc("2026-12-03T11:59:00")
    assert restarted.last_end == _utc("2026-12-03T12:10:00")


def test_render_uses_pacific_times_and_counts_critical_alerts() -> None:
    """Keep one generic title, and put the window time and counts in the first line."""
    rows = digest.summarize_history(_history(), window=WINDOW, summaries=SUMMARIES)
    title, text = digest.render_digest(
        rows,
        window=WINDOW,
        critical_now={"IHVWorkloadEvicted": 1, "IHVCronJobLastSuccessStale": 2},
    )

    assert title == "Warning alert digest"
    lines = text.splitlines()
    assert lines[:4] == [
        "Alert digest 07:00 PST: 3 warning alerts",
        "Window: 2026-12-03 03:00 PST to 2026-12-03 07:00 PST",
        "Warning alert series: 3. Still firing: 1.",
        "Critical alerts firing now: 3 (IHVCronJobLastSuccessStale 2, IHVWorkloadEvicted 1).",
    ]
    assert "1. IHVCronJobRunFailed in nrp-thingsboard" in lines
    assert "   Target: cronjob=influxdb-watchdog" in lines
    assert "   Summary: IHV CronJob run failed" in lines
    assert "   First start: 2026-12-03 03:09 PST. Last end: still firing." in lines
    assert "   Firing windows: 2. Firing minutes: 72." in lines
    assert (
        "   First start: 2026-12-03 03:00 PST or earlier. Last end: 2026-12-03 03:30 PST."
        in (lines)
    )
    assert "   Target: pod=map-postgis-0" in lines
    assert "runbook" not in text and "severity" not in text
    assert "UTC" not in text


def test_render_reports_capped_window_and_unknown_critical_count() -> None:
    """Say when the window was capped and when the critical query failed."""
    rows = digest.summarize_history(_history()[:1], window=WINDOW, summaries={})
    title, text = digest.render_digest(
        rows, window=digest.DigestWindow(WINDOW.start, WINDOW.end, True), critical_now=None
    )
    assert (title, text.splitlines()[0]) == (
        "Warning alert digest",
        "Alert digest 07:00 PST: 1 warning alert",
    )
    assert "Critical alerts firing now: unknown. The query failed." in text
    assert "The window is capped at 24 hours. Earlier alerts are not included." in text


class _Receiver:
    """Accept webhook posts and keep each request."""

    status = 200

    def __init__(self) -> None:
        self.requests: list[Any] = []

    def open(self, request: Any, *, timeout: int) -> _Receiver:
        self.requests.append(request)
        return self

    def __enter__(self) -> _Receiver:
        return self

    def __exit__(self, *args: object) -> None:
        return None


@pytest.fixture
def live(monkeypatch, tmp_path: Path) -> dict[str, Any]:
    """Configure the digest like its CronJob, with fake Prometheus, SMTP, audit, and Slack."""
    environment = {
        "PROMETHEUS_ALERT_NAMESPACE": "nrp-thingsboard",
        "PROMETHEUS_ALERT_NAMESPACES": "nrp-thingsboard,ihv-cenic",
        "PROMETHEUS_ALERT_TEAM": "ihv",
        "PROMETHEUS_ALERT_QUERY_URL": "http://prometheus.test/api/v1/query",
        "PROMETHEUS_ALERT_RULES_URL": "http://prometheus.test/api/v1/rules",
        "PROMETHEUS_ALERT_FETCH_ATTEMPTS": "1",
        "PROMETHEUS_ALERT_RETRY_DELAY_SECONDS": "0",
        "FAILURE_ALERT_STATE_BACKEND": "file",
        "FAILURE_ALERT_STATE_FILE": str(tmp_path / "state.json"),
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "1",
        "FAILURE_ALERT_AUDIT_REQUIRED": "1",
        "FAILURE_ALERT_AUDIT_URL": "https://audit.example.test/events",
        "FAILURE_ALERT_AUDIT_TOKEN": "audit-token",
        "SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/test",
        "ALERT_EMAIL_SUBJECT_PREFIX": "[IHV Prometheus]",
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "587",
        "SMTP_SECURITY": "none",
        "SMTP_FROM": "alerts@example.test",
        "ALERT_EMAIL_TO": "ops@example.test",
        "POD_NAME": "ihv-prometheus-alert-digest-1",
    }
    for name in (
        "PROMETHEUS_ALERT_QUERY_URLS",
        "PROMETHEUS_ALERT_RULES_URLS",
        "PROMETHEUS_ALERT_DIGEST_QUERY",
        "FAILURE_ALERT_WEBHOOK_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    harness: dict[str, Any] = {
        "history": _history(),
        "requests": [],
        "messages": [],
        "audits": [],
        "smtp_error": None,
        "state_file": tmp_path / "state.json",
    }

    def prometheus(url: str, parameters, **_kwargs):
        values = dict(parameters)
        harness["requests"].append((url, values))
        if url.endswith("/query_range"):
            series = harness["history"]
            if 'severity="critical"' in values["query"]:
                critical = {
                    "alertname": "IHVWorkloadEvicted",
                    "namespace": "nrp-thingsboard",
                    "pod": "a",
                    "severity": "critical",
                    "team": "ihv",
                }
                series = [(critical, [float(values["end"])])]
            result = [
                {
                    "metric": {"__name__": "ALERTS", "alertstate": "firing", **labels},
                    "values": [[stamp, "1"] for stamp in stamps],
                }
                for labels, stamps in series
            ]
            return {"status": "success", "data": {"resultType": "matrix", "result": result}}
        if url.endswith("/rules"):
            rules = [
                {
                    "name": name,
                    "labels": {"severity": "warning"},
                    "annotations": {"summary": s},
                }
                for name, s in SUMMARIES.items()
            ]
            return {"status": "success", "data": {"groups": [{"rules": rules}]}}
        raise AssertionError(f"Unexpected Prometheus request: {url}")

    def send(message, settings):
        if harness["smtp_error"] is not None:
            raise harness["smtp_error"]
        harness["messages"].append(message)

    receiver = _Receiver()
    harness["slack"] = receiver.requests
    monkeypatch.setattr(query, "request_json", prometheus)
    monkeypatch.setattr(smtp, "send_message", send)
    monkeypatch.setattr(audit, "record_delivery", lambda _s, r: harness["audits"].append(r))
    monkeypatch.setattr(webhook.urllib.request, "build_opener", lambda *args: receiver)
    return harness


def _saved_state(live: dict[str, Any]) -> dict[str, Any]:
    return json.loads(live["state_file"].read_text(encoding="utf-8"))


def test_digest_sends_one_email_and_one_slack_post_then_skips_a_rerun(live) -> None:
    """Deliver the window once through the audited path and record the covered time."""
    assert digest.run_digest(NOW) == 0

    assert len(live["messages"]) == 1
    message = live["messages"][0]
    assert message["Subject"] == "[IHV Prometheus] Warning alert digest"
    body = message.get_content()
    assert body.startswith("Alert digest 07:00 PST: 3 warning alerts\n")
    assert "1. IHVCronJobRunFailed in nrp-thingsboard" in body
    assert "Critical alerts firing now: 1 (IHVWorkloadEvicted 1)." in body
    assert [record["notificationKind"] for record in live["audits"]] == ["digest", "digest"]
    assert [record["deliveryStatus"] for record in live["audits"]] == [
        "prepared",
        "smtp-accepted",
    ]
    assert len(live["slack"]) == 1
    slack = json.loads(live["slack"][0].data)
    assert slack["text"].startswith(
        "[IHV Prometheus] Warning alert digest\n\nAlert digest 07:00 PST: 3 warning alerts\n"
    )
    assert slack["mrkdwn"] is False
    assert _saved_state(live)[digest.STATE_KEY] == {
        "covered_until": "2026-12-03T15:00:00+00:00"
    }

    assert digest.run_digest(NOW + timedelta(minutes=30)) == 0
    assert len(live["messages"]) == 1
    assert len(live["slack"]) == 1


def test_scope_without_namespaces_fails_even_when_the_window_is_covered(
    live, monkeypatch
) -> None:
    """Fail a run that names no namespace before it reads or changes the digest state."""

    assert digest.run_digest(NOW) == 0
    saved = _saved_state(live)
    monkeypatch.setenv("PROMETHEUS_ALERT_NAMESPACES", " , ")

    with pytest.raises(ValueError, match="at least one namespace"):
        digest.run_digest(NOW + timedelta(minutes=30))
    assert _saved_state(live) == saved
    assert len(live["messages"]) == 1


def test_digest_queries_range_history_for_non_critical_ihv_alerts(live) -> None:
    """Read minute samples after the last covered time through the window end."""
    assert digest.run_digest(NOW) == 0

    url, parameters = next(r for r in live["requests"] if r[0].endswith("/query_range"))
    assert url == "http://prometheus.test/api/v1/query_range"
    assert parameters["start"] == str(int(WINDOW.start.timestamp()) + 60)
    assert parameters["end"] == str(int(WINDOW.end.timestamp()))
    assert parameters["step"] == "60"
    expression = parameters["query"]
    assert expression.startswith("max_over_time(ALERTS{") and expression.endswith("}[60s])")
    for matcher in (
        'alertstate="firing"',
        # The bridge escapes each namespace as a regular expression in a PromQL string.
        'namespace=~"(nrp\\\\-thingsboard|ihv\\\\-cenic)"',
        'team="ihv"',
        'alertname=~"IHV.+"',
        'cronjob!="ihv-prometheus-alert-email"',
        'severity!="critical"',
    ):
        assert matcher in expression
    # Near-deadline warnings send no immediate message, so the digest must list them.
    assert "IHVCronJobRunNearDeadline" not in expression
    assert not [u for u, _ in live["requests"] if u.endswith("/api/v1/query")]
    critical = [
        p
        for u, p in live["requests"]
        if u.endswith("/query_range") and 'severity="critical"' in p["query"]
    ]
    assert len(critical) == 1
    assert critical[0]["start"] == critical[0]["end"] == str(int(NOW.timestamp()))


def test_empty_window_sends_nothing_and_advances(live) -> None:
    """Advance the covered time without a message when no warning fired."""
    live["history"] = []
    assert digest.run_digest(NOW) == 0

    assert live["messages"] == [] and live["slack"] == [] and live["audits"] == []
    assert _saved_state(live)[digest.STATE_KEY] == {
        "covered_until": "2026-12-03T15:00:00+00:00"
    }


def test_missed_run_covers_the_time_since_the_last_digest(live) -> None:
    """Start the range query at the last covered time after a missed slot."""
    live["state_file"].write_text(
        json.dumps(
            {
                "version": 1,
                "resources": {},
                digest.STATE_KEY: {"covered_until": "2026-12-03T07:00:00+00:00"},
            }
        ),
        encoding="utf-8",
    )
    assert digest.run_digest(NOW) == 0

    _, parameters = next(r for r in live["requests"] if r[0].endswith("/query_range"))
    assert parameters["start"] == str(int(_utc("2026-12-03T07:01:00").timestamp()))
    body = live["messages"][0].get_content()
    assert "Window: 2026-12-02 23:00 PST to 2026-12-03 07:00 PST" in body


def test_quiet_probe_settings_send_nothing(live, monkeypatch) -> None:
    """Send no email, Slack post, or webhook post under the quiet probe settings."""
    for name, value in {
        "SLACK_WEBHOOK_URL": "",
        "FAILURE_ALERT_WEBHOOK_URL": "",
        "FAILURE_ALERT_NOTIFICATIONS_ENABLED": "0",
        "SEND_FAILURE_ALERTS": "0",
    }.items():
        monkeypatch.setenv(name, value)

    assert digest.run_digest(NOW) == 0

    assert live["messages"] == [] and live["slack"] == [] and live["audits"] == []


def test_smtp_failure_keeps_the_window_for_the_next_run(live) -> None:
    """Leave the covered time unchanged and post nothing to Slack when SMTP fails."""
    live["smtp_error"] = OSError("SMTP unavailable")
    with pytest.raises(OSError, match="SMTP unavailable"):
        digest.run_digest(NOW)
    assert live["slack"] == []
    assert _saved_state(live)[digest.STATE_KEY] == {
        "covered_until": "2026-12-03T11:00:00+00:00"
    }

    live["smtp_error"] = None
    assert digest.run_digest(NOW + timedelta(minutes=10)) == 0
    assert len(live["messages"]) == 1 and len(live["slack"]) == 1


def test_failed_first_run_keeps_its_window_for_the_next_run(live, monkeypatch) -> None:
    """Record the first window start before the history read, so a failed run loses no time."""

    def unavailable(url, parameters, **_kwargs):
        raise OSError("Prometheus unavailable")

    with monkeypatch.context() as patch:
        patch.setattr(query, "request_json", unavailable)
        with pytest.raises(OSError, match="Prometheus unavailable"):
            digest.run_digest(NOW)
    assert live["messages"] == [] and live["slack"] == []
    assert _saved_state(live)[digest.STATE_KEY] == {
        "covered_until": "2026-12-03T11:00:00+00:00"
    }

    assert digest.run_digest(NOW + timedelta(hours=4)) == 0
    _, parameters = next(r for r in live["requests"] if r[0].endswith("/query_range"))
    assert parameters["start"] == str(int(_utc("2026-12-03T11:01:00").timestamp()))
    body = live["messages"][0].get_content()
    assert "Window: 2026-12-03 03:00 PST to 2026-12-03 11:00 PST" in body


def test_replicas_merge_into_one_series(live, monkeypatch) -> None:
    """Join each replica's samples for one series before counting windows."""
    monkeypatch.setenv(
        "PROMETHEUS_ALERT_QUERY_URLS",
        "http://replica-0/api/v1/query,http://replica-1/api/v1/query",
    )
    monkeypatch.setenv(
        "PROMETHEUS_ALERT_RULES_URLS",
        "http://replica-0/api/v1/rules,http://replica-1/api/v1/rules",
    )
    labels = dict(_history()[2][0])
    first, second = (
        _minutes("2026-12-03T12:00:00", "2026-12-03T12:05:00"),
        _minutes("2026-12-03T12:09:00", "2026-12-03T12:10:00"),
    )

    def response(url, parameters, **_kwargs):
        if not url.endswith("/query_range"):
            return {
                "status": "success",
                "data": {"groups": [], "resultType": "vector", "result": []},
            }
        replica = "replica-0" if "replica-0" in url else "replica-1"
        stamps = first if replica == "replica-0" else second
        metric = {**labels, "alertstate": "firing", "prometheus_replica": replica}
        return {
            "status": "success",
            "data": {
                "resultType": "matrix",
                "result": [{"metric": metric, "values": [[s, "1"] for s in stamps]}],
            },
        }

    monkeypatch.setattr(query, "request_json", response)
    history = prometheus_alert_history.fetch_alert_history(
        "ALERTS",
        start=int(WINDOW.start.timestamp()),
        end=int(WINDOW.end.timestamp()),
        step_seconds=60,
        scope=AlertScope(),
    )
    assert history == [(labels, sorted(first + second))]

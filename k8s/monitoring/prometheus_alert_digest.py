#!/usr/bin/env python3
"""Send one digest of IHV warning alerts at fixed Pacific hours.

The bridge in :mod:`k8s.monitoring.prometheus_alert_email_bridge` sends immediate messages for
critical alerts only. This module covers every other IHV alert series. It runs at 03, 07, 11,
15, 19, and 23 o'clock America/Los_Angeles. Each run sends one email and one Slack post. They
list the warning series that fired since the last delivered digest.

Window rules:

* The window ends at the latest digest hour at or before the run time.
* The window starts where the last delivered digest ended, as the state records it. The first
  run starts at the previous digest hour. It records that start before it reads Prometheus, so
  a failed first run does not lose its window.
* A window longer than 24 hours is cut to the last 24 hours. The message says so.
* A window that the state already covers sends nothing. A rerun is therefore safe.

The state is written only with an accepted email, or with a skipped email under disabled
notifications. A failed Prometheus read or a failed email leaves the state unchanged, so the
next run sends the same window again. A window without warning alerts sends nothing, and the
state still moves forward.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import os
import sys
from typing import Any
from zoneinfo import ZoneInfo

from common.config.environment import comma_separated_env, text_env
from k8s.failure_logging.k8s_failure_alert_state_runtime import (
    load_transition_state,
    persist_transition_state,
)
from k8s.failure_logging.send_k8s_alert_digest import AlertDigest, send_digest
from k8s.monitoring import prometheus_alert_history, prometheus_alert_query
from k8s.monitoring.prometheus_alert_routing import IMMEDIATE_SEVERITY


DIGEST_TIMEZONE = "America/Los_Angeles"
DIGEST_HOURS = (3, 7, 11, 15, 19, 23)
STATE_KEY = "prometheus_alert_digest"
DEFAULT_NAMESPACE = "nrp-thingsboard"
DEFAULT_NAMESPACES = ("nrp-thingsboard",)
DEFAULT_TEAM = "ihv"
DEFAULT_STATE_OWNER_NAME = "ihv-prometheus-alert-digest"
DIGEST_RESOURCE_TYPE = "prometheus-alert-digest"
DIGEST_RESOURCE_NAME = "warning-alerts"
MAX_WINDOW = timedelta(hours=24)
STEP_SECONDS = 60
GAP_SECONDS = 300
_BRIDGE_CRONJOB = "ihv-prometheus-alert-email"
_ROW_EXCLUDED_LABELS = frozenset({"alertname", "namespace", "runbook", "severity", "team"})


@dataclass(frozen=True)
class DigestWindow:
    """Time span that one digest covers.

    Attributes:
        start: Exclusive start, in UTC.
        end: Inclusive end at a digest hour, in UTC.
        capped: Whether the start was moved forward to keep the 24-hour limit.
    """

    start: datetime
    end: datetime
    capped: bool


@dataclass(frozen=True)
class DigestRow:
    """Summary of one warning alert series in one window.

    Attributes:
        alertname: Prometheus alert name.
        namespace: Namespace label of the series.
        target: Other series labels as ``key=value`` pairs. Routing labels are not included.
        summary: Summary annotation of the rule, or an empty string.
        first_start: Earliest start that the samples show.
        last_end: Time of the last firing sample.
        started_before: Whether the series was already firing at the window start.
        still_firing: Whether the series was firing at the window end.
        windows: Count of firing periods. A pause longer than ``GAP_SECONDS`` starts a new one.
        firing_minutes: Count of one-minute samples in which the series fired.
    """

    alertname: str
    namespace: str
    target: str
    summary: str
    first_start: datetime
    last_end: datetime
    started_before: bool
    still_firing: bool
    windows: int
    firing_minutes: int


def _zone() -> ZoneInfo:
    """Return the time zone of the digest schedule."""

    return ZoneInfo(DIGEST_TIMEZONE)


def slot_time(now: datetime) -> datetime:
    """Return the latest digest hour at or before ``now``.

    Args:
        now: Time zone aware run time.

    Returns:
        The digest hour in UTC. Daylight saving changes do not touch the digest hours.
    """

    zone = _zone()
    local = now.astimezone(zone)
    for days_back in (0, 1):
        day = (local - timedelta(days=days_back)).date()
        for hour in reversed(DIGEST_HOURS):
            slot = datetime(day.year, day.month, day.day, hour, tzinfo=zone)
            if slot <= now:
                return slot.astimezone(UTC)
    raise AssertionError("A digest hour occurs on every day")


def _covered_until(state: Mapping[str, Any]) -> datetime | None:
    """Return the end of the last delivered digest, or ``None`` before the first one.

    Raises:
        ValueError: If the stored record is not a time zone aware ISO 8601 time.
    """

    record = state.get(STATE_KEY)
    if record is None:
        return None
    value = record.get("covered_until") if isinstance(record, dict) else None
    covered = datetime.fromisoformat(value) if isinstance(value, str) else None
    if covered is None or covered.tzinfo is None:
        raise ValueError("Alert digest state is invalid")
    return covered


def digest_window(state: Mapping[str, Any], now: datetime) -> DigestWindow | None:
    """Return the window that this run must cover, or ``None`` when no window is open.

    Args:
        state: Digest state document.
        now: Time zone aware run time.

    Returns:
        The window from the last delivered digest to the latest digest hour.
    """

    end = slot_time(now)
    start = _covered_until(state) or slot_time(end - timedelta(seconds=1))
    if start >= end:
        return None
    if end - start > MAX_WINDOW:
        return DigestWindow(start=end - MAX_WINDOW, end=end, capped=True)
    return DigestWindow(start=start, end=end, capped=False)


def digest_query(namespaces: Sequence[str], team: str) -> str:
    """Return the scoped ``ALERTS`` selector for every series that is not critical.

    The scope is the bridge scope with the opposite severity filter. Each series therefore
    goes either to an immediate message or to the digest.

    Args:
        namespaces: Alert namespaces that the digest covers.
        team: Required alert team label.

    Returns:
        The PromQL selector for non-critical firing alert series.
    """

    return prometheus_alert_query.scoped_alert_query(
        namespaces,
        team,
        excluded_cronjob=_BRIDGE_CRONJOB,
        extra_matchers=(f'severity!="{IMMEDIATE_SEVERITY}"',),
    )


def _as_utc(stamp: float) -> datetime:
    """Return one Unix time as a UTC datetime."""

    return datetime.fromtimestamp(stamp, UTC)


def summarize_history(
    history: Sequence[tuple[Mapping[str, str], Sequence[float]]],
    *,
    window: DigestWindow,
    summaries: Mapping[str, str],
) -> list[DigestRow]:
    """Summarize one-minute firing samples for each series.

    A sample at time ``t`` shows that the series fired in the minute before ``t``. The first
    start is therefore one step before the first sample. Series that still fire come first.

    Args:
        history: Series labels and sorted sample times from the range query.
        window: Window of the range query.
        summaries: Rule summary annotations by alert name.

    Returns:
        One row for each series with at least one sample in the window.
    """

    start, end = window.start.timestamp(), window.end.timestamp()
    rows: list[DigestRow] = []
    for labels, raw_stamps in history:
        stamps = sorted(stamp for stamp in raw_stamps if start < stamp <= end)
        if not stamps:
            continue
        pauses = sum(
            1
            for earlier, later in zip(stamps, stamps[1:])
            if later - earlier - STEP_SECONDS > GAP_SECONDS
        )
        alertname = labels.get("alertname", "unknown-alert")
        rows.append(
            DigestRow(
                alertname=alertname,
                namespace=labels.get("namespace", ""),
                target=", ".join(
                    f"{key}={value}"
                    for key, value in sorted(labels.items())
                    if key not in _ROW_EXCLUDED_LABELS
                ),
                summary=summaries.get(alertname, ""),
                first_start=_as_utc(stamps[0] - STEP_SECONDS),
                last_end=_as_utc(stamps[-1]),
                started_before=stamps[0] <= start + STEP_SECONDS,
                still_firing=stamps[-1] >= end,
                windows=pauses + 1,
                firing_minutes=len(stamps),
            )
        )
    return sorted(
        rows, key=lambda row: (not row.still_firing, row.alertname, row.namespace, row.target)
    )


def _local(moment: datetime) -> str:
    """Return one time as Pacific date, hour, minute, and zone name."""

    return moment.astimezone(_zone()).strftime("%Y-%m-%d %H:%M %Z")


def _critical_line(critical_now: Mapping[str, int] | None) -> str:
    """Return the line that counts critical alerts that fire at run time."""

    if critical_now is None:
        return "Critical alerts firing now: unknown. The query failed."
    total = sum(critical_now.values())
    if not total:
        return "Critical alerts firing now: 0."
    names = ", ".join(f"{name} {count}" for name, count in sorted(critical_now.items()))
    return f"Critical alerts firing now: {total} ({names})."


def render_digest(
    rows: Sequence[DigestRow],
    *,
    window: DigestWindow,
    critical_now: Mapping[str, int] | None,
) -> tuple[str, str]:
    """Write the digest title and plain text with Pacific times.

    Args:
        rows: Warning series summaries, in display order.
        window: Window that the digest covers.
        critical_now: Firing critical series counts by alert name, or ``None`` when the
            query failed.

    Returns:
        The title, without a subject prefix, and the message text.
    """

    count = len(rows)
    noun = "warning alert" if count == 1 else "warning alerts"
    title = f"Alert digest {window.end.astimezone(_zone()):%H:%M %Z}: {count} {noun}"
    still_firing = sum(1 for row in rows if row.still_firing)
    lines = [
        "IHV warning alert digest",
        f"Window: {_local(window.start)} to {_local(window.end)}",
        f"Warning alert series: {count}. Still firing: {still_firing}.",
        _critical_line(critical_now),
    ]
    if window.capped:
        lines.append("The window is capped at 24 hours. Earlier alerts are not included.")
    lines.append("Critical alerts get immediate messages. This digest does not repeat them.")
    for index, row in enumerate(rows, start=1):
        lines += ["", f"{index}. {row.alertname} in {row.namespace}"]
        if row.target:
            lines.append(f"   Target: {row.target}")
        if row.summary:
            lines.append(f"   Summary: {row.summary}")
        first = _local(row.first_start) + (" or earlier" if row.started_before else "")
        last = "still firing" if row.still_firing else _local(row.last_end)
        lines.append(f"   First start: {first}. Last end: {last}.")
        lines.append(
            f"   Firing windows: {row.windows}. Firing minutes: {row.firing_minutes}."
        )
    return title, "\n".join(lines)


def _namespaces() -> tuple[str, ...]:
    """Return the configured alert namespaces in order, without duplicates."""

    namespaces = comma_separated_env(
        "PROMETHEUS_ALERT_NAMESPACES",
        DEFAULT_NAMESPACES,
        blank_as_missing=True,
        deduplicate=True,
    )
    if not namespaces:
        raise ValueError("PROMETHEUS_ALERT_NAMESPACES must contain at least one namespace")
    return namespaces


def _rule_summaries(namespaces: Sequence[str], team: str) -> dict[str, str]:
    """Return rule summary annotations by alert name. A failed read gives no summaries."""

    try:
        rules = prometheus_alert_query.fetch_alert_rules(namespaces=namespaces, team=team)
    except Exception as exc:
        print(
            f"WARNING: Alert rule summaries unavailable: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return {}
    summaries: dict[str, str] = {}
    for rule in rules:
        annotations = rule.get("annotations")
        summary = annotations.get("summary") if isinstance(annotations, dict) else None
        if isinstance(rule.get("name"), str) and isinstance(summary, str):
            summaries.setdefault(rule["name"], summary)
    return summaries


def _critical_now(
    namespaces: Sequence[str], team: str, now: datetime
) -> dict[str, int] | None:
    """Count the critical series that fire at ``now`` by alert name, or ``None`` on error."""

    query = prometheus_alert_query.scoped_alert_query(
        namespaces,
        team,
        excluded_cronjob=_BRIDGE_CRONJOB,
        extra_matchers=(f'severity="{IMMEDIATE_SEVERITY}"',),
    )
    moment = int(now.timestamp())
    try:
        series = prometheus_alert_history.fetch_alert_history(
            query,
            start=moment,
            end=moment,
            step_seconds=STEP_SECONDS,
            namespaces=namespaces,
            team=team,
        )
    except Exception as exc:
        print(
            f"WARNING: Critical alert count unavailable: {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return None
    return dict(Counter(labels.get("alertname", "unknown-alert") for labels, s in series if s))


def run_digest(now: datetime | None = None) -> int:
    """Send the digest for the open window and record the covered time.

    Args:
        now: Optional run time. The current UTC time is used when omitted.

    Returns:
        Zero after a delivered, skipped, or empty digest.

    Raises:
        Exception: A Prometheus, audit, or SMTP error. The state is then unchanged.
    """

    now = now or datetime.now(UTC)
    namespace = text_env("PROMETHEUS_ALERT_NAMESPACE", DEFAULT_NAMESPACE)
    namespaces = _namespaces()
    team = text_env("PROMETHEUS_ALERT_TEAM", DEFAULT_TEAM)
    state, state_owner = load_transition_state(
        backend=os.environ.get("FAILURE_ALERT_STATE_BACKEND", "file"),
        namespace=namespace,
        resource_type="cronjob",
        resource_name=text_env(
            "PROMETHEUS_ALERT_DIGEST_STATE_OWNER", DEFAULT_STATE_OWNER_NAME
        ),
        explicit_file_path="",
    )
    window = digest_window(state, now)
    if window is None:
        print("The last alert digest already covers this window. Nothing to send.")
        return 0
    if _covered_until(state) is None:
        state[STATE_KEY] = {"covered_until": window.start.astimezone(UTC).isoformat()}
        persist_transition_state(state_owner, state)
    selector = text_env("PROMETHEUS_ALERT_DIGEST_QUERY") or digest_query(namespaces, team)
    history = prometheus_alert_history.fetch_alert_history(
        f"max_over_time({selector}[{STEP_SECONDS}s])",
        start=int(window.start.timestamp()) + STEP_SECONDS,
        end=int(window.end.timestamp()),
        step_seconds=STEP_SECONDS,
        namespaces=namespaces,
        team=team,
    )
    rows = summarize_history(
        history, window=window, summaries=_rule_summaries(namespaces, team)
    )

    def record(document: dict[str, Any]) -> None:
        document[STATE_KEY] = {"covered_until": window.end.astimezone(UTC).isoformat()}

    if not rows:
        record(state)
        persist_transition_state(state_owner, state)
        print(f"No warning alerts fired from {_local(window.start)} to {_local(window.end)}.")
        return 0
    title, text = render_digest(
        rows, window=window, critical_now=_critical_now(namespaces, team, now)
    )
    send_digest(
        AlertDigest(
            namespace=namespace,
            resource_type=DIGEST_RESOURCE_TYPE,
            resource_name=DIGEST_RESOURCE_NAME,
            title=title,
            text=text,
        ),
        state=state,
        state_owner=state_owner,
        record=record,
    )
    print(f"Alert digest covered {len(rows)} warning alert series.")
    return 0


def main() -> int:
    """Run one digest."""

    return run_digest()


__all__ = [
    "DIGEST_HOURS",
    "DIGEST_TIMEZONE",
    "STATE_KEY",
    "DigestRow",
    "DigestWindow",
    "digest_query",
    "digest_window",
    "render_digest",
    "run_digest",
    "slot_time",
    "summarize_history",
]


if __name__ == "__main__":
    raise SystemExit(main())

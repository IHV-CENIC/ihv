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

from common.config.environment import text_env
from k8s.alerting.state_runtime import load_transition_state
from k8s.alerting.send_digest import AlertDigest, send_digest
from k8s.monitoring import prometheus_alert_history, prometheus_alert_query
from k8s.monitoring.prometheus_alert_contract import IMMEDIATE_SEVERITY
from k8s.monitoring.prometheus_alert_scope import AlertScope


DIGEST_TIMEZONE = "America/Los_Angeles"
DIGEST_TITLE = "Alert Digest"
DIGEST_HOURS = (3, 7, 11, 15, 19, 23)
STATE_KEY = "prometheus_alert_digest"
DEFAULT_STATE_OWNER_NAME = "ihv-prometheus-alert-digest"
DIGEST_RESOURCE_TYPE = "prometheus-alert-digest"
DIGEST_RESOURCE_NAME = "warning-alerts"
MAX_WINDOW = timedelta(hours=24)
STEP_SECONDS = 60
GAP_SECONDS = 300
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
        target_labels: The labels of ``target`` as ``(key, value)`` pairs, sorted by key.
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
    target_labels: tuple[tuple[str, str], ...] = ()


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


def digest_query(scope: AlertScope) -> str:
    """Return the scoped ``ALERTS`` selector for every series that is not critical.

    The scope is the bridge scope with the opposite severity filter. Each series therefore
    goes either to an immediate message or to the digest.

    Args:
        scope: Alert namespaces and team that the digest covers.

    Returns:
        The PromQL selector for non-critical firing alert series.
    """

    return prometheus_alert_query.scoped_alert_query(
        scope, extra_matchers=(f'severity!="{IMMEDIATE_SEVERITY}"',)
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
        target_labels = tuple(
            (key, value)
            for key, value in sorted(labels.items())
            if key not in _ROW_EXCLUDED_LABELS
        )
        rows.append(
            DigestRow(
                alertname=alertname,
                namespace=labels.get("namespace", ""),
                target=", ".join(f"{key}={value}" for key, value in target_labels),
                summary=summaries.get(alertname, ""),
                first_start=_as_utc(stamps[0] - STEP_SECONDS),
                last_end=_as_utc(stamps[-1]),
                started_before=stamps[0] <= start + STEP_SECONDS,
                still_firing=stamps[-1] >= end,
                windows=pauses + 1,
                firing_minutes=len(stamps),
                target_labels=target_labels,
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

    The title is the same for each digest, so all digests stack in one email thread. The
    first text line gives the window end time and the series count.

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
    headline = f"Alert digest {window.end.astimezone(_zone()):%H:%M %Z}: {count} {noun}"
    still_firing = sum(1 for row in rows if row.still_firing)
    lines = [
        headline,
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
    return DIGEST_TITLE, "\n".join(lines)


SLACK_SECTION_CHARACTERS = 3000
SLACK_MAX_BLOCKS = 50


def _slack_escape(text: str) -> str:
    """Escape the three characters that Slack mrkdwn reads as markup."""

    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _slack_code(text: str) -> str:
    """Return text as Slack inline code. A backtick in it becomes a quote."""

    return f"`{_slack_escape(text).replace('`', "'")}`"


def _slack_time(moment: datetime, end: datetime) -> str:
    """Return a Pacific clock time, with the date when it is not the date of ``end``."""

    local = moment.astimezone(_zone())
    if local.date() == end.astimezone(_zone()).date():
        return f"{local:%H:%M}"
    return f"{local:%b} {local.day} {local:%H:%M}"


def _slack_row(row: DigestRow, end: datetime) -> str:
    """Return one bullet line: the target, the firing time, and the firing minutes."""

    labels = row.target_labels
    if len(labels) == 1:
        target = _slack_code(f"{row.namespace}/{labels[0][1]}")
    else:
        target = " ".join(
            [_slack_code(row.namespace)] + [_slack_code(f"{k}={v}") for k, v in labels]
        )
    start = ("before " if row.started_before else "") + _slack_time(row.first_start, end)
    if row.still_firing:
        when = f":red_circle: {target}  since {start}"
    else:
        when = f"{target}  {start} to {_slack_time(row.last_end, end)}"
    windows = f", {row.windows} windows" if row.windows > 1 else ""
    return f"• {when}  ({row.firing_minutes} min{windows})"


def _slack_window(window: DigestWindow) -> str:
    """Return the window as Pacific times, with the date once when both are on one day."""

    start = window.start.astimezone(_zone())
    end = window.end.astimezone(_zone())
    if start.date() == end.date():
        return f"{start:%b} {start.day} {start:%H:%M} to {end:%H:%M %Z}"
    return f"{start:%b} {start.day} {start:%H:%M} to {end:%b} {end.day} {end:%H:%M %Z}"


def _slack_critical(critical_now: Mapping[str, int] | None) -> str:
    """Return the count of critical alerts that fire at run time, for a context line."""

    if critical_now is None:
        return "Critical now: unknown, the query failed"
    total = sum(critical_now.values())
    if not total:
        return "Critical now: 0"
    names = ", ".join(f"{name} {count}" for name, count in sorted(critical_now.items()))
    return f":rotating_light: Critical now: *{total}* ({_slack_escape(names)})"


def render_slack_digest(
    rows: Sequence[DigestRow],
    *,
    window: DigestWindow,
    critical_now: Mapping[str, int] | None,
) -> tuple[dict[str, Any], ...]:
    """Write the digest as Slack Block Kit blocks, with the same facts as the email text.

    A header gives the window end time and the series count. A context line gives the window,
    the still-firing count, and the critical count. Below a divider, one section lists each
    alert type: its summary, its alert name, and one bullet line for each series. Types with
    a firing series come first, then the types with more series. A section that is longer
    than Slack allows continues in the next section. When the blocks are more than Slack
    allows, a last context line gives the count of types that only the email lists.

    Args:
        rows: Warning series summaries.
        window: Window that the digest covers.
        critical_now: Firing critical series counts by alert name, or ``None`` when the
            query failed.

    Returns:
        The blocks of one Slack post.
    """

    count = len(rows)
    noun = "warning alert" if count == 1 else "warning alerts"
    still_firing = sum(1 for row in rows if row.still_firing)
    headline = f"Alert Digest {window.end.astimezone(_zone()):%H:%M %Z}: {count} {noun}"
    context = [
        _slack_window(window),
        f"Still firing: *{still_firing}*",
        _slack_critical(critical_now),
    ]
    if window.capped:
        context.append("Capped at 24 hours")
    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": headline,
            },
        },
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": text} for text in context],
        },
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": "Critical alerts get immediate messages. "
                    "This digest does not repeat them.",
                }
            ],
        },
        {"type": "divider"},
    ]
    groups: dict[str, list[DigestRow]] = {}
    for row in rows:
        groups.setdefault(row.alertname, []).append(row)
    ordered = sorted(
        groups.values(),
        key=lambda group: (
            not any(row.still_firing for row in group),
            -len(group),
            group[0].alertname,
        ),
    )
    sections: list[dict[str, Any]] = []
    # For each section: the alert type that it ends, or "" when that type continues.
    last_of: list[str] = []
    for group in ordered:
        name = group[0].alertname
        summary = group[0].summary
        lines = [
            f"*{_slack_escape(summary)}*  ·  {len(group)}  ·  {_slack_code(name)}"
            if summary
            else f"*{_slack_escape(name)}*  ·  {len(group)}"
        ]
        lines += [
            _slack_row(row, window.end)
            for row in sorted(group, key=lambda row: (not row.still_firing, row.first_start))
        ]
        text = ""
        for line in lines:
            line = line[:SLACK_SECTION_CHARACTERS]
            if text and len(text) + 1 + len(line) > SLACK_SECTION_CHARACTERS:
                sections.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})
                last_of.append("")
                text = line
            else:
                text = f"{text}\n{line}" if text else line
        sections.append({"type": "section", "text": {"type": "mrkdwn", "text": text}})
        last_of.append(name)
    room = SLACK_MAX_BLOCKS - len(blocks)
    if len(sections) > room:
        missing = len(ordered) - sum(1 for name in last_of[: room - 1] if name)
        sections = sections[: room - 1] + [
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"{missing} more alert types are in the email.",
                    }
                ],
            }
        ]
    return tuple(blocks + sections)


def _rule_summaries(scope: AlertScope) -> dict[str, str]:
    """Return rule summary annotations by alert name. A failed read gives no summaries."""

    try:
        rules = prometheus_alert_query.fetch_alert_rules(scope=scope)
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


def _critical_now(scope: AlertScope, now: datetime) -> dict[str, int] | None:
    """Count the critical series that fire at ``now`` by alert name, or ``None`` on error."""

    query = prometheus_alert_query.scoped_alert_query(
        scope, extra_matchers=(f'severity="{IMMEDIATE_SEVERITY}"',)
    )
    moment = int(now.timestamp())
    try:
        series = prometheus_alert_history.fetch_alert_history(
            query,
            start=moment,
            end=moment,
            step_seconds=STEP_SECONDS,
            scope=scope,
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
        ValueError: If the alert scope names no namespace. The run reads no state.
        Exception: A Prometheus, audit, or SMTP error. The state is then unchanged.
    """

    now = now or datetime.now(UTC)
    scope = AlertScope.from_environment()
    scope.require_namespaces()
    state, state_owner = load_transition_state(
        backend=os.environ.get("FAILURE_ALERT_STATE_BACKEND", "file"),
        namespace=scope.namespace,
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
        state_owner.write(state)
    selector = text_env("PROMETHEUS_ALERT_DIGEST_QUERY") or digest_query(scope)
    history = prometheus_alert_history.fetch_alert_history(
        f"max_over_time({selector}[{STEP_SECONDS}s])",
        start=int(window.start.timestamp()) + STEP_SECONDS,
        end=int(window.end.timestamp()),
        step_seconds=STEP_SECONDS,
        scope=scope,
    )
    rows = summarize_history(history, window=window, summaries=_rule_summaries(scope))

    def record(document: dict[str, Any]) -> None:
        document[STATE_KEY] = {"covered_until": window.end.astimezone(UTC).isoformat()}

    if not rows:
        record(state)
        state_owner.write(state)
        print(f"No warning alerts fired from {_local(window.start)} to {_local(window.end)}.")
        return 0
    critical_now = _critical_now(scope, now)
    title, text = render_digest(rows, window=window, critical_now=critical_now)
    send_digest(
        AlertDigest(
            namespace=scope.namespace,
            resource_type=DIGEST_RESOURCE_TYPE,
            resource_name=DIGEST_RESOURCE_NAME,
            title=title,
            text=text,
            slack_blocks=render_slack_digest(rows, window=window, critical_now=critical_now),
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
    "DIGEST_TITLE",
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

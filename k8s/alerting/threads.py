"""Choose the email thread of each alert message from its severity and stored record.

A mail client such as Gmail puts messages in one conversation when they have the same subject
and reply headers that link them. These rules use that behavior:

* A critical alert opens a thread with a subject unique to its first message time, so two
  incidents never stack. The subject ends with that time in brackets, such as
  ``[Dec 22 14:18 PST]``. Its later messages reuse that subject and reply to the last message,
  also after a sender changes how it writes subjects.
* A warning alert, such as the warning digest, keeps one generic subject, and each message
  continues the same thread. When that generic subject changes, the next message opens a new
  thread with the new subject.
* A recovery always continues the thread of the failure it clears.
* A critical alert that fires again less than :data:`REOPEN_WINDOW` after it recovered
  continues the old thread. After that window, its next failure opens a new thread.

A Slack thread follows the same rules with the ``ts`` of its first post. This module holds
policy only. :mod:`k8s.alerting.delivery` reads and stores the email thread in the transition
state, and :mod:`k8s.alerting.notification` writes the subject and headers.
:mod:`k8s.alerting.webhook` keeps the Slack thread in the Slack channel state.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.alerting.state import STATUS_FAILING, STATUS_OK, THREAD_KEY


Severity = Literal["critical", "warning"]
SEVERITY_CRITICAL: Severity = "critical"
SEVERITY_WARNING: Severity = "warning"
REOPEN_WINDOW = timedelta(hours=24)
THREAD_TIMEZONE = "America/Los_Angeles"


@dataclass(frozen=True)
class EmailThread:
    """One email conversation: its subject and the messages it already holds.

    Attributes:
        subject: Exact subject of every message in the thread.
        root_message_id: Message-ID of the first message, empty for a thread not sent yet.
        last_message_id: Message-ID of the latest message, empty for a thread not sent yet.
    """

    subject: str
    root_message_id: str = ""
    last_message_id: str = ""

    def reply_headers(self) -> dict[str, str]:
        """Return the reply headers that link the next message to this thread.

        Returns:
            ``In-Reply-To`` and ``References`` for a thread with messages, else no headers.
        """

        if not self.last_message_id:
            return {}
        references = [self.root_message_id]
        if self.last_message_id != self.root_message_id:
            references.append(self.last_message_id)
        return {"In-Reply-To": self.last_message_id, "References": " ".join(references)}

    def after(self, message_id: str) -> EmailThread:
        """Return this thread after one more message.

        Args:
            message_id: Message-ID of the message just sent in the thread.

        Returns:
            The thread with ``message_id`` as its latest message, and as its root when new.
        """

        return EmailThread(
            subject=self.subject,
            root_message_id=self.root_message_id or message_id,
            last_message_id=message_id,
        )

    def to_record(self) -> dict[str, str]:
        """Return the compact form stored in a transition-state record.

        Returns:
            The subject and the first and last Message-ID, which :meth:`from_record` reads.
        """

        return {
            "subject": self.subject,
            "root": self.root_message_id,
            "last": self.last_message_id,
        }

    @classmethod
    def from_record(cls, value: object) -> EmailThread | None:
        """Read a stored thread, or return ``None`` when the value names no sent message.

        Args:
            value: The ``thread`` value of a transition-state record.

        Returns:
            The stored thread, or ``None`` for a missing or malformed value.
        """

        if not isinstance(value, Mapping):
            return None
        subject, root, last = (value.get(name) for name in ("subject", "root", "last"))
        if not all(isinstance(part, str) and part for part in (subject, root, last)):
            return None
        return cls(subject=str(subject), root_message_id=str(root), last_message_id=str(last))


def new_email_thread(
    base_subject: str, *, severity: Severity, opened_at: datetime
) -> EmailThread:
    """Return a thread with no messages and the subject that its severity selects.

    Args:
        base_subject: Subject prefix and alert label, without a status word.
        severity: ``critical`` for a unique subject, ``warning`` for the generic subject.
        opened_at: Aware time of the first message in the thread.

    Returns:
        A thread whose first message has no reply headers.
    """

    if severity == SEVERITY_WARNING:
        return EmailThread(subject=base_subject)
    return EmailThread(subject=f"{base_subject} [{local_time_label(opened_at)}]")


def local_time_label(moment: datetime) -> str:
    """Return a Pacific date and time, such as ``Dec 22 14:18 PST``, as subjects show it.

    Args:
        moment: Aware time.

    Returns:
        The month, day, clock time, and zone name in :data:`THREAD_TIMEZONE`, or in UTC when
        the image has no time zone data, so that the alert is still sent.
    """

    try:
        zone: tzinfo = ZoneInfo(THREAD_TIMEZONE)
    except ZoneInfoNotFoundError:
        zone = UTC
    local = moment.astimezone(zone)
    return f"{local:%b} {local.day} {local:%H:%M %Z}"


def _within_reopen_window(record: Mapping[str, Any], now: datetime) -> bool:
    """Return whether the record is failing, or recovered less than the reopen window ago."""

    if record.get("status") == STATUS_FAILING:
        return True
    if record.get("status") != STATUS_OK:
        return False
    try:
        since = parse_aware_rfc3339_utc(str(record.get("status_since", "")))
    except ValueError:
        return False
    return now - since <= REOPEN_WINDOW


def continues_thread(
    record: Mapping[str, Any], *, severity: Severity, kind: str, now: datetime
) -> bool:
    """Return whether the next message of an identity continues its stored thread.

    Args:
        record: Stored transition record of the identity, empty when there is none.
        severity: ``critical`` or ``warning``.
        kind: ``failure``, ``recovery``, or ``digest``.
        now: Aware current time, compared with the recorded recovery time.

    Returns:
        ``True`` for a recovery, a warning, or a critical failure within the reopen window.
    """

    return (
        kind == "recovery"
        or severity == SEVERITY_WARNING
        or _within_reopen_window(record, now)
    )


def slack_thread_ts(
    record: Mapping[str, Any], *, severity: Severity, kind: str, now: datetime
) -> str:
    """Return the ``ts`` of the Slack thread that the next post replies to.

    Args:
        record: Stored Slack channel record of the identity, empty when there is none.
        severity: ``critical`` or ``warning``.
        kind: ``failure``, ``recovery``, or ``digest``.
        now: Aware current time, compared with the recorded recovery time.

    Returns:
        The stored thread ``ts``, or an empty string when the post starts a new thread.
    """

    stored = record.get(THREAD_KEY)
    ts = stored.get("ts") if isinstance(stored, Mapping) else None
    if (
        isinstance(ts, str)
        and ts
        and continues_thread(record, severity=severity, kind=kind, now=now)
    ):
        return ts
    return ""


def plan_email_thread(
    record: Mapping[str, Any],
    *,
    base_subject: str,
    severity: Severity,
    kind: str,
    opened_at: datetime,
    now: datetime,
) -> EmailThread:
    """Select the thread of the next message for one alert identity.

    Args:
        record: Stored transition record of the identity, empty when there is none.
        base_subject: Subject prefix and alert label, without a status word.
        severity: ``critical`` or ``warning``.
        kind: ``failure``, ``recovery``, or ``digest``.
        opened_at: Aware time of the next message, used when it opens a thread. A recovery
            without a stored thread uses the recorded failure start when it can.
        now: Aware current time, compared with the recorded recovery time.

    Returns:
        The stored thread when the next message continues it, otherwise a new thread. A
        warning failure or digest continues its stored thread only while the thread has
        ``base_subject``.
    """

    stored = EmailThread.from_record(record.get(THREAD_KEY))
    if (
        stored is not None
        and continues_thread(record, severity=severity, kind=kind, now=now)
        and (
            kind == "recovery"
            or severity == SEVERITY_CRITICAL
            or stored.subject == base_subject
        )
    ):
        return stored
    if kind == "recovery" and record.get("status") == STATUS_FAILING:
        try:
            opened_at = parse_aware_rfc3339_utc(str(record.get("status_since", "")))
        except ValueError:
            pass
    return new_email_thread(base_subject, severity=severity, opened_at=opened_at)


__all__ = [
    "REOPEN_WINDOW",
    "SEVERITY_CRITICAL",
    "SEVERITY_WARNING",
    "THREAD_TIMEZONE",
    "EmailThread",
    "Severity",
    "continues_thread",
    "local_time_label",
    "new_email_thread",
    "plan_email_thread",
    "slack_thread_ts",
]

"""Keep each alert in one email conversation, with subjects chosen by severity."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfoNotFoundError

import pytest

from k8s.alerting.threads import (
    REOPEN_WINDOW,
    EmailThread,
    new_email_thread,
    plan_email_thread,
)


BASE = "[demo-ns] job/demo-job"
OPENED = datetime(2026, 7, 2, 12, 53, 57, tzinfo=UTC)
NOW = datetime(2026, 12, 22, 21, 0, tzinfo=UTC)
ROOT = "<root@ihv-cenic.org>"
LAST = "<last@ihv-cenic.org>"


def _record(status: str, since: datetime, thread: EmailThread | None = None) -> dict:
    record: dict = {"status": status, "status_since": since.isoformat()}
    if thread is not None:
        record["thread"] = thread.to_record()
    return record


STORED = EmailThread(
    subject=f"{BASE} [Jul 2 05:53 PDT]", root_message_id=ROOT, last_message_id=LAST
)


def test_a_critical_thread_subject_names_its_first_message_time_in_pacific_time() -> None:
    """Give each critical incident its own subject, so two incidents never stack."""

    thread = new_email_thread(BASE, severity="critical", opened_at=OPENED)

    assert thread.subject == f"{BASE} [Jul 2 05:53 PDT]"
    assert thread.reply_headers() == {}
    winter = new_email_thread(BASE, severity="critical", opened_at=NOW)
    assert winter.subject == f"{BASE} [Dec 22 13:00 PST]"


def test_a_subject_names_utc_time_when_the_image_has_no_time_zone_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send the alert from an image without tzdata, which raised before the alert went out."""

    def missing(key: str) -> None:
        raise ZoneInfoNotFoundError(f"No time zone found with key {key}")

    monkeypatch.setattr("k8s.alerting.threads.ZoneInfo", missing)

    thread = new_email_thread(BASE, severity="critical", opened_at=OPENED)

    assert thread.subject == f"{BASE} [Jul 2 12:53 UTC]"


def test_a_warning_thread_keeps_the_generic_subject() -> None:
    """Let lower-severity messages share one subject and stack in one conversation."""

    assert new_email_thread(BASE, severity="warning", opened_at=OPENED).subject == BASE


def test_a_continued_thread_replies_to_its_last_message_and_keeps_its_root() -> None:
    """Chain each message to the one before it, as a mail client reply does."""

    assert STORED.reply_headers() == {"In-Reply-To": LAST, "References": f"{ROOT} {LAST}"}
    first_reply = EmailThread(subject=BASE, root_message_id=ROOT, last_message_id=ROOT)
    assert first_reply.reply_headers() == {"In-Reply-To": ROOT, "References": ROOT}

    opened = new_email_thread(BASE, severity="critical", opened_at=OPENED).after("<a@x>")
    assert (opened.root_message_id, opened.last_message_id) == ("<a@x>", "<a@x>")
    replied = STORED.after("<b@x>")
    assert (replied.subject, replied.root_message_id, replied.last_message_id) == (
        STORED.subject,
        ROOT,
        "<b@x>",
    )
    assert EmailThread.from_record(replied.to_record()) == replied


@pytest.mark.parametrize(
    "value",
    [None, "text", {}, {"subject": "", "root": ROOT, "last": LAST}, {"subject": BASE}],
)
def test_a_malformed_stored_thread_is_ignored(value: object) -> None:
    """Open a new thread rather than reply to a record that names no message."""

    assert EmailThread.from_record(value) is None


def test_a_recovery_continues_the_thread_of_its_failure() -> None:
    """Send the all-clear message into the conversation of the failure it clears."""

    record = _record("failing", NOW - timedelta(days=9), STORED)

    for severity in ("critical", "warning"):
        thread = plan_email_thread(
            record,
            base_subject=BASE,
            severity=severity,
            kind="recovery",
            opened_at=NOW,
            now=NOW,
        )
        assert thread == STORED


def test_a_critical_alert_that_fires_again_soon_continues_its_thread() -> None:
    """Stack a flapping alert under its first subject while it keeps firing."""

    soon = _record("ok", NOW - REOPEN_WINDOW + timedelta(minutes=1), STORED)
    later = _record("ok", NOW - REOPEN_WINDOW - timedelta(minutes=1), STORED)

    assert (
        plan_email_thread(
            soon,
            base_subject=BASE,
            severity="critical",
            kind="failure",
            opened_at=NOW,
            now=NOW,
        )
        == STORED
    )
    fresh = plan_email_thread(
        later, base_subject=BASE, severity="critical", kind="failure", opened_at=NOW, now=NOW
    )
    assert fresh == EmailThread(subject=f"{BASE} [Dec 22 13:00 PST]")


def test_a_warning_alert_always_continues_its_thread() -> None:
    """Keep one conversation for a lower-severity identity, however old it is."""

    old = _record("ok", NOW - timedelta(days=60), EmailThread(BASE, ROOT, LAST))

    for kind in ("failure", "digest"):
        thread = plan_email_thread(
            old, base_subject=BASE, severity="warning", kind=kind, opened_at=NOW, now=NOW
        )
        assert thread == EmailThread(BASE, ROOT, LAST)


def test_a_warning_thread_with_another_subject_opens_a_new_thread() -> None:
    """Move a warning to the current generic subject after its prefix or format changes."""

    old = _record("ok", NOW, EmailThread("[IHV Prometheus] Warning alert digest", ROOT, LAST))

    thread = plan_email_thread(
        old, base_subject=BASE, severity="warning", kind="digest", opened_at=NOW, now=NOW
    )

    assert thread == EmailThread(subject=BASE)


def test_a_critical_thread_keeps_its_stored_subject_after_a_format_change() -> None:
    """Keep an open incident in its conversation after the subject format changes."""

    legacy = EmailThread("[demo-ns] job/demo-job since Jul 2 05:53 PDT", ROOT, LAST)

    for kind in ("failure", "recovery"):
        thread = plan_email_thread(
            _record("failing", OPENED, legacy),
            base_subject=BASE,
            severity="critical",
            kind=kind,
            opened_at=NOW,
            now=NOW,
        )
        assert thread == legacy


def test_a_record_without_a_thread_or_a_readable_time_opens_a_new_thread() -> None:
    """Start a conversation for a first alert or a record kept by an older sender."""

    for record in ({}, {"status": "ok"}, {"status": "ok", "status_since": "unknown"}):
        thread = plan_email_thread(
            {**record, "thread": STORED.to_record()} if record else record,
            base_subject=BASE,
            severity="critical",
            kind="failure",
            opened_at=OPENED,
            now=NOW,
        )
        assert thread == EmailThread(subject=f"{BASE} [Jul 2 05:53 PDT]")


def test_a_recovery_without_a_stored_thread_names_the_failure_start() -> None:
    """Name the incident start, not the recovery time, for a record kept by an older sender."""

    record = _record("failing", OPENED)

    thread = plan_email_thread(
        record, base_subject=BASE, severity="critical", kind="recovery", opened_at=NOW, now=NOW
    )

    assert thread == EmailThread(subject=f"{BASE} [Jul 2 05:53 PDT]")

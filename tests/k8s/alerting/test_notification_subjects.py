"""Write alert subjects as labels, then a readable title, then the incident time."""

from __future__ import annotations

from dataclasses import replace

from k8s.alerting.notification import AlertMessageContext, base_subject, build_message
from k8s.alerting.smtp import SmtpSettings


SMTP = SmtpSettings(
    host="smtp.example.test",
    port=587,
    security="starttls",
    from_address="alerts@example.test",
    to_address="team@example.test",
    username="",
    password="",
    timeout_seconds=10,
)
TITLE = "Prometheus Alert Validation - Intentional Delivery Test"


def _context(**overrides: str) -> AlertMessageContext:
    values = {
        "namespace": "nrp-thingsboard",
        "resource_type": "prometheus-alert-validation",
        "resource_name": "intentional-delivery-test",
        "status": "failing",
        "reason": "Intentional delivery test.",
        "exit_code": "",
        "details_file": "",
        "observed_at": "2026-12-22T22:18:19Z",
        "pod_name": "alert-thread-validation-abc12",
        "subject_prefix": "[IHV][Prometheus]",
        **overrides,
    }
    return AlertMessageContext(**values)  # type: ignore[arg-type]


def test_a_critical_subject_has_its_severity_labels_title_and_start_time() -> None:
    """Match the subject that we asked for, so Gmail lists each incident by name and time."""

    message = build_message(_context(), "failure", SMTP)

    assert message["Subject"] == f"[CRITICAL][IHV][Prometheus] {TITLE} [Dec 22 14:18 PST]"


def test_a_warning_digest_subject_has_its_severity_and_labels_and_no_time() -> None:
    """Keep one generic warning subject, so the digests stack in one conversation."""

    digest = replace(
        _context(
            resource_type="prometheus-alert-digest",
            resource_name="warning-digest",
            reason="Alert Digest",
            body="Alert digest 07:00 PST: 3 warning alerts",
        ),
        severity="warning",
    )

    assert base_subject(digest, "digest") == "[WARNING][IHV][Prometheus] Alert Digest"
    assert build_message(digest, "digest", SMTP)["Subject"] == (
        "[WARNING][IHV][Prometheus] Alert Digest"
    )


def test_a_prefix_without_brackets_still_follows_the_severity_label() -> None:
    """Keep a space after the severity label when a sender sets a plain prefix."""

    assert base_subject(_context(subject_prefix="IHV"), "failure") == f"[CRITICAL] IHV {TITLE}"
    assert base_subject(_context(subject_prefix=""), "failure") == f"[CRITICAL] {TITLE}"


def test_the_first_body_line_gives_the_status_first_and_the_target_stays_exact() -> None:
    """Show the status and exit code in words, and keep the exact name to search for."""

    failed = build_message(_context(exit_code="7"), "failure", SMTP).get_content()
    recovered = build_message(_context(status="ok"), "recovery", SMTP).get_content()

    assert failed.startswith(f"Failed with exit code 7: {TITLE}\n")
    assert (
        build_message(_context(), "failure", SMTP)
        .get_content()
        .startswith(f"Failed: {TITLE}\n")
    )
    assert recovered.startswith(f"Recovered: {TITLE}\n")
    assert "Target: prometheus-alert-validation/intentional-delivery-test\n" in recovered

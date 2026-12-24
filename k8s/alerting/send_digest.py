"""Deliver one alert digest through the audited email path, then Slack and webhooks.

A digest is not a status transition. Its owner decides which window the digest covers and
records that window through a callback. The callback runs before the email goes out, so the
record is persisted with the accepted email in one state write. A failed email leaves the
stored state unchanged, and the next run sends the same window again.

Delivery order:

1. Replay accepted audit records that still wait in the state outbox.
2. Write a prepared audit record, send the email, then persist the state.
3. Post the digest to the configured Slack and generic webhooks.

``FAILURE_ALERT_NOTIFICATIONS_ENABLED=0`` or missing SMTP settings skip only the email. The
window is still recorded. A blank webhook URL disables its channel. A failed webhook post is a
warning only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import os
import sys
from typing import Any

from k8s.alerting.delivery import deliver_alert as _deliver_alert
from k8s.alerting.notification import (
    AlertMessageContext as _AlertMessageContext,
)
from k8s.alerting.state import STATUS_OK, record_status
from k8s.alerting.state_runtime import (
    AlertStateStore as _AlertStateStore,
)
from k8s.alerting.threads import SEVERITY_WARNING
from k8s.alerting.webhook import (
    notify_digest_webhooks as _notify_digest_webhooks,
)
from k8s.alerting.send_failure_alert import (
    email_skip_reason as _email_skip_reason,
    observed_at as _observed_at,
    prepare_delivery_audit as _prepare_delivery_audit,
)


@dataclass(frozen=True)
class AlertDigest:
    """One digest message and the identity of its audit and state records.

    Attributes:
        namespace: Namespace of the digest owner. It is the default subject prefix.
        resource_type: Logical record type, such as ``prometheus-alert-digest``.
        resource_name: Logical record name, such as ``warning-alerts``.
        title: Subject text after the prefix. It is also the record reason. A digest is a
            warning message, so each digest of one identity continues one email thread. Keep
            the title the same for each digest, and put times and counts in ``text``.
        text: Complete plain message text.
        slack_blocks: Optional Slack Block Kit blocks with the same facts as ``text``. Without
            them, Slack gets ``text`` in plain text sections.
    """

    namespace: str
    resource_type: str
    resource_name: str
    title: str
    text: str
    slack_blocks: tuple[dict[str, Any], ...] = ()


def send_digest(
    digest: AlertDigest,
    *,
    state: dict[str, Any],
    state_owner: _AlertStateStore,
    record: Callable[[dict[str, Any]], None],
) -> None:
    """Email one digest through the audited path, then post it to the webhooks.

    Args:
        digest: Message text and record identity.
        state: Mutable state document of the digest owner.
        state_owner: File or annotation store that persists ``state``.
        record: Callback that writes the delivered window into ``state``.

    Raises:
        OSError: If SMTP delivery fails. The window is then not persisted.
        RuntimeError: If the audit transport rejects a record.
        ValueError: If the audit transport is missing while email is enabled.

    Side Effects:
        Sends at most one email, one Slack post, and one generic webhook post, and
        persists ``state``.
    """

    audit_settings = _prepare_delivery_audit(state, state_owner)
    skipped = _email_skip_reason()
    if skipped is None and audit_settings is None:
        raise ValueError(
            "FAILURE_ALERT_AUDIT_URL and FAILURE_ALERT_AUDIT_TOKEN are required "
            "before SMTP delivery"
        )
    context = _AlertMessageContext(
        namespace=digest.namespace,
        resource_type=digest.resource_type,
        resource_name=digest.resource_name,
        status=STATUS_OK,
        reason=digest.title,
        exit_code="",
        details_file="",
        observed_at=_observed_at(),
        pod_name=os.environ.get("POD_NAME", "unknown"),
        subject_prefix=os.environ.get(
            "ALERT_EMAIL_SUBJECT_PREFIX", f"[IHV][{digest.namespace}]"
        ),
        body=digest.text,
        severity=SEVERITY_WARNING,
        slack_blocks=digest.slack_blocks,
    )
    record(state)
    if skipped is not None or audit_settings is None:
        print(skipped, file=sys.stderr)
        record_status(
            state,
            namespace=digest.namespace,
            resource_type=digest.resource_type,
            resource_name=digest.resource_name,
            status=STATUS_OK,
            exit_code="",
            reason=digest.title,
        )
        state_owner.write(state)
    else:
        recipient = _deliver_alert(
            context,
            notification_kind="digest",
            audit_settings=audit_settings,
            state=state,
            state_owner=state_owner,
        )
        print(f"Alert digest sent to {recipient}.", file=sys.stderr)
    _notify_digest_webhooks(context, state=state, state_owner=state_owner)


__all__ = ["AlertDigest", "send_digest"]

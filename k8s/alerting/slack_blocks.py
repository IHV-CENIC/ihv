"""Lay out alert messages as Slack Block Kit blocks.

Each Slack post has blocks to show and a short ``text`` for notifications. A failure has a
header with the status and the alert title, and a context line with the severity, the time,
the target, and the Pod. The reason and the details follow. A recovery stays in the thread of
its failure, so it has one bold status line and a context line only.

A reason is plain text, so Slack shows it as it is and reads no mention or markup in it. Each
mrkdwn text escapes ``&``, ``<``, and ``>``. Times are Pacific, as in the email subjects. Each
block stays inside the Slack size limits.

Details come from a details file that holds a JSON object, such as a Prometheus alert or the
evidence of a monitor check. Each key gets one line. The ``summary`` and ``description``
annotations of a Prometheus alert are its reason, so the details leave them out. Slack gets no
captured log bodies: captured stderr stays in the email and in the failure bundle.
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from typing import Any

from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.alerting.notification import (
    AlertMessageContext,
    NotificationKind,
    alert_headline,
    base_subject,
    opened_at,
    read_details,
)
from k8s.alerting.threads import local_time_label


SECTION_CHARACTERS = 3000
HEADER_CHARACTERS = 150
MAX_BLOCKS = 50
_DETAIL_READ_CHARACTERS = 100_000
_DETAIL_ITEMS = 20
_VALUE_CHARACTERS = 300
_UNKNOWN_POD = "unknown"
_REASON_ANNOTATIONS = frozenset({"summary", "description"})
_SEPARATOR = "  ·  "


def escape(text: str) -> str:
    """Escape the three characters that Slack mrkdwn reads as markup."""

    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def code(text: str) -> str:
    """Return text as Slack inline code. A backtick in it becomes a quote."""

    return f"`{escape(text).replace('`', "'")}`"


def text_blocks(text: str) -> list[dict[str, Any]]:
    """Split plain text into Slack section blocks at line ends where possible.

    Args:
        text: Message text, such as a digest without its own blocks.

    Returns:
        Plain text sections of at most 3000 characters each, and at most 50 sections. The
        last section of a longer text says that the email has the full text.
    """

    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > SECTION_CHARACTERS:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:SECTION_CHARACTERS])
            line = line[SECTION_CHARACTERS:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > SECTION_CHARACTERS:
            chunks.append(current)
            candidate = line
        current = candidate
    if current or not chunks:
        chunks.append(current)
    if len(chunks) > MAX_BLOCKS:
        chunks = chunks[: MAX_BLOCKS - 1] + [
            "The message is too long for Slack. Read the email for the full text."
        ]
    return [
        {"type": "section", "text": {"type": "plain_text", "text": chunk, "emoji": False}}
        for chunk in chunks
    ]


def alert_text(context: AlertMessageContext, kind: NotificationKind) -> str:
    """Return the notification text of one alert post: the email subject and the status line.

    Args:
        context: Alert identity, severity, and subject labels.
        kind: Selected failure or recovery notification.

    Returns:
        Two lines, such as ``[CRITICAL][IHV][test] CronJob - Example`` and
        ``Failed: CronJob - Example``.
    """

    return f"{base_subject(context, kind)}\n{alert_headline(context, kind)}"


def alert_blocks(context: AlertMessageContext, kind: NotificationKind) -> list[dict[str, Any]]:
    """Return the Slack blocks of one failure or recovery post.

    Args:
        context: Alert identity, status, reason, details file, and observation time.
        kind: Selected failure or recovery notification.

    Returns:
        For a failure: a header, a context line, the reason, and the details, the last two
        when they have content. For a recovery: a status line and a context line.
    """

    headline = alert_headline(context, kind)
    when = local_time_label(opened_at(context))
    target = code(f"{context.namespace}/{context.resource_type}/{context.resource_name}")
    reason = context.reason.strip()
    if kind == "recovery":
        elements: list[dict[str, Any]] = [_mrkdwn(f"{when}{_SEPARATOR}{target}")]
        if reason:
            elements.append(_plain(reason))
        return [
            {"type": "section", "text": _mrkdwn(f"*{escape(_cut(headline, 2900))}*")},
            {"type": "context", "elements": elements},
        ]
    parts = [f"*{context.severity.capitalize()}*", when, target]
    pod = context.pod_name.strip()
    if pod and pod != _UNKNOWN_POD:
        parts.append(f"Pod {code(pod)}")
    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": _cut(headline, HEADER_CHARACTERS),
                "emoji": False,
            },
        },
        {"type": "context", "elements": [_mrkdwn(_SEPARATOR.join(parts))]},
    ]
    if reason:
        blocks.append({"type": "section", "text": _plain(reason)})
    details = _details(context.details_file)
    if details:
        blocks.append({"type": "section", "text": _mrkdwn(details)})
    return blocks


def _cut(text: str, limit: int) -> str:
    """Return text cut to ``limit`` characters, with an ellipsis when it was longer."""

    return text if len(text) <= limit else text[: limit - 1] + "…"


def _plain(text: str) -> dict[str, Any]:
    """Return a plain text object that Slack shows as it is."""

    return {"type": "plain_text", "text": _cut(text, SECTION_CHARACTERS), "emoji": False}


def _mrkdwn(text: str) -> dict[str, Any]:
    """Return a mrkdwn text object. The caller escapes the text."""

    return {"type": "mrkdwn", "text": _cut(text, SECTION_CHARACTERS)}


def _details(path_value: str) -> str:
    """Return the mrkdwn details section text, or an empty string when there are none."""

    content = read_details(path_value, characters=_DETAIL_READ_CHARACTERS)
    if not content:
        return ""
    try:
        parsed = json.loads(content)
    except ValueError:
        parsed = None
    if not isinstance(parsed, Mapping):
        return ""
    lines = [line for key, value in parsed.items() if (line := _detail_line(key, value))]
    return _join_lines(["*Details*", *lines]) if lines else ""


def _detail_line(key: str, value: object) -> str:
    """Return one details line: the key in bold, then its value or its items as code."""

    if isinstance(value, Mapping):
        items = [
            f"{name}={_scalar(item)}"
            for name, item in value.items()
            if _present(item) and not (key == "annotations" and name in _REASON_ANNOTATIONS)
        ]
    elif isinstance(value, list):
        items = [_scalar(item) for item in value if _present(item)]
    elif not _present(value):
        return ""
    elif isinstance(value, str) and (moment := _time_label(value)):
        return f"*{escape(key)}*  {moment}"
    else:
        items = [_scalar(value)]
    if not items:
        return ""
    chips = [code(_cut(item, _VALUE_CHARACTERS)) for item in items[:_DETAIL_ITEMS]]
    if len(items) > _DETAIL_ITEMS:
        chips.append(f"{len(items) - _DETAIL_ITEMS} more")
    return f"*{escape(key)}*  " + "  ".join(chips)


def _present(value: object) -> bool:
    """Return whether a details value has content to show."""

    return value is not None and value != "" and value != {} and value != []


def _scalar(value: object) -> str:
    """Return a string as it is, and any other JSON value as compact JSON."""

    return value if isinstance(value, str) else json.dumps(value, separators=(",", ":"))


def _time_label(value: str) -> str:
    """Return a Pacific time label for an RFC 3339 time, or an empty string for other text."""

    try:
        return local_time_label(parse_aware_rfc3339_utc(value))
    except ValueError:
        return ""


def _join_lines(lines: list[str]) -> str:
    """Join lines until the next one would pass the section limit, then end with ``…``."""

    text = lines[0]
    for line in lines[1:]:
        if len(text) + len(line) + 3 > SECTION_CHARACTERS:
            return f"{text}\n…"
        text = f"{text}\n{line}"
    return text


__all__ = [
    "HEADER_CHARACTERS",
    "MAX_BLOCKS",
    "SECTION_CHARACTERS",
    "alert_blocks",
    "alert_text",
    "code",
    "escape",
    "text_blocks",
]

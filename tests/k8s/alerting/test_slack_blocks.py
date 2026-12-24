"""Lay out failure and recovery alerts as Slack blocks that a reader can scan.

Each expected block comes from the layout contract in :mod:`k8s.alerting.slack_blocks`: a
failure has a header, a context line, the reason, and the JSON details. A recovery has one bold
status line and a context line. Captured stderr never goes to Slack.
"""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from typing import Any

import pytest

from k8s.alerting import slack_blocks
from k8s.alerting.notification import AlertMessageContext, NotificationKind


FAILURE = AlertMessageContext(
    namespace="test",
    resource_type="cronjob",
    resource_name="example",
    status="failing",
    reason="wrapped command failed",
    exit_code="2",
    details_file="",
    observed_at="2026-12-23T06:30:40Z",
    pod_name="example-abc",
    subject_prefix="[IHV][test]",
)
RECOVERY = replace(FAILURE, status="ok", reason="wrapped command succeeded", exit_code="")


def _mrkdwn(blocks: list[dict[str, Any]]) -> list[str]:
    """Return each mrkdwn text in the blocks, in order."""

    texts: list[str] = []
    for block in blocks:
        objects = [block.get("text") or {}, *block.get("elements", [])]
        texts += [item["text"] for item in objects if item.get("type") == "mrkdwn"]
    return texts


def test_a_failure_has_a_header_a_context_line_and_the_reason() -> None:
    """Show the status and title first, then severity, time, target, and Pod, then why."""

    assert slack_blocks.alert_blocks(FAILURE, "failure") == [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "Failed with exit code 2: CronJob - Example",
                "emoji": False,
            },
        },
        {
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": "*Critical*  ·  Dec 22 22:30 PST  ·  `test/cronjob/example`"
                    "  ·  Pod `example-abc`",
                }
            ],
        },
        {
            "type": "section",
            "text": {"type": "plain_text", "text": "wrapped command failed", "emoji": False},
        },
    ]


def test_the_notification_text_is_the_subject_and_the_headline() -> None:
    """Give Slack notifications the email subject and the status line, without the body."""

    assert slack_blocks.alert_text(FAILURE, "failure") == (
        "[CRITICAL][IHV][test] CronJob - Example\nFailed with exit code 2: CronJob - Example"
    )
    assert slack_blocks.alert_text(RECOVERY, "recovery") == (
        "[CRITICAL][IHV][test] CronJob - Example\nRecovered: CronJob - Example"
    )


def test_a_recovery_is_one_status_line_and_a_context_line() -> None:
    """Keep the thread reply short: the status, then the time, target, and reason."""

    assert slack_blocks.alert_blocks(RECOVERY, "recovery") == [
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": "*Recovered: CronJob - Example*"},
        },
        {
            "type": "context",
            "elements": [
                {"type": "mrkdwn", "text": "Dec 22 22:30 PST  ·  `test/cronjob/example`"},
                {"type": "plain_text", "text": "wrapped command succeeded", "emoji": False},
            ],
        },
    ]


def test_a_warning_without_a_pod_or_a_reason_shows_only_what_it_has() -> None:
    """Leave out the Pod when it is unknown and the reason block when it is blank."""

    context = replace(
        FAILURE, severity="warning", pod_name="unknown", reason=" ", exit_code=""
    )
    blocks = slack_blocks.alert_blocks(context, "failure")

    assert blocks[0]["text"]["text"] == "Failed: CronJob - Example"
    assert _mrkdwn(blocks) == ["*Warning*  ·  Dec 22 22:30 PST  ·  `test/cronjob/example`"]
    assert len(blocks) == 2


def test_free_text_cannot_mention_or_format() -> None:
    """Keep a reason in plain text, and escape mrkdwn markup in the target and title."""

    context = replace(FAILURE, reason="<@U123> & *bold*", resource_name="a<b>&c")
    blocks = slack_blocks.alert_blocks(context, "failure")

    assert blocks[2]["text"] == {
        "type": "plain_text",
        "text": "<@U123> & *bold*",
        "emoji": False,
    }
    assert "`test/cronjob/a&lt;b&gt;&amp;c`" in _mrkdwn(blocks)[0]
    assert all("<" not in text and ">" not in text for text in _mrkdwn(blocks))


def test_captured_stderr_stays_out_of_slack(tmp_path: Path) -> None:
    """Send no captured log body to Slack. The email and the failure bundle keep it."""

    for content in ("Traceback (most recent call last):\nsecret detail\n", '["a", "b"]'):
        details = tmp_path / "stderr.txt"
        details.write_text(content, encoding="utf-8")
        context = replace(FAILURE, details_file=str(details))
        blocks = slack_blocks.alert_blocks(context, "failure")
        assert len(blocks) == 3
        assert "secret detail" not in json.dumps(blocks)


def test_json_details_show_one_line_per_key(tmp_path: Path) -> None:
    """Show a Prometheus alert as keys and labels, without the annotations of its reason."""

    alert = {
        "activeAt": "2026-12-23T06:18:00.512Z",
        "annotations": {
            "description": "The run exited 1.",
            "runbook_url": "https://example.test/run<book>",
            "summary": "A CronJob run failed",
        },
        "labels": {"alertname": "IHVCronJobRunFailed", "severity": "critical"},
        "state": "firing",
        "value": "1e+00",
        "keepFiringSince": None,
        "tags": ["a", "b"],
    }
    details = tmp_path / "alert.json"
    details.write_text(json.dumps(alert, indent=2, sort_keys=True), encoding="utf-8")
    context = replace(
        FAILURE,
        details_file=str(details),
        reason="A CronJob run failed: The run exited 1.",
    )

    blocks = slack_blocks.alert_blocks(context, "failure")

    assert blocks[3]["text"]["text"] == "\n".join(
        [
            "*Details*",
            "*activeAt*  Dec 22 22:18 PST",
            "*annotations*  `runbook_url=https://example.test/run&lt;book&gt;`",
            "*labels*  `alertname=IHVCronJobRunFailed`  `severity=critical`",
            "*state*  `firing`",
            "*tags*  `a`  `b`",
            "*value*  `1e+00`",
        ]
    )


def test_a_missing_or_empty_details_file_adds_no_block(tmp_path: Path) -> None:
    """Show details only when the file has a JSON object with content."""

    empty = tmp_path / "empty.txt"
    empty.write_text("\n", encoding="utf-8")
    no_content = tmp_path / "no-content.json"
    no_content.write_text('{"labels": {}, "state": null}', encoding="utf-8")
    for path in (str(tmp_path / "absent.txt"), str(empty), str(no_content), ""):
        blocks = slack_blocks.alert_blocks(replace(FAILURE, details_file=path), "failure")
        assert len(blocks) == 3


def test_each_block_stays_inside_the_slack_limits(tmp_path: Path) -> None:
    """Cut a header at 150 characters and each section at 3000, so Slack accepts the post."""

    details = tmp_path / "alert.json"
    details.write_text(
        json.dumps({f"key{number}": "v" * 290 for number in range(30)}), encoding="utf-8"
    )
    context = replace(
        FAILURE,
        resource_name="x" * 200,
        reason="r" * 5000,
        details_file=str(details),
    )

    header, _, reason, details_block = slack_blocks.alert_blocks(context, "failure")

    assert len(header["text"]["text"]) == 150
    assert header["text"]["text"].endswith("…")
    assert len(reason["text"]["text"]) == 3000
    assert len(details_block["text"]["text"]) <= 3000
    assert details_block["text"]["text"].endswith("…")


@pytest.mark.parametrize("kind", ["failure", "recovery"])
def test_the_blocks_are_valid_json(kind: NotificationKind) -> None:
    """Give the Web API blocks that serialize without custom types."""

    context = FAILURE if kind == "failure" else RECOVERY
    assert json.loads(json.dumps(slack_blocks.alert_blocks(context, kind)))


def test_long_plain_text_splits_into_sections_at_line_ends() -> None:
    """Split a digest without Slack blocks into plain text sections of 3000 characters."""

    text = "\n".join(["a" * 2000, "b" * 2000, "c" * 7000])
    blocks = slack_blocks.text_blocks(text)

    chunks = [block["text"]["text"] for block in blocks]
    assert chunks == ["a" * 2000, "b" * 2000, "c" * 3000, "c" * 3000, "c" * 1000]
    assert {block["text"]["type"] for block in blocks} == {"plain_text"}

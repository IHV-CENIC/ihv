"""Tests for the cluster audit summary helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from scripts.dev import audit_cluster
from scripts.dev.audit_cluster_summary import AuditRow, render_section, summarize_item


def test_resource_order_uses_title_registry_order() -> None:
    """Keep supported cluster-audit kinds sourced from the title registry."""

    assert audit_cluster.RESOURCE_ORDER == tuple(audit_cluster.RESOURCE_TITLES)
    assert audit_cluster.RESOURCE_ORDER == (
        "pods",
        "jobs",
        "deployments",
        "cronjobs",
        "statefulsets",
    )


def test_summarize_item_marks_old_pod_resources() -> None:
    """Verify stale pod rows report the expected age and old-resource marker."""
    now = datetime(2026, 5, 29, 12, 0, tzinfo=timezone.utc)
    item = {
        "metadata": {
            "name": "hub-abc123",
            "creationTimestamp": "2026-05-25T12:00:00Z",
        },
        "status": {"phase": "Running"},
    }

    row = summarize_item("pods", item, now=now, threshold=timedelta(days=3))

    assert row.name == "hub-abc123"
    assert row.details == "Running"
    assert row.created_text == "2026-05-25 12:00Z"
    assert row.age_text == "4d 0h"
    assert row.is_stale is True


def test_summarize_item_includes_cronjob_schedule_and_last_run() -> None:
    """Verify cronjob detail text keeps the schedule, active state, and last run timestamp."""
    now = datetime(2026, 5, 29, 12, 0, tzinfo=timezone.utc)
    item = {
        "metadata": {
            "name": "ihv-s3-to-cephfs-nightly",
            "creationTimestamp": "2026-05-29T02:00:00Z",
        },
        "spec": {
            "schedule": "0 2 * * *",
            "suspend": False,
        },
        "status": {"lastScheduleTime": "2026-05-29T02:00:00Z"},
    }

    row = summarize_item("cronjobs", item, now=now, threshold=timedelta(days=3))

    assert row.is_stale is False
    assert row.age_text == "10h 0m"
    assert "0 2 * * *" in row.details
    assert "active" in row.details
    assert "last=2026-05-29 02:00Z" in row.details


def test_render_section_includes_old_marker_column() -> None:
    """Verify rendered audit sections include the OLD marker column for stale rows."""
    row = AuditRow(
        name="qdrant-0",
        details="Running",
        created_at=datetime(2026, 2, 13, 1, 16, tzinfo=timezone.utc),
        age_text="105d 6h",
        is_stale=True,
    )

    rendered = render_section("PODS", [row])

    assert "=== PODS ===" in rendered
    assert "OLD" in rendered
    assert "qdrant-0" in rendered
    assert "yes" in rendered

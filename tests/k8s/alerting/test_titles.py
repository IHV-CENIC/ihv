"""Give each alert a readable title for its email subject and its Slack post."""

from __future__ import annotations

import pytest

from k8s.alerting.titles import alert_title, readable_words


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("intentional-delivery-test", "Intentional Delivery Test"),
        ("ihv-mcp-restart", "IHV MCP Restart"),
        ("cronjob", "CronJob"),
        ("chirpstack-archive-watchdog", "ChirpStack Archive Watchdog"),
        ("s3-bucket-mirror-east", "S3 Bucket Mirror East"),
        ("walg-backup", "WAL-G Backup"),
        ("IHVCronJobRunFailed", "IHV CronJob Run Failed"),
        ("IHVGPUPodStartSlow", "IHV GPU Pod Start Slow"),
        ("IHVCephFSFreeSpaceLow", "IHV CephFS Free Space Low"),
        ("IHVThingsBoardLoRaWANStale", "IHV ThingsBoard LoRaWAN Stale"),
    ],
)
def test_readable_words_split_names_and_keep_the_case_of_known_words(
    text: str, expected: str
) -> None:
    """Split kebab-case and CamelCase names, and write acronyms and brands as people do."""

    assert readable_words(text) == expected


def test_the_title_joins_the_readable_type_and_name() -> None:
    """Show the kind of alert, then the alert, as in our requested subject."""

    assert (
        alert_title("prometheus-alert-validation", "intentional-delivery-test")
        == "Prometheus Alert Validation - Intentional Delivery Test"
    )
    assert alert_title("cronjob", "ihv-mcp-restart") == "CronJob - IHV MCP Restart"


def test_a_prometheus_series_keeps_its_label_values_exact_and_drops_uids() -> None:
    """Keep the exact names to search for, and leave out long IDs that only make it unique."""

    assert (
        alert_title("prometheus-alert", "IHVCronJobRunFailed[owner_name=ihv-mcp-restart]")
        == "Prometheus Alert - IHV CronJob Run Failed (ihv-mcp-restart)"
    )
    assert (
        alert_title(
            "prometheus-alert",
            "IHVBatchJobFailed[job_name=map-odm-b-north,job_uid=0f1e2d3c-4b5a]",
        )
        == "Prometheus Alert - IHV Batch Job Failed (map-odm-b-north)"
    )

"""Protect retention scope, S3 errors, and bundle-rate calculations."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import boto3
from botocore.stub import Stubber
import pytest

from k8s.failure_logging import failure_log_maintenance as maintenance


def test_retention_preserves_other_rules_and_is_idempotent() -> None:
    """Keep media policies unchanged while updating only the owned log rule."""
    other = {
        "ID": "media",
        "Status": "Enabled",
        "Filter": {"Prefix": "media/"},
        "Expiration": {"Days": 365},
    }
    source = [other]
    plan = maintenance.retention_configuration(source, prefix="_logs", days=90)
    assert source == [other]
    assert plan["Rules"][0] == other
    assert plan["Rules"][1]["Filter"] == {"Prefix": "_logs/"}
    assert maintenance.retention_configuration(plan["Rules"], prefix="_logs", days=90) == plan


@pytest.mark.parametrize(
    "prefix,days",
    [("", 90), ("media", 90), ("_logs-old", 90), ("_logs/../media", 90), ("_logs", 0)],
)
def test_retention_rejects_unsafe_scope(prefix: str, days: int) -> None:
    """Reject empty roots, media prefixes, traversal, and immediate expiration."""
    with pytest.raises(ValueError):
        maintenance.retention_configuration([], prefix=prefix, days=days)


def test_retention_rejects_owned_rule_scope_change() -> None:
    """Do not silently move an existing retention rule to another prefix."""
    plan = maintenance.retention_configuration([], prefix="_logs/one", days=90)
    with pytest.raises(ValueError, match="different scope"):
        maintenance.retention_configuration(plan["Rules"], prefix="_logs", days=90)


def test_metrics_deduplicate_artifacts_and_bound_the_window() -> None:
    """Count each capture once and omit old, future, and malformed timestamps."""
    now = datetime(2026, 9, 6, tzinfo=timezone.utc)
    keys = [
        "_logs/job/ns/name/20260905T000000Z/metadata.txt",
        "_logs/job/ns/name/20260905T000000Z/pods.txt",
        "_logs/job/ns/name/20260801T000000Z/metadata.txt",
        "_logs/job/ns/name/20261001T000000Z/metadata.txt",
        "_logs/job/ns/name/bad/metadata.txt",
        "_logs-other/job/ns/name/20260905T000000Z/metadata.txt",
    ]
    result = maintenance.bundle_metrics(
        ({"Key": key} for key in keys), prefix="_logs", now=now, window_days=7
    )
    assert result["captured_bundles_in_window"] == 1
    assert result["captured_bundles_per_day"] == 1 / 7
    assert result["retained_bundles"] == 3
    assert result["ignored_objects"] == 2
    assert result["daily_bundles"] == {"2026-09-05": 1}
    assert "&lt;script&gt;" in maintenance.render_report({"test": "<script>"})


def test_metrics_count_each_failed_pod_folder_of_a_retried_job() -> None:
    """The failed-Job sweeper adds a failed-Pod count to the creation time of a retried Job."""
    now = datetime(2026, 9, 6, tzinfo=timezone.utc)
    keys = [
        "_logs/job/ns/name/20260905T000000Z-failed-pods-1/metadata.txt",
        "_logs/job/ns/name/20260905T000000Z-failed-pods-2/metadata.txt",
        "_logs/job/ns/name/20260905T000000Z-failed-pods/metadata.txt",
        "_logs/job/ns/name/20260905T000000Z-other-1/metadata.txt",
    ]
    result = maintenance.bundle_metrics(
        ({"Key": key} for key in keys), prefix="_logs", now=now, window_days=7
    )
    assert result["daily_bundles"] == {"2026-09-05": 2}
    assert result["ignored_objects"] == 2


@pytest.mark.parametrize("apply", [False, True])
def test_command_previews_before_optional_apply(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, apply: bool
) -> None:
    """Use real SDK request validation for pagination, plan output, and optional writes."""
    client = boto3.client(
        "s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test"
    )
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("LOG_S3_BUCKET", "ihv-cenic")
    monkeypatch.setenv("LOG_S3_PREFIX", "_logs")
    monkeypatch.setattr(maintenance.boto3, "client", lambda *a, **kw: client)
    plan = maintenance.retention_configuration([], prefix="_logs", days=90)
    with Stubber(client) as stub:
        stub.add_client_error(
            "get_bucket_lifecycle_configuration",
            service_error_code="NoSuchLifecycleConfiguration",
            expected_params={"Bucket": "ihv-cenic"},
        )
        stub.add_response(
            "list_objects_v2",
            {"IsTruncated": True, "NextContinuationToken": "next", "Contents": []},
            {"Bucket": "ihv-cenic", "Prefix": "_logs/"},
        )
        stub.add_response(
            "list_objects_v2",
            {"IsTruncated": False, "Contents": []},
            {"Bucket": "ihv-cenic", "Prefix": "_logs/", "ContinuationToken": "next"},
        )
        if apply:
            stub.add_response(
                "put_bucket_lifecycle_configuration",
                {},
                {"Bucket": "ihv-cenic", "LifecycleConfiguration": plan},
            )
            stub.add_response(
                "get_bucket_lifecycle_configuration", plan, {"Bucket": "ihv-cenic"}
            )
        args = ["--retention-days", "90", "--output-dir", str(tmp_path)]
        assert maintenance.main(args + (["--apply-retention"] if apply else [])) == 0
        stub.assert_no_pending_responses()
    assert json.loads((tmp_path / "lifecycle-plan.json").read_text()) == plan
    assert (tmp_path / "index.html").exists()


def test_command_does_not_treat_access_denial_as_an_empty_policy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Stop before listing or mutation if the existing policy cannot be read."""
    from botocore.exceptions import ClientError

    client = boto3.client(
        "s3", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test"
    )
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("LOG_S3_BUCKET", "ihv-cenic")
    monkeypatch.setenv("LOG_S3_PREFIX", "_logs")
    monkeypatch.setattr(maintenance.boto3, "client", lambda *a, **kw: client)
    with Stubber(client) as stub:
        stub.add_client_error(
            "get_bucket_lifecycle_configuration",
            service_error_code="AccessDenied",
            expected_params={"Bucket": "ihv-cenic"},
        )
        with pytest.raises(ClientError, match="AccessDenied"):
            maintenance.main(
                ["--retention-days", "90", "--output-dir", str(tmp_path), "--apply-retention"]
            )
        stub.assert_no_pending_responses()
    assert not (tmp_path / "lifecycle-plan.json").exists()

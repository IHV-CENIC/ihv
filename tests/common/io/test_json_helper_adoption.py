"""Tests that every repository consumer stays on the shared JSON helper owners.

Each manifest below names the first-party modules that must keep one JSON
responsibility on ``common.io.json_helpers``. The tests read those files from the
working tree, so a renamed or deleted module fails here instead of silently
dropping out of coverage.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from importlib.util import find_spec
from pathlib import Path

from common.io.json_helpers import required_json_container, required_json_text

from common.io import json_helpers
from sensors.dashboard.thingsboard import (
    thingsboard_dashboard_payloads,
    thingsboard_template_payloads,
)
from sensors.influxdb.management import influxdb_api, rotate_operator_read_token
from sensors.purpleair import source as purpleair_source
from sensors.purpleair.atmos41 import comparison_series as atmos41_comparison_series
from sensors.purpleair.historical import source as historical_source
from sensors.thingsboard import thingsboard_transport

REPO_ROOT = Path(__file__).resolve().parents[3]


def repository_sources(relative_paths: Iterable[str]) -> Iterator[tuple[str, str]]:
    """Yield each manifest path with the current text of that repository file.

    Args:
        relative_paths: Repository-relative module paths from one adoption manifest.

    Yields:
        The relative path and the decoded source of that file, in manifest order.

    Raises:
        FileNotFoundError: If a manifest names a module that no longer exists.
    """

    for relative_path in relative_paths:
        yield relative_path, (REPO_ROOT / relative_path).read_text(encoding="utf-8")


REPOSITORY_TOLERANT_MAPPING_CONSUMERS = (
    "storage/scripts/mac_watchdog/watchdog_compose_checks.py",
    "ingestion/dagster/standalone/cluster_smoke_payloads.py",
    "ingestion/dagster/production/guidance.py",
    "ingestion/dagster/reports/media_report_previews.py",
    "ingestion/dagster/sorted/registration_preview.py",
    "ingestion/dagster/standalone/validation_preview.py",
    "ingestion/contracts/filename_metadata.py",
    "ingestion/review/actions/split_sets.py",
    "ingestion/review/table/rows.py",
    "ingestion/intake/single_block_source_grouping.py",
    "ingestion/intake/single_block_source_grouping_policy.py",
    "ingestion/sorting/sorted_combination_lineage.py",
    "ingestion/sorting/sorted_media_set_relations.py",
    "ingestion/sorting/mismatch/report.py",
    "ingestion/sorting/metadata_report/merge.py",
    "ingestion/sorting/set_validation/duplicate_lineage.py",
    "ingestion/sorting/sorted_split_candidate_plan.py",
    "ingestion/contracts/sorting_candidates.py",
    "ingestion/spatial/capture/set_relations.py",
    "ingestion/intake/split_candidates/evidence.py",
    "ingestion/intake/split_candidates/routes.py",
    "ingestion/intake/split_candidates/report.py",
    "ingestion/sensors/event_records.py",
)

MAP_OBJECT_REPORT_READERS = (
    "ingestion/intake/asset_organizer.py",
    "ingestion/commands/cli_derivative_commands.py",
    "ingestion/storage/report_artifacts.py",
    "ingestion/dagster/standalone/cluster_smoke.py",
    "ingestion/dagster/reports/outputs.py",
    "ingestion/workflows/derivative_planning.py",
    "ingestion/media/i360_stitch_runner.py",
    "ingestion/workflows/pipeline.py",
    "ingestion/intake/unsorted/processed_sources.py",
    "ingestion/workflows/publish_service.py",
    "ingestion/review/actions/alignment.py",
    "ingestion/review/actions/workflow.py",
    "ingestion/review/table/artifacts.py",
    "ingestion/odm/sorted/planning.py",
    "ingestion/odm/sorted/registration.py",
    "ingestion/sorting/approval/workflow.py",
    "ingestion/intake/spatial_classifier.py",
    "ingestion/workflows/stac_registrar.py",
    "ingestion/storage/storage_locations.py",
)

REPOSITORY_OBJECT_DOCUMENT_READERS = (
    "gis/field_capture/i360_duration_sources.py",
    "sensors/replay/atmos41/backfill_influx.py",
    "sensors/chirpstack/milesight/dr2_pilot/em500_rf_extension_audit.py",
    "sensors/chirpstack/milesight/status/probe_em500_status.py",
    "sensors/chirpstack/milesight/history/verify_em500_local_history.py",
    "sensors/inventory/compare_sensor_locations.py",
    "sensors/replay/dragino_numeric/mutation.py",
    "sensors/purpleair/historical/backfill.py",
    "sensors/purpleair/historical/cache.py",
    "sensors/purpleair/historical/verify.py",
    "sensors/dashboard/thingsboard/thingsboard_generated_dashboard_export.py",
    "ingestion/sensors/merge_backfill_reports.py",
    "ingestion/sorter/scan/inventory_reports.py",
    "storage/scripts/preupload/preupload_reconcile_sorted_plan.py",
    "storage/scripts/preupload/preupload_reconcile_unsorted_report.py",
    "sensors/reporting/assemble.py",
    "sensors/reporting/data.py",
    "sensors/reporting/fetch.py",
    "sensors/reporting/plot.py",
    "sensors/reporting/prepare_sheets.py",
    "sensors/reporting/verify.py",
    "sensors/reporting/workbook.py",
)

REPOSITORY_OPTIONAL_STATE_READERS = (
    "storage/scripts/landing/media_landing.py",
    "storage/scripts/landing/nextcloud_push.py",
    "storage/scripts/mac_watchdog/media_folder_checks.py",
    "storage/scripts/mac_watchdog/media_sidecars.py",
    "storage/scripts/mac_watchdog/watchdog_checks.py",
    "storage/scripts/mac_watchdog/watchdog_media_landing.py",
    "storage/scripts/mac_watchdog/watchdog_nextcloud_audit.py",
    "storage/scripts/mac_watchdog/watchdog_nextcloud_push.py",
    "storage/scripts/mac_watchdog/watchdog_state_checks.py",
)

REPOSITORY_CANONICAL_JSON_WRITERS = (
    "gis/field_capture/analyze_drone_schedule_inputs.py",
    "gis/ugcs/extract_route_boundaries.py",
    "gis/ugcs/extract_route_summaries.py",
    "sensors/dashboard/thingsboard/thingsboard_generated_dashboard_export.py",
    "sensors/thingsboard/rule_chains/command.py",
    "ingestion/media/i360_metadata_attachment.py",
    "ingestion/sorter/reports/run_outputs.py",
    "k8s/failure_logging/k8s_failure_bundle_artifacts.py",
    "k8s/failure_logging/k8s_failure_capture.py",
    "k8s/images/image_build_lifecycle.py",
    "k8s/images/image_push_pipeline.py",
    "storage/scripts/preupload/reconcile_backup_before_upload.py",
    "vision/cvat/scripts/write_yolo26_cvat_provenance.py",
    "sensors/reporting/assemble.py",
    "sensors/reporting/data.py",
    "sensors/reporting/fetch.py",
    "sensors/reporting/tables.py",
)

REPOSITORY_CANONICAL_JSON_REPORTERS = (
    "sensors/chirpstack/local_archive/cutover.py",
    "sensors/chirpstack/local_archive/install.py",
    "sensors/reconciliation/sensor_store_reconciliation_job.py",
    "sensors/replay/fleet/backfill_thingsboard.py",
    "sensors/replay/dragino_numeric/rebuild_history.py",
    "sensors/replay/primary_device_window.py",
    "sensors/influxdb/management/rotate_operator_read_token.py",
    "sensors/thingsboard/apogee_uv/backfill.py",
    "ingestion/commands/cli.py",
    "ingestion/sensors/backfill_influx.py",
    "ingestion/sensors/merge_backfill_reports.py",
)

REPOSITORY_ARTIFACT_STDOUT_JSON_REPORTERS = (
    ("sensors/influxdb/management/rotate_operator_read_token.py", "report"),
    ("ingestion/sensors/backfill_influx.py", "report"),
    ("ingestion/sensors/merge_backfill_reports.py", "output"),
)

REPOSITORY_EXISTING_PARENT_JSON_REPORTERS = (
    "sensors/chirpstack/local_archive/cutover.py",
    "sensors/chirpstack/local_archive/install.py",
    "sensors/thingsboard/gdd/backfill_hybrid.py",
    "sensors/thingsboard/gdd/backfill_ksts_historical.py",
    "sensors/thingsboard/rainfall/calculated_field.py",
    "sensors/dashboard/thingsboard/widget_type_provisioning.py",
)

THINGSBOARD_INSERTION_ORDER_JSON_REPORTERS = (
    "sensors/thingsboard/gdd/backfill_block.py",
    "sensors/thingsboard/gdd/backfill_hybrid.py",
    "sensors/thingsboard/gdd/backfill_ksts_daily_summary_gaps.py",
    "sensors/thingsboard/gdd/backfill_ksts_historical.py",
    "sensors/thingsboard/weather_gov/provision_reference.py",
    "sensors/thingsboard/rainfall/calculated_field.py",
    "sensors/thingsboard/weather_gov/observation_sync.py",
    "sensors/dashboard/thingsboard/widget_type_provisioning.py",
)

PURPLEAIR_INSERTION_ORDER_JSON_REPORTERS = (
    "sensors/purpleair/historical/backfill.py",
    "sensors/purpleair/atmos41/compare.py",
    "sensors/purpleair/deployment.py",
    "sensors/purpleair/provisioning/provision.py",
    "sensors/dashboard/purpleair/provision_dashboard.py",
    "sensors/purpleair/sync.py",
    "sensors/purpleair/historical/verify.py",
)

REPOSITORY_ROUTE_EXPORT_COMMANDS = (
    "gis/ugcs/extract_route_boundaries.py",
    "gis/ugcs/extract_route_summaries.py",
)

REPOSITORY_JSON_REPORT_COMMANDS = (
    "sensors/chirpstack/audit_apogee_uv.py",
    "sensors/chirpstack/milesight/dr2_pilot/audit_em500_dr2_extension.py",
    "sensors/chirpstack/milesight/history/audit_em500_history_integrity.py",
    "sensors/chirpstack/milesight/dr2_pilot/audit_em500_rf.py",
    "sensors/chirpstack/integrations/application_integration_command.py",
    "sensors/replay/atmos41/backfill_influx.py",
    "sensors/chirpstack/guarded_profile_sync.py",
    "sensors/chirpstack/milesight/reliability.py",
    "sensors/chirpstack/milesight/status/probe_em500_status.py",
    "sensors/chirpstack/milesight/history/probe_history.py",
    "sensors/chirpstack/milesight/history/verify_em500_local_history.py",
    "sensors/thingsboard/audit_public_transport_contract.py",
)


def test_tolerant_mapping_consumers_use_the_repository_json_owner() -> None:
    """Keep malformed-value policy direct without restoring a map-specific facade."""

    for relative_path, source in repository_sources(REPOSITORY_TOLERANT_MAPPING_CONSUMERS):
        assert "from common.io.json_helpers import" in source, relative_path
        assert "mapping_or_empty" in source, relative_path
        assert "from ingestion.value_helpers import mapping_or_empty" not in source, (
            relative_path
        )
    assert find_spec("ingestion.value_helpers") is None


def test_dashboard_decoded_text_consumers_use_the_shared_owner() -> None:
    """Keep strict string typing and trimming in one repository helper."""

    assert rotate_operator_read_token._required_json_text is required_json_text
    assert purpleair_source._required_json_text is required_json_text
    assert thingsboard_dashboard_payloads._required_json_text is required_json_text
    assert not hasattr(rotate_operator_read_token, "_required_text")


def test_dashboard_decoded_container_consumers_use_the_shared_owner() -> None:
    """Keep strict JSON container validation at the repository helper."""

    for module in (
        influxdb_api,
        purpleair_source,
        atmos41_comparison_series,
        historical_source,
        thingsboard_template_payloads,
        thingsboard_transport,
    ):
        assert module._required_json_container is required_json_container
    assert not hasattr(json_helpers, "required_json_object")
    assert not hasattr(json_helpers, "required_json_list")
    assert not hasattr(thingsboard_template_payloads, "required_mapping")
    assert not hasattr(thingsboard_template_payloads, "_required_list")


def test_map_object_report_readers_use_the_shared_json_owner() -> None:
    """Keep map report consumers from restoring local object-decoding implementations."""

    for relative_path, source in repository_sources(MAP_OBJECT_REPORT_READERS):
        assert "load_json_object" in source, relative_path
        assert "json.loads(" not in source, relative_path
        assert "json.load(" not in source, relative_path


def test_repository_object_document_readers_use_the_shared_json_owner() -> None:
    """Keep cross-subsystem object documents on the repository JSON boundary."""

    for relative_path, source in repository_sources(REPOSITORY_OBJECT_DOCUMENT_READERS):
        assert "load_json_object" in source, relative_path
        assert "json.loads(" not in source, relative_path
        assert "json.load(" not in source, relative_path


def test_optional_state_readers_use_the_shared_json_owner() -> None:
    """Read each Mac agent and watchdog state file through one missing-or-invalid policy."""

    private_reader = re.compile(r"except \(OSError, ValueError\):\s+return \{\}")
    for relative_path, source in repository_sources(REPOSITORY_OPTIONAL_STATE_READERS):
        assert "load_json_object_or_empty(" in source, relative_path
        assert not private_reader.search(source), relative_path
        assert "def load_state(" not in source and "def _load_state(" not in source, (
            relative_path
        )


def test_repository_canonical_json_writers_use_the_shared_owner() -> None:
    """Keep two-space newline-terminated artifact writing on the repository boundary."""

    direct_json_write = re.compile(r"\.write_text\(\s*_?json\.dumps\(")
    for relative_path, source in repository_sources(REPOSITORY_CANONICAL_JSON_WRITERS):
        assert "write_json" in source, relative_path
        assert direct_json_write.search(source) is None, relative_path


def test_report_commands_use_the_shared_json_emitter() -> None:
    """Keep canonical pretty JSON stdout policy in one repository owner."""

    direct_report_dump = re.compile(
        r"print\(json\.dumps\((?:report|result), indent=2, sort_keys=True\)\)"
    )
    for relative_path, source in repository_sources(REPOSITORY_CANONICAL_JSON_REPORTERS):
        assert "emit_json_report" in source, relative_path
        assert direct_report_dump.search(source) is None, relative_path


def test_artifact_reporters_emit_the_same_payload_to_file_and_stdout() -> None:
    """Keep paired report persistence and terminal rendering in one shared call."""

    for relative_path, argument_name in REPOSITORY_ARTIFACT_STDOUT_JSON_REPORTERS:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert f"emit_json_report(report, output_path=args.{argument_name})" in source, (
            relative_path
        )
        assert f"write_json(args.{argument_name}" not in source, relative_path
        assert "default=str" not in source, relative_path


def test_local_archive_reporters_preserve_existing_parent_policy() -> None:
    """Keep local-archive artifacts from silently creating an operator path hierarchy."""

    for relative_path, source in repository_sources(REPOSITORY_EXISTING_PARENT_JSON_REPORTERS):
        assert "create_parents=False" in source, relative_path


def test_thingsboard_reporters_reuse_emission_without_reordering_fields() -> None:
    """Retire direct pretty-print lifecycles while retaining established field order."""

    for relative_path, source in repository_sources(
        THINGSBOARD_INSERTION_ORDER_JSON_REPORTERS
    ):
        assert "emit_json_report" in source, relative_path
        assert "sort_keys=False" in source, relative_path
        assert "dumps(report, indent=2)" not in source, relative_path


def test_purpleair_reporters_reuse_emission_without_reordering_fields() -> None:
    """Keep PurpleAir operator output on the shared insertion-order lifecycle."""

    for relative_path, source in repository_sources(PURPLEAIR_INSERTION_ORDER_JSON_REPORTERS):
        assert "emit_json_report" in source, relative_path
        assert "sort_keys=False" in source, relative_path
        assert "json.dumps(" not in source, relative_path


def test_report_commands_use_the_shared_json_report_command() -> None:
    """Keep repeated collection, failure, emission, and exit flow in one owner."""

    for relative_path, source in repository_sources(REPOSITORY_JSON_REPORT_COMMANDS):
        assert "run_json_report_command" in source, relative_path
        assert "emit_json_report" not in source, relative_path


def test_route_exports_use_the_shared_domain_command_lifecycle() -> None:
    """Keep UgCS source resolution and canonical report emission in one CLI owner."""

    for relative_path, source in repository_sources(REPOSITORY_ROUTE_EXPORT_COMMANDS):
        assert "run_route_export_command" in source, relative_path
        assert "emit_json_report" not in source, relative_path

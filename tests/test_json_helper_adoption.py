"""Tests that every repository consumer stays on the shared JSON helper owners.

Each manifest below names the first-party modules that must keep one JSON
responsibility on ``scripts.json_helpers``. The tests read those files from the
working tree, so a renamed or deleted module fails here instead of silently
dropping out of coverage.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from importlib.util import find_spec
from pathlib import Path
import re

from dashboard.influxdb import influxdb_api, rotate_operator_read_token
from dashboard.purpleair import (
    atmos41_comparison_series,
    historical_source,
    source as purpleair_source,
)
from dashboard.thingsboard import (
    thingsboard_dashboard_payloads,
    thingsboard_template_payloads,
    thingsboard_transport,
)
from scripts import json_helpers
from scripts.json_helpers import required_json_container, required_json_text

REPO_ROOT = Path(__file__).resolve().parents[1]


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
    "dashboard/chirpstack/local_archive/watchdog_compose_checks.py",
    "map/ingestion/dagster_cluster_smoke_payloads.py",
    "map/ingestion/dagster_guidance.py",
    "map/ingestion/dagster_media_report_previews.py",
    "map/ingestion/dagster_registration_preview.py",
    "map/ingestion/dagster_validation_preview.py",
    "map/ingestion/filename_metadata.py",
    "map/ingestion/review_action_split_sets.py",
    "map/ingestion/review_table_split_rows.py",
    "map/ingestion/single_block_source_grouping.py",
    "map/ingestion/single_block_source_grouping_policy.py",
    "map/ingestion/sorted_combination_lineage.py",
    "map/ingestion/sorted_media_set_relations.py",
    "map/ingestion/sorted_media_tag_mismatch_rows.py",
    "map/ingestion/sorted_media_tag_mismatches.py",
    "map/ingestion/sorted_metadata_report_merge.py",
    "map/ingestion/sorted_set_duplicate_lineage.py",
    "map/ingestion/sorted_split_candidate_plan.py",
    "map/ingestion/sorted_split_media_assignment.py",
    "map/ingestion/sorting_candidates.py",
    "map/ingestion/spatial_set_relations.py",
    "map/ingestion/split_candidate_evidence.py",
    "map/ingestion/split_candidate_routes.py",
    "map/ingestion/split_candidates.py",
    "map/sensor_ingestion/event_records.py",
)

MAP_OBJECT_REPORT_READERS = (
    "map/ingestion/asset_organizer.py",
    "map/ingestion/cli_derivative_commands.py",
    "map/ingestion/dagster_artifact_io.py",
    "map/ingestion/dagster_cluster_smoke.py",
    "map/ingestion/dagster_outputs.py",
    "map/ingestion/derivative_generator.py",
    "map/ingestion/i360_stitch_manifest.py",
    "map/ingestion/pipeline.py",
    "map/ingestion/processed_unsorted_sources.py",
    "map/ingestion/publish_service.py",
    "map/ingestion/review_action_alignment.py",
    "map/ingestion/review_action_execution_reports.py",
    "map/ingestion/review_action_report_files.py",
    "map/ingestion/review_table.py",
    "map/ingestion/sorted_odm_planning.py",
    "map/ingestion/sorted_odm_registration.py",
    "map/ingestion/sorting_approval_workflow.py",
    "map/ingestion/spatial_classifier.py",
    "map/ingestion/stac_registrar.py",
    "map/ingestion/storage_locations.py",
)

REPOSITORY_OBJECT_DOCUMENT_READERS = (
    "GIS/field_capture/i360_duration_sources.py",
    "dashboard/chirpstack/backfill_atmos41_influx.py",
    "dashboard/chirpstack/em500_rf_extension_audit.py",
    "dashboard/chirpstack/probe_em500_status.py",
    "dashboard/chirpstack/verify_em500_local_history.py",
    "dashboard/compare_sensor_locations.py",
    "dashboard/influxdb/dragino_numeric_mutation.py",
    "dashboard/purpleair/backfill_historical.py",
    "dashboard/purpleair/historical_cache.py",
    "dashboard/purpleair/verify_historical.py",
    "dashboard/thingsboard/thingsboard_generated_dashboard_export.py",
    "map/sensor_ingestion/merge_backfill_reports.py",
    "scripts/ihv_sorter/scan_inventory_reports.py",
    "storage/scripts/align_local_sorted_to_s3_report.py",
    "storage/scripts/preupload_reconcile_unsorted_report.py",
)

REPOSITORY_CANONICAL_JSON_WRITERS = (
    "GIS/field_capture/analyze_drone_schedule_inputs.py",
    "GIS/scripts/extract_ugcs_route_boundaries.py",
    "GIS/scripts/extract_ugcs_route_summaries.py",
    "dashboard/thingsboard/thingsboard_generated_dashboard_export.py",
    "dashboard/thingsboard/thingsboard_rule_chain_reconciliation.py",
    "map/ingestion/i360_metadata_attachment.py",
    "scripts/ihv_sorter/orchestration_final_outputs.py",
    "scripts/ihv_sorter/reporting_io.py",
    "scripts/k8s_failure_bundle_artifacts.py",
    "scripts/k8s_failure_capture.py",
    "storage/scripts/reconcile_backup_before_upload.py",
    "yolo/scripts/write_yolo26_cvat_provenance.py",
)

REPOSITORY_CANONICAL_JSON_REPORTERS = (
    "dashboard/chirpstack/local_archive/cutover.py",
    "dashboard/chirpstack/local_archive/install.py",
    "dashboard/chirpstack/sensor_store_reconciliation_job.py",
    "dashboard/influxdb/backfill_thingsboard_fleet.py",
    "dashboard/influxdb/rebuild_dragino_numeric_history.py",
    "dashboard/influxdb/replay_primary_device_window.py",
    "dashboard/influxdb/rotate_operator_read_token.py",
    "dashboard/thingsboard/backfill_apogee_uv.py",
    "map/ingestion/cli.py",
    "map/sensor_ingestion/backfill_influx.py",
    "map/sensor_ingestion/merge_backfill_reports.py",
)

REPOSITORY_ARTIFACT_STDOUT_JSON_REPORTERS = (
    ("dashboard/influxdb/rotate_operator_read_token.py", "report"),
    ("map/sensor_ingestion/backfill_influx.py", "report"),
    ("map/sensor_ingestion/merge_backfill_reports.py", "output"),
)

REPOSITORY_EXISTING_PARENT_JSON_REPORTERS = (
    "dashboard/chirpstack/local_archive/cutover.py",
    "dashboard/chirpstack/local_archive/install.py",
    "dashboard/thingsboard/backfill_hybrid_gdd.py",
    "dashboard/thingsboard/backfill_ksts_historical.py",
    "dashboard/thingsboard/rolling_rainfall_calculated_field.py",
    "dashboard/thingsboard/widget_type_provisioning.py",
)

THINGSBOARD_INSERTION_ORDER_JSON_REPORTERS = (
    "dashboard/thingsboard/backfill_block_gdd.py",
    "dashboard/thingsboard/backfill_hybrid_gdd.py",
    "dashboard/thingsboard/backfill_ksts_daily_summary_gaps.py",
    "dashboard/thingsboard/backfill_ksts_historical.py",
    "dashboard/thingsboard/provision_weather_gov_reference.py",
    "dashboard/thingsboard/rolling_rainfall_calculated_field.py",
    "dashboard/thingsboard/weather_gov_observation_sync.py",
    "dashboard/thingsboard/widget_type_provisioning.py",
)

PURPLEAIR_INSERTION_ORDER_JSON_REPORTERS = (
    "dashboard/purpleair/backfill_historical.py",
    "dashboard/purpleair/compare_atmos41.py",
    "dashboard/purpleair/deployment.py",
    "dashboard/purpleair/provision.py",
    "dashboard/purpleair/provision_dashboard.py",
    "dashboard/purpleair/sync.py",
    "dashboard/purpleair/verify_historical.py",
)

REPOSITORY_ROUTE_EXPORT_COMMANDS = (
    "GIS/scripts/extract_ugcs_route_boundaries.py",
    "GIS/scripts/extract_ugcs_route_summaries.py",
)

REPOSITORY_JSON_REPORT_COMMANDS = (
    "dashboard/chirpstack/audit_apogee_uv.py",
    "dashboard/chirpstack/audit_em500_dr2_extension.py",
    "dashboard/chirpstack/audit_em500_history_integrity.py",
    "dashboard/chirpstack/audit_em500_rf.py",
    "dashboard/chirpstack/application_integration_command.py",
    "dashboard/chirpstack/backfill_atmos41_influx.py",
    "dashboard/chirpstack/milesight_profile_sync.py",
    "dashboard/chirpstack/milesight_reliability.py",
    "dashboard/chirpstack/probe_em500_status.py",
    "dashboard/chirpstack/probe_milesight_history.py",
    "dashboard/chirpstack/verify_em500_local_history.py",
    "dashboard/thingsboard/audit_public_transport_contract.py",
)


def test_tolerant_mapping_consumers_use_the_repository_json_owner() -> None:
    """Keep malformed-value policy direct without restoring a map-specific facade."""

    for relative_path, source in repository_sources(REPOSITORY_TOLERANT_MAPPING_CONSUMERS):
        assert "from scripts.json_helpers import" in source, relative_path
        assert "mapping_or_empty" in source, relative_path
        assert "from map.ingestion.value_helpers import mapping_or_empty" not in source, (
            relative_path
        )
    assert find_spec("map.ingestion.value_helpers") is None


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

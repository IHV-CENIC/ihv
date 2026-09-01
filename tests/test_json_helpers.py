"""Tests for shared JSON-loading helpers used by repo scripts."""

from __future__ import annotations

from importlib.util import find_spec
import json
from pathlib import Path
import re
from stat import S_IMODE
from threading import Barrier, Thread
from types import MappingProxyType
from typing import Any

import pytest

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
from scripts.json_helpers import (
    clone_json_object,
    emit_json_report,
    load_json_object,
    load_json_object_if_exists,
    load_json_records,
    mapping_or_empty,
    required_json_container,
    required_json_text,
    write_json,
    write_json_object_atomically,
)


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
    "asset_organizer.py",
    "cli_derivative_commands.py",
    "dagster_artifact_io.py",
    "dagster_cluster_smoke.py",
    "dagster_outputs.py",
    "derivative_generator.py",
    "i360_stitch_manifest.py",
    "pipeline.py",
    "processed_unsorted_sources.py",
    "publish_service.py",
    "review_action_alignment.py",
    "review_action_execution_reports.py",
    "review_action_report_files.py",
    "review_table.py",
    "sorted_odm_planning.py",
    "sorted_odm_registration.py",
    "sorting_approval_workflow.py",
    "spatial_classifier.py",
    "stac_registrar.py",
    "storage_locations.py",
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


def test_mapping_or_empty_preserves_mappings_and_rejects_other_shapes() -> None:
    """Keep tolerant decoded-object traversal non-copying and shape-safe."""

    mapping = MappingProxyType({"block_id": "H4"})

    assert mapping_or_empty(mapping) is mapping
    for value in (None, [], "not an object", 0, False):
        assert mapping_or_empty(value) == {}


def test_tolerant_mapping_consumers_use_the_repository_json_owner() -> None:
    """Keep malformed-value policy direct without restoring a map-specific facade."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in REPOSITORY_TOLERANT_MAPPING_CONSUMERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "from scripts.json_helpers import" in source, relative_path
        assert "mapping_or_empty" in source, relative_path
        assert "from map.ingestion.value_helpers import mapping_or_empty" not in source, (
            relative_path
        )
    assert find_spec("map.ingestion.value_helpers") is None


def test_clone_json_object_detaches_and_normalizes_json_values() -> None:
    """Clone nested objects without retaining mutable aliases or Python-only containers."""

    payload = {"records": [{"coordinates": (1, 2)}]}

    cloned = clone_json_object(payload)

    assert cloned == {"records": [{"coordinates": [1, 2]}]}
    cloned["records"][0]["coordinates"].append(3)
    assert payload == {"records": [{"coordinates": (1, 2)}]}


def test_clone_json_object_rejects_non_json_values() -> None:
    """Reject values that could not cross the durable JSON report boundary."""

    with pytest.raises(TypeError, match="not JSON serializable"):
        clone_json_object({"invalid": object()})


def test_required_json_text_strips_and_validates_decoded_values() -> None:
    """Share one strict non-empty text contract across JSON consumers."""

    assert required_json_text("  vineyard  ", "name") == "vineyard"
    for value in (None, 3, "", " \t"):
        with pytest.raises(ValueError, match="name must be a non-empty string"):
            required_json_text(value, "name")


def test_required_json_text_preserves_caller_specific_diagnostics() -> None:
    """Let domain owners retain their public validation message."""

    with pytest.raises(ValueError, match="^payload title is required$"):
        required_json_text(
            " ",
            "title",
            error_message="payload title is required",
        )


def test_required_json_containers_validate_and_preserve_decoded_values() -> None:
    """Share strict object and list shape contracts without copying values."""

    object_payload = {"status": "ready"}
    list_payload = ["temperature"]

    assert required_json_container(object_payload, "payload", dict) is object_payload
    assert required_json_container(list_payload, "records", list) is list_payload
    for value in (None, [], "object"):
        with pytest.raises(ValueError, match="payload must be an object"):
            required_json_container(value, "payload", dict)
    for value in (None, {}, "list"):
        with pytest.raises(ValueError, match="records must be a list"):
            required_json_container(value, "records", list)
    invalid_container_type: Any = tuple
    with pytest.raises(TypeError, match="container_type must be dict or list"):
        required_json_container({}, "payload", invalid_container_type)


def test_required_json_containers_preserve_caller_specific_diagnostics() -> None:
    """Let domain owners retain exact object and list validation errors."""

    with pytest.raises(ValueError, match="^response object is required$"):
        required_json_container(
            [],
            "response",
            dict,
            error_message="response object is required",
        )
    with pytest.raises(ValueError, match="^response rows are required$"):
        required_json_container(
            {},
            "rows",
            list,
            error_message="response rows are required",
        )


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


def test_load_json_object_returns_object_payload(tmp_path: Path) -> None:
    """Return parsed dict payloads for object-shaped JSON files."""
    path = tmp_path / "payload.json"
    path.write_text('{"ok": true, "count": 3}\n', encoding="utf-8")

    assert load_json_object(path) == {"ok": True, "count": 3}


def test_load_json_object_rejects_non_object_payload(tmp_path: Path) -> None:
    """Reject non-object JSON payloads instead of silently accepting them."""
    path = tmp_path / "payload.json"
    path.write_text("[1, 2, 3]\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Expected object JSON"):
        load_json_object(path)


def test_map_object_report_readers_use_the_shared_json_owner() -> None:
    """Keep map report consumers from restoring local object-decoding implementations."""

    ingestion_dir = Path(__file__).resolve().parents[1] / "map" / "ingestion"
    for filename in MAP_OBJECT_REPORT_READERS:
        source = (ingestion_dir / filename).read_text(encoding="utf-8")
        assert "load_json_object" in source, filename
        assert "json.loads(" not in source, filename
        assert "json.load(" not in source, filename


def test_repository_object_document_readers_use_the_shared_json_owner() -> None:
    """Keep cross-subsystem object documents on the repository JSON boundary."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in REPOSITORY_OBJECT_DOCUMENT_READERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "load_json_object" in source, relative_path
        assert "json.loads(" not in source, relative_path
        assert "json.load(" not in source, relative_path


def test_repository_canonical_json_writers_use_the_shared_owner() -> None:
    """Keep two-space newline-terminated artifact writing on the repository boundary."""

    repository = Path(__file__).resolve().parents[1]
    direct_json_write = re.compile(r"\.write_text\(\s*_?json\.dumps\(")
    for relative_path in REPOSITORY_CANONICAL_JSON_WRITERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "write_json" in source, relative_path
        assert direct_json_write.search(source) is None, relative_path


def test_load_json_object_if_exists_returns_none_for_missing_file(tmp_path: Path) -> None:
    """Return None instead of raising when the target file is absent."""
    assert load_json_object_if_exists(tmp_path / "missing.json") is None


def test_load_json_records_reads_json_files_in_stable_order(tmp_path: Path) -> None:
    """Load only JSON records and keep the result ordered by filename."""
    (tmp_path / "b.json").write_text('{"name": "b"}\n', encoding="utf-8")
    (tmp_path / "a.json").write_text('{"name": "a"}\n', encoding="utf-8")
    (tmp_path / "ignored.txt").write_text("skip me\n", encoding="utf-8")

    assert load_json_records(tmp_path) == [{"name": "a"}, {"name": "b"}]


def test_write_json_uses_repo_canonical_formatting(tmp_path: Path) -> None:
    """Write JSON with two-space indentation and one trailing newline."""
    path = tmp_path / "payload.json"

    write_json(path, [{"ok": True, "count": 3}])

    expected = '[\n  {\n    "ok": true,\n    "count": 3\n  }\n]\n'
    assert path.read_text(encoding="utf-8") == expected


def test_write_json_can_create_parents_and_sort_keys(tmp_path: Path) -> None:
    """Create missing parent directories when requested and optionally sort keys."""
    path = tmp_path / "nested" / "payload.json"

    write_json(path, {"z": 1, "a": 2}, create_parents=True, sort_keys=True)

    assert path.read_text(encoding="utf-8") == '{\n  "a": 2,\n  "z": 1\n}\n'


def test_write_json_can_create_compact_json_artifacts(tmp_path: Path) -> None:
    """Preserve insertion order while omitting whitespace in compact artifacts."""
    path = tmp_path / "nested" / "payload.json"

    write_json(
        path,
        {"type": "FeatureCollection", "features": [{"id": "first"}]},
        create_parents=True,
        compact=True,
    )

    assert path.read_text(encoding="utf-8") == (
        '{"type":"FeatureCollection","features":[{"id":"first"}]}\n'
    )


def test_write_json_can_preserve_non_ascii_characters(tmp_path: Path) -> None:
    """Preserve readable Unicode when a report contract disables ASCII escaping."""
    path = tmp_path / "payload.json"

    write_json(path, {"block": "Cuvée"}, ensure_ascii=False)

    assert path.read_text(encoding="utf-8") == '{\n  "block": "Cuvée"\n}\n'


def test_emit_json_report_writes_and_prints_one_sorted_payload(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep durable operator reports and their stdout representation synchronized."""

    path = tmp_path / "nested" / "report.json"

    emit_json_report({"z": 1, "a": 2}, output_path=path)

    expected = '{\n  "a": 2,\n  "z": 1\n}\n'
    assert path.read_text(encoding="utf-8") == expected
    assert capsys.readouterr().out == expected


def test_emit_json_report_allows_stdout_only(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Preserve commands whose durable report path is optional."""

    emit_json_report({"status": "planned"})

    assert capsys.readouterr().out == '{\n  "status": "planned"\n}\n'


def test_emit_json_report_can_preserve_insertion_order(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep legacy report field order identical in artifacts and operator output."""

    path = tmp_path / "report.json"

    emit_json_report(
        {"z": 1, "a": 2},
        output_path=path,
        create_parents=False,
        sort_keys=False,
    )

    expected = '{\n  "z": 1,\n  "a": 2\n}\n'
    assert path.read_text(encoding="utf-8") == expected
    assert capsys.readouterr().out == expected


def test_emit_json_report_can_preserve_a_caller_owned_parent_path_contract(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Do not create missing report parents for commands that historically required them."""

    path = tmp_path / "missing" / "report.json"

    with pytest.raises(FileNotFoundError):
        emit_json_report(
            {"status": "complete"},
            output_path=path,
            create_parents=False,
        )

    assert capsys.readouterr().out == ""
    assert not path.parent.exists()


def test_run_json_report_command_emits_report_and_selects_exit_code(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Share successful report emission while retaining caller-owned status policy."""

    path = tmp_path / "report.json"

    result = json_helpers.run_json_report_command(
        lambda: {"status": "pending"},
        output_path=path,
        failure_prefix="Probe failed",
        exit_code=lambda report: 4 if report["status"] == "pending" else 0,
    )

    assert result == 4
    assert path.read_text(encoding="utf-8") == '{\n  "status": "pending"\n}\n'
    assert capsys.readouterr().out == '{\n  "status": "pending"\n}\n'


def test_run_json_report_command_maps_only_selected_errors_to_stderr(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Keep expected collection failures out of artifacts and canonical stdout."""

    def fail_collection() -> dict[str, str]:
        """Raise one command-handled collection error."""
        raise ValueError("missing evidence")

    path = tmp_path / "report.json"
    result = json_helpers.run_json_report_command(
        fail_collection,
        output_path=path,
        failure_prefix="Probe failed",
    )

    captured = capsys.readouterr()
    assert result == 1
    assert captured.out == ""
    assert captured.err == "Probe failed: missing evidence\n"
    assert not path.exists()


def test_report_commands_use_the_shared_json_emitter() -> None:
    """Keep canonical pretty JSON stdout policy in one repository owner."""

    repository = Path(__file__).resolve().parents[1]
    direct_report_dump = re.compile(
        r"print\(json\.dumps\((?:report|result), indent=2, sort_keys=True\)\)"
    )
    for relative_path in REPOSITORY_CANONICAL_JSON_REPORTERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "emit_json_report" in source, relative_path
        assert direct_report_dump.search(source) is None, relative_path


def test_artifact_reporters_emit_the_same_payload_to_file_and_stdout() -> None:
    """Keep paired report persistence and terminal rendering in one shared call."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path, argument_name in REPOSITORY_ARTIFACT_STDOUT_JSON_REPORTERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert f"emit_json_report(report, output_path=args.{argument_name})" in source, (
            relative_path
        )
        assert f"write_json(args.{argument_name}" not in source, relative_path
        assert "default=str" not in source, relative_path


def test_local_archive_reporters_preserve_existing_parent_policy() -> None:
    """Keep local-archive artifacts from silently creating an operator path hierarchy."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in REPOSITORY_EXISTING_PARENT_JSON_REPORTERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "create_parents=False" in source, relative_path


def test_thingsboard_reporters_reuse_emission_without_reordering_fields() -> None:
    """Retire direct pretty-print lifecycles while retaining established field order."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in THINGSBOARD_INSERTION_ORDER_JSON_REPORTERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "emit_json_report" in source, relative_path
        assert "sort_keys=False" in source, relative_path
        assert "dumps(report, indent=2)" not in source, relative_path


def test_purpleair_reporters_reuse_emission_without_reordering_fields() -> None:
    """Keep PurpleAir operator output on the shared insertion-order lifecycle."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in PURPLEAIR_INSERTION_ORDER_JSON_REPORTERS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "emit_json_report" in source, relative_path
        assert "sort_keys=False" in source, relative_path
        assert "json.dumps(" not in source, relative_path


def test_report_commands_use_the_shared_json_report_command() -> None:
    """Keep repeated collection, failure, emission, and exit flow in one owner."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in REPOSITORY_JSON_REPORT_COMMANDS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "run_json_report_command" in source, relative_path
        assert "emit_json_report" not in source, relative_path


def test_route_exports_use_the_shared_domain_command_lifecycle() -> None:
    """Keep UgCS source resolution and canonical report emission in one CLI owner."""

    repository = Path(__file__).resolve().parents[1]
    for relative_path in REPOSITORY_ROUTE_EXPORT_COMMANDS:
        source = (repository / relative_path).read_text(encoding="utf-8")
        assert "run_route_export_command" in source, relative_path
        assert "emit_json_report" not in source, relative_path


def test_write_json_object_atomically_uses_unique_temporary_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow concurrent writers to replace an object document without a temporary-file race."""
    path = tmp_path / "direct-odm-batch" / "shared-plan.json"
    write_barrier = Barrier(2)
    original_write_json = json_helpers.write_json

    def synchronized_write_json(*args: Any, **kwargs: Any) -> None:
        """Block both writers after their distinct temporary JSON documents are complete."""
        original_write_json(*args, **kwargs)
        write_barrier.wait(timeout=5)

    monkeypatch.setattr(json_helpers, "write_json", synchronized_write_json)
    errors: list[Exception] = []

    def write_report(payload: dict[str, str]) -> None:
        """Persist one competing object payload while retaining both unexpected failures."""
        try:
            write_json_object_atomically(path, payload)
        except Exception as exc:  # Keep both thread failures visible to the assertion.
            errors.append(exc)

    writers = [
        Thread(target=write_report, args=({"writer": writer},))
        for writer in ("first", "second")
    ]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(timeout=10)

    assert all(not writer.is_alive() for writer in writers)
    assert errors == []
    assert json.loads(path.read_text(encoding="utf-8"))["writer"] in {"first", "second"}
    assert list(path.parent.glob(f".{path.name}.*.tmp")) == []


def test_write_json_object_atomically_applies_explicit_private_modes(tmp_path: Path) -> None:
    """Secure state directories and files before exposing the replacement path."""

    path = tmp_path / "private-state" / "watchdog.json"

    write_json_object_atomically(
        path,
        {"healthy": True},
        parent_mode=0o700,
        file_mode=0o600,
    )

    assert S_IMODE(path.parent.stat().st_mode) == 0o700
    assert S_IMODE(path.stat().st_mode) == 0o600
    assert load_json_object(path) == {"healthy": True}

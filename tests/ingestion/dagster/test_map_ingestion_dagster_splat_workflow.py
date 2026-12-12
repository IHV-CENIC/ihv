"""Run the 3DGS scaffold through real Dagster definitions and local artifacts."""

import json
from pathlib import Path

from dagster import AssetMaterialization, DagsterInstance, MetadataValue, build_sensor_context

from ingestion.dagster.dagster_defs import load_definitions
from tests.ingestion.workflows.test_splat_video_workflow import report, video_set


def test_dagster_splat_job_materializes_requests_without_gpu_submission(tmp_path):
    """The splat job writes combined requests that wait for verification."""
    path = tmp_path / "input.json"
    path.write_text(json.dumps(report(video_set(), video_set("i360"))))
    definitions = load_definitions()
    job = definitions.resolve_job_def("map_splat_workflow_job")
    with DagsterInstance.ephemeral() as instance:
        result = job.execute_in_process(
            instance=instance,
            run_config={
                "ops": {
                    "map_splat_01_discovery": {"config": {"report_paths": [str(path)]}},
                    "map_splat_02_reconstruction": {"config": {"backend": "infinisplat_v3"}},
                }
            },
            tags={"splat/output-root": str(tmp_path / "out")},
        )
    assert result.success
    output = result.output_for_node("map_splat_03_combination")
    payload = json.loads(Path(output["output_path"]).read_text())
    assert payload["summary"] == {"combination_count": 1, "merged_count": 0}
    assert "awaiting_verified" in payload["requests"][0]["status"]


def test_new_splat_sensors_watch_both_incoming_and_sorted_materializations():
    """The definitions register both the incoming and the sorted splat sensors."""
    definitions = load_definitions()
    repo = definitions.get_repository_def()
    sensors = {s.name: s for s in repo.sensor_defs}
    assert "map_splat_incoming_sensor" in sensors
    assert "map_splat_sorted_sensor" in sensors


def test_sorted_sensor_uses_published_report_and_consumes_each_event_once(tmp_path):
    """The sorted sensor prefers the S3 report path and requests one run per event."""
    definitions = load_definitions()
    sensor = definitions.resolve_sensor_def("map_splat_sorted_sensor")
    with DagsterInstance.local_temp(str(tmp_path)) as instance:
        instance.report_runless_asset_event(
            AssetMaterialization(
                "standalone_sorted_media_metadata_report",
                metadata={
                    "output_path": MetadataValue.path("/worker/report.json"),
                    "s3_reports": MetadataValue.json(
                        {"sorted_metadata": "s3://bucket/report.json"}
                    ),
                },
            )
        )
        first = sensor.evaluate_tick(build_sensor_context(instance=instance))
        assert len(first.run_requests) == 1
        config = first.run_requests[0].run_config["ops"]["map_splat_01_discovery"]["config"]
        assert config["report_paths"] == ["s3://bucket/report.json"]
        second = sensor.evaluate_tick(
            build_sensor_context(instance=instance, cursor=first.cursor)
        )
        assert not second.run_requests
        instance.report_runless_asset_event(
            AssetMaterialization(
                "standalone_sorted_media_metadata_report",
                metadata={"output_path": MetadataValue.path("/worker/report2.json")},
            )
        )
        third = sensor.evaluate_tick(
            build_sensor_context(instance=instance, cursor=first.cursor)
        )
        assert third.run_requests[0].run_key != first.run_requests[0].run_key


def test_incoming_sensor_includes_history_and_skips_missing_path(tmp_path, monkeypatch):
    """The incoming sensor adds the history report and skips an event with no report path."""
    monkeypatch.setenv("MAP_SPLAT_HISTORY_REPORT_PATH", "s3://bucket/history.json")
    sensor = load_definitions().resolve_sensor_def("map_splat_incoming_sensor")
    with DagsterInstance.local_temp(str(tmp_path)) as instance:
        instance.report_runless_asset_event(
            AssetMaterialization(
                "map_ingestion_04_derivative_planning",
                metadata={"output_path": MetadataValue.path("/worker/incoming.json")},
            )
        )
        first = sensor.evaluate_tick(build_sensor_context(instance=instance))
        config = first.run_requests[0].run_config["ops"]["map_splat_01_discovery"]["config"]
        assert config["report_paths"] == ["s3://bucket/history.json", "/worker/incoming.json"]
        instance.report_runless_asset_event(
            AssetMaterialization("map_ingestion_04_derivative_planning")
        )
        second = sensor.evaluate_tick(
            build_sensor_context(instance=instance, cursor=first.cursor)
        )
        assert not second.run_requests
        assert "no report path" in second.skip_message


def test_dagster_drone_variants_stay_separate_unless_grouping_evidence_passes(tmp_path):
    """Drone variants stay separate combinations unless grouping evidence joins them."""
    from tests.ingestion.workflows.test_splat_video_workflow import (
        complementary_evidence,
        variant_plan,
    )

    input_path = tmp_path / "input.json"
    input_path.write_text(
        json.dumps(
            report(video_set(name="parallel"), video_set(name="cross-grid"), video_set("i360"))
        )
    )
    grouping_path = tmp_path / "grouping.json"
    grouping_path.write_text(json.dumps({"groups": [complementary_evidence(variant_plan())]}))
    job = load_definitions().resolve_job_def("map_splat_workflow_job")
    for grouped in (False, True):
        result = job.execute_in_process(
            run_config={
                "ops": {
                    "map_splat_01_discovery": {"config": {"report_paths": [str(input_path)]}},
                    "map_splat_02_reconstruction": {
                        "config": {
                            "drone_grouping_report_path": str(grouping_path)
                            if grouped
                            else "",
                        }
                    },
                }
            },
            tags={"splat/output-root": str(tmp_path / "out")},
        )
        assert result.success
        output = result.output_for_node("map_splat_03_combination")
        payload = json.loads(Path(output["output_path"]).read_text())
        assert payload["summary"]["combination_count"] == (1 if grouped else 2)


def test_dagster_colmap_failure_leaves_phase_receipts(tmp_path, monkeypatch):
    """A native Job failure appears in Dagster and keeps prior attempt evidence."""
    from ingestion.dagster import dagster_splat_assets
    from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
    from ingestion.workflows.splat_workflow import build_splat_reconstruction_requests

    inventory = report(video_set())
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(inventory))
    requests = build_splat_reconstruction_requests(build_splat_capture_plan([inventory]))
    request_id = requests["requests"][0]["request_id"]
    execution = tmp_path / "execution.json"
    execution.write_text(json.dumps({"request_id": request_id}))
    monkeypatch.setattr(
        dagster_splat_assets.KubernetesServiceAccountClient, "from_environment", object
    )

    def fail(prepared, client, record):
        assert prepared["request_id"] == request_id
        record({"stage": "features", "attempt": 1, "status": "complete"})
        record({"stage": "matches", "attempt": 1, "status": "failed", "reason": "Evicted"})
        record({"stage": "matches", "attempt": 1, "status": "observing"})
        record(
            {
                "stage": "matches",
                "attempt": 1,
                "status": "observation_failed",
                "reason": "API unavailable",
            }
        )
        raise RuntimeError("matching worker lost")

    monkeypatch.setattr(dagster_splat_assets, "run_colmap_phases", fail)
    job = load_definitions().resolve_job_def("map_splat_workflow_job")
    result = job.execute_in_process(
        run_config={
            "ops": {
                "map_splat_01_discovery": {"config": {"report_paths": [str(input_path)]}},
                "map_splat_02_reconstruction": {
                    "config": {
                        "drone_flight_registry_path": "",
                        "prepared_colmap_plan_path": str(execution),
                    }
                },
            }
        },
        tags={"splat/output-root": str(tmp_path / "out")},
        raise_on_error=False,
    )
    assert not result.success
    event = next(event for event in result.get_step_failure_events())
    assert "matching worker lost" in event.event_specific_data.error.message
    receipts = tmp_path / "out" / result.run_id / "colmap"
    assert json.loads((receipts / "features-1.json").read_text())["status"] == "complete"
    assert json.loads((receipts / "matches-1.json").read_text())["reason"] == "Evicted"
    observation = json.loads((receipts / "matches-1.observation_failed.json").read_text())
    assert observation["reason"] == "API unavailable"

"""Run the 3DGS scaffold through real Dagster definitions and local artifacts."""

import json
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

from ingestion.dagster.dagster_defs import load_definitions

from dagster import AssetMaterialization, DagsterInstance, MetadataValue, build_sensor_context
from tests.ingestion.workflows.test_splat_video_workflow import report, video_set
from tests.support.drone_srt_support import SENSOR, srt_text

SIDECAR = "IHV/SORTED/BLOCKS/H4/2026-06-01/drone/a/a.SRT"
SURVEY = srt_text([(north, -35.0, 0.0) for north in range(-60, 61, 2)]).encode()


def _empty_registry(tmp_path):
    """Return the publication op config of an empty approval registry under TMP_PATH.

    The tracked registry holds real approvals, so a job run in a test reads this one instead.
    """
    registry = tmp_path / "approved_splats.json"
    registry.write_text(json.dumps({"schema_version": 1, "approvals": []}))
    return {"map_splat_04_publication": {"config": {"approvals_registry_path": str(registry)}}}


def test_dagster_splat_job_materializes_requests_without_gpu_submission(tmp_path, monkeypatch):
    """The splat job writes combined requests that wait for verification."""
    _serve_routes(monkeypatch, {SIDECAR: SURVEY})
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
                    **_empty_registry(tmp_path),
                }
            },
            tags={"splat/output-root": str(tmp_path / "out")},
        )
    assert result.success
    output = result.output_for_node("map_splat_03_combination")
    payload = json.loads(Path(output["output_path"]).read_text())
    assert payload["summary"] == {"combination_count": 1, "merged_count": 0}
    assert "awaiting_verified" in payload["requests"][0]["status"]
    publication = result.output_for_node("map_splat_04_publication")
    assert publication["summary"] == {
        "approval_count": 0,
        "published_count": 0,
        "failed_count": 0,
    }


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
                    **_empty_registry(tmp_path),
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
    from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
    from ingestion.workflows.splat_workflow import build_splat_reconstruction_requests

    from ingestion.dagster.splat import assets

    inventory = report(video_set())
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(inventory))
    requests = build_splat_reconstruction_requests(build_splat_capture_plan([inventory]))
    request_id = requests["requests"][0]["request_id"]
    execution = tmp_path / "execution.json"
    execution.write_text(json.dumps({"request_id": request_id}))
    monkeypatch.setattr(assets.KubernetesServiceAccountClient, "from_environment", object)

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

    monkeypatch.setattr(assets, "run_colmap_phases", fail)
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
                **_empty_registry(tmp_path),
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


def test_dagster_held_ground_patch_ends_the_run_without_a_failure(tmp_path, monkeypatch):
    """A ground patch that holds keeps its receipt, and the report names the hold."""
    from ingestion.workflows.splat_capture_planning import build_splat_capture_plan
    from ingestion.workflows.splat_workflow import build_splat_reconstruction_requests

    from ingestion.dagster.splat import assets

    inventory = report(video_set())
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(inventory))
    requests = build_splat_reconstruction_requests(build_splat_capture_plan([inventory]))
    request_id = requests["requests"][0]["request_id"]
    execution = tmp_path / "execution.json"
    execution.write_text(json.dumps({"request_id": request_id, "workspace_claim": "claim"}))
    monkeypatch.setattr(assets.KubernetesServiceAccountClient, "from_environment", object)
    patch = {"patch_id": "p1", "root": "/workspace/patches/p1", "status": "held"}

    def hold(prepared, client, record):
        record(
            {"stage": "admit", "attempt": 1, "status": "held", "reason": "PodFailurePolicy"}
        )
        return {
            "capture_identity": "capture",
            "mapping_path": "/workspace/model",
            "ground_patch": {**patch, "phase": "admit"},
        }

    monkeypatch.setattr(assets, "run_colmap_phases", hold)
    result = (
        load_definitions()
        .resolve_job_def("map_splat_workflow_job")
        .execute_in_process(
            run_config={
                "ops": {
                    "map_splat_01_discovery": {"config": {"report_paths": [str(input_path)]}},
                    "map_splat_02_reconstruction": {
                        "config": {
                            "drone_flight_registry_path": "",
                            "prepared_colmap_plan_path": str(execution),
                        }
                    },
                    **_empty_registry(tmp_path),
                }
            },
            tags={"splat/output-root": str(tmp_path / "out")},
        )
    )
    assert result.success
    output = result.output_for_node("map_splat_02_reconstruction")
    reconstruction = json.loads(Path(output["output_path"]).read_text())
    assert reconstruction["execution_status"] == "colmap_ground_patch_held"
    [request] = [row for row in reconstruction["requests"] if row["request_id"] == request_id]
    assert request["colmap"]["ground_patch"] == {**patch, "phase": "admit"}
    receipts = tmp_path / "out" / result.run_id / "colmap"
    assert json.loads((receipts / "admit-1.json").read_text())["status"] == "held"


def _serve_routes(monkeypatch, sidecars):
    """Serve an H4 sensor reference and the given S3 sidecars, and return the S3 reads."""
    from types import SimpleNamespace

    from botocore.exceptions import ClientError
    from ingestion.dagster.splat import assets

    reads = []

    class Client:
        def get_object(self, Bucket, Key):
            reads.append((Bucket, Key))
            if Key not in sidecars:
                raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
            return {"Body": BytesIO(sidecars[Key])}

    position = f"lat={SENSOR['latitude']}, lon={SENSOR['longitude']}"
    reference = SimpleNamespace(
        sensors=[{"device_name": "H4 1", "block": "H4", "postgis_coords": position}]
    )
    monkeypatch.setattr(assets, "load_postgis_reference", lambda: reference)
    monkeypatch.setattr(assets, "s3_client", lambda profile: Client())
    return reads


def _reconstruction_requests(tmp_path):
    """Run the splat job on one H4 drone and i360 pair and return its requests."""
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(report(video_set(), video_set("i360"))))
    result = (
        load_definitions()
        .resolve_job_def("map_splat_workflow_job")
        .execute_in_process(
            run_config={
                "ops": {
                    "map_splat_01_discovery": {"config": {"report_paths": [str(input_path)]}},
                    **_empty_registry(tmp_path),
                }
            },
            tags={"splat/output-root": str(tmp_path / "out")},
        )
    )
    assert result.success
    output = result.output_for_node("map_splat_02_reconstruction")
    return json.loads(Path(output["output_path"]).read_text())["requests"]


def test_dagster_reconstruction_binds_drone_route_intervals_from_s3(tmp_path, monkeypatch):
    """The reconstruction step reads an SRT sidecar once and binds it to its drone requests."""
    reads = _serve_routes(monkeypatch, {SIDECAR: SURVEY})

    requests = _reconstruction_requests(tmp_path)

    assert reads == [("ihv-cenic", SIDECAR)]
    drones = [r for r in requests if any(s["kind"] == "drone" for s in r["inputs"])]
    assert len(drones) == 2
    for request in drones:
        (entry,) = request["route_intervals"].values()
        assert entry["status"] == "selected"
        assert entry["blocks"] == ["H4"]
        assert request["status"] == "awaiting_worker_qualification"
    (ground,) = [r for r in requests if r not in drones]
    assert "route_intervals" not in ground


def test_dagster_reconstruction_holds_a_drone_request_without_its_sidecar(
    tmp_path, monkeypatch
):
    """A missing SRT object holds the drone requests and names the absent sidecar."""
    _serve_routes(monkeypatch, {})

    drones = [r for r in _reconstruction_requests(tmp_path) if "route_intervals" in r]

    assert len(drones) == 2
    for request in drones:
        (entry,) = request["route_intervals"].values()
        assert entry["status"] == "no_sidecars"
        assert entry["missing_sidecars"] == [SIDECAR]
        assert request["status"] == "blocked"
        assert "route_intervals_required" in request["holds"]


def test_dagster_reconstruction_holds_drone_requests_without_a_sensor_reference(tmp_path):
    """An unreadable sensor reference holds the drone requests and keeps the run alive."""
    requests = _reconstruction_requests(tmp_path)

    statuses = {
        entry["status"]
        for request in requests
        for entry in request.get("route_intervals", {}).values()
    }
    assert statuses == {"sensor_reference_unavailable"}


def _publication_run(tmp_path, monkeypatch, instance, *, range_status):
    """Materialize the publication asset for one approved, already copied splat."""
    from dagster import materialize
    from ingestion.dagster.splat import assets
    from ingestion.workflows import splat_publication

    approval = {
        "block": "P",
        "capture_date": "2026-07-24",
        "set_name": "drone-crossgrid",
        "splat_date": "2026-11-19",
        "sha256": "a" * 64,
        "bytes": 1024,
        "gaussians": 20,
        "patch_count": 2,
        "source_key": "IHV/DERIVED/SPLAT/test/splat.ply",
        "source_etag": '"source-etag"',
        "reason": "We approved this composition after review.",
    }
    registry = tmp_path / "approved_splats.json"
    registry.write_text(json.dumps({"schema_version": 1, "approvals": [approval]}))
    client = Mock()
    client.head_object.return_value = {"ContentLength": 1024, "Metadata": {"sha256": "a" * 64}}
    monkeypatch.setattr(assets, "s3_client", lambda profile: client)

    def open_public(request, *, timeout):
        if isinstance(request, str):
            return BytesIO(client.put_object.call_args.kwargs["Body"])
        response = BytesIO(b"ply\n")
        response.status = range_status
        response.headers = {"Content-Range": "bytes 0-3/1024"}
        return response

    monkeypatch.setattr(splat_publication, "urlopen", open_public)
    result = materialize(
        [assets.map_splat_04_publication],
        run_config={
            "ops": {
                "map_splat_04_publication": {
                    "config": {
                        "approvals_registry_path": str(registry),
                        "public_endpoint": "https://example.invalid",
                    }
                }
            }
        },
        instance=instance,
        tags={"splat/output-root": str(tmp_path / "out")},
        raise_on_error=False,
    )
    return result, tmp_path / "out" / result.run_id / "publication.json"


def test_dagster_publication_lists_an_approval_after_its_public_receipt(tmp_path, monkeypatch):
    """The asset lists the receipt that the public read returned."""
    with DagsterInstance.ephemeral() as instance:
        result, path = _publication_run(tmp_path, monkeypatch, instance, range_status=206)
        assert result.success
    report = json.loads(path.read_text())
    key = "IHV/SORTED/BLOCKS/P/2026-07-24/splat/drone-crossgrid/" + "a" * 64 + "/splat.ply"
    assert [receipt["object_key"] for receipt in report["published"]] == [key]
    assert report["execution_status"] == "published"
    assert report["approvals_registry_path"].endswith("approved_splats.json")


def test_dagster_publication_failure_keeps_its_report(tmp_path, monkeypatch):
    """A failed public read fails the step after the report records the error."""
    with DagsterInstance.ephemeral() as instance:
        result, path = _publication_run(tmp_path, monkeypatch, instance, range_status=200)
        assert not result.success
        event = next(event for event in result.get_step_failure_events())
        assert "1 of 1 approved splats" in event.event_specific_data.error.message
    report = json.loads(path.read_text())
    assert report["published"] == []
    assert "unsigned range read" in report["failed"][0]["error"]

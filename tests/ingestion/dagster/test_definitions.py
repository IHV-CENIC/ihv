"""Regression coverage for optional Dagster definitions assembly."""

from __future__ import annotations

import pytest

from tests.support.map_ingestion_dagster_test_support import (
    dagster_instance_config,
    load_optional_dagster_definitions,
)


def test_dagster_definitions_are_available_when_dagster_is_installed() -> None:
    """Keep Dagster optional for tests while validating the definitions entrypoint."""

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

    assert definitions.resolve_job_def("standalone_validation_reports_job") is not None
    assert definitions.resolve_job_def("operator_review_table_job") is not None
    assert definitions.resolve_job_def("operator_review_actions_job") is not None
    assert definitions.resolve_job_def("operator_sorted_mismatch_corrections_job") is not None
    assert (
        definitions.resolve_job_def("standalone_sorted_media_metadata_report_job") is not None
    )
    assert definitions.resolve_job_def("standalone_cluster_smoke_job") is not None
    assert definitions.resolve_job_def("map_ingestion_production_pipeline_job") is not None
    assert definitions.resolve_job_def("map_sorted_odm_pipeline_job") is not None
    assert definitions.resolve_job_def("map_sorted_extractor_job") is not None
    assert definitions.resolve_job_def("map_orthophoto_review_backfill_job") is not None
    assert definitions.resolve_job_def("map_orthophoto_visual_review_job") is not None
    assert definitions.resolve_job_def("map_direct_odm_batch_job") is not None
    assert definitions.resolve_job_def("map_direct_odm_rerun_job") is not None
    assert definitions.resolve_job_def("map_direct_odm_retry_job") is not None
    assert definitions.resolve_job_def("map_direct_odm_promote_job") is not None
    assert definitions.resolve_job_def("map_direct_odm_requeue_publication_job") is not None
    assert definitions.resolve_job_def("map_reflectance_scale_job") is not None
    assert definitions.resolve_job_def("map_reflectance_verify_job") is not None
    job_names = {job.name for job in definitions.get_repository_def().get_all_jobs()}
    assert "map_unsorted_media_intake_job" not in job_names
    assert "map_register_sorted_media_scan_job" not in job_names
    assert "map_ingestion_pipeline_job" not in job_names
    assert "map_ingestion_production_reports_job" not in job_names
    assert "map_validation_reports_job" not in job_names
    assert "map_unsorted_media_review_table_job" not in job_names
    assert "map_unsorted_media_review_actions_job" not in job_names
    assert "map_sorted_media_metadata_report_job" not in job_names
    assert "map_ingestion_cluster_smoke_job" not in job_names


def test_dagster_schedules_default_to_running_when_available() -> None:
    """Scheduled cluster reports should survive fresh Dagster instance state."""

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

    repo = definitions.get_repository_def()
    statuses = {
        schedule.name: getattr(schedule.default_status, "name", None)
        for schedule in repo.schedule_defs
    }
    cron_schedules = {schedule.name: schedule.cron_schedule for schedule in repo.schedule_defs}
    assert statuses["operator_review_table_schedule"] == "RUNNING"
    assert statuses["standalone_sorted_media_metadata_schedule"] == "RUNNING"
    assert statuses["map_direct_odm_batch_schedule"] == "RUNNING"
    assert statuses["map_orthophoto_review_backfill_schedule"] == "RUNNING"
    assert cron_schedules["operator_review_table_schedule"] == "0 4 * * *"
    assert cron_schedules["standalone_sorted_media_metadata_schedule"] == "0 3 * * *"
    assert cron_schedules["map_direct_odm_batch_schedule"] == "*/10 * * * *"
    assert cron_schedules["map_orthophoto_review_backfill_schedule"] == "20 * * * *"
    sensors = {sensor.name: sensor for sensor in repo.sensor_defs}
    retry = sensors["media_report_launch_retry_sensor"]
    assert getattr(retry.default_status, "name", None) == "RUNNING"
    assert {target.job_name for target in retry.targets} == {
        "operator_review_table_job",
        "standalone_sorted_media_metadata_report_job",
    }


@pytest.mark.parametrize(
    ("job_name", "requests", "limits"),
    [
        (
            "map_direct_odm_batch_job",
            {"cpu": "1", "memory": "4Gi"},
            {"cpu": "1200m", "memory": "4608Mi"},
        ),
        (
            "map_direct_odm_rerun_job",
            {"cpu": "1", "memory": "4Gi"},
            {"cpu": "1200m", "memory": "4608Mi"},
        ),
        (
            "map_direct_odm_retry_job",
            {"cpu": "1", "memory": "4Gi"},
            {"cpu": "1200m", "memory": "4608Mi"},
        ),
        (
            "map_direct_odm_promote_job",
            {"cpu": "1", "memory": "4Gi"},
            {"cpu": "1200m", "memory": "4608Mi"},
        ),
        (
            "map_direct_odm_requeue_publication_job",
            {"cpu": "1", "memory": "4Gi"},
            {"cpu": "1200m", "memory": "4608Mi"},
        ),
        (
            "map_reflectance_scale_job",
            {"cpu": "1", "memory": "2Gi"},
            {"cpu": "1200m", "memory": "3Gi"},
        ),
        (
            "map_reflectance_verify_job",
            {"cpu": "1", "memory": "4Gi"},
            {"cpu": "1200m", "memory": "4608Mi"},
        ),
        (
            "standalone_cluster_smoke_job",
            {"cpu": "4", "memory": "16Gi"},
            {"cpu": "4", "memory": "16Gi"},
        ),
        (
            "map_orthophoto_review_backfill_job",
            {"cpu": "1", "memory": "2Gi"},
            {"cpu": "1200m", "memory": "2400Mi"},
        ),
        (
            "map_orthophoto_visual_review_job",
            {"cpu": "1", "memory": "2Gi"},
            {"cpu": "1200m", "memory": "2400Mi"},
        ),
    ],
)
def test_run_job_uses_its_own_resource_budget(
    monkeypatch: pytest.MonkeyPatch,
    job_name: str,
    requests: dict[str, str],
    limits: dict[str, str],
) -> None:
    """Apply the direct ODM resource override through the real Kubernetes launcher."""
    from dagster._core.storage.dagster_run import DagsterRun
    from dagster_k8s.job import construct_dagster_k8s_job
    from dagster_k8s.launcher import K8sRunLauncher

    definitions = load_optional_dagster_definitions()
    assert definitions is not None
    config = dagster_instance_config()["run_launcher"]["config"]
    monkeypatch.setattr("dagster_k8s.launcher.load_kubernetes_config", lambda **_: None)
    launcher = K8sRunLauncher(**config)
    job_def = definitions.resolve_job_def(job_name)
    context = launcher.get_container_context_for_run(
        DagsterRun(job_name=job_name, tags=job_def.run_tags)
    )
    job = construct_dagster_k8s_job(
        job_config=context.get_k8s_job_config(job_image=None, run_launcher=launcher),
        args=None,
        job_name="run-resource-test",
        user_defined_k8s_config=context.run_k8s_config,
    )

    assert job.spec.template.spec.containers[0].resources.requests == requests
    assert job.spec.template.spec.containers[0].resources.limits == limits
    assert job.spec.active_deadline_seconds == 43200
    assert job.spec.template.spec.service_account_name == "map-dagster"


def test_direct_odm_schedule_guard_queries_all_nonterminal_runs() -> None:
    """Do not launch overlapping direct-ODM batches while a prior run is blocked."""

    import dagster
    from ingestion.dagster.jobs import schedules

    class _Instance:
        def __init__(self) -> None:
            self.filters = None

        def get_runs_count(self, filters) -> int:
            self.filters = filters
            return 1

    instance = _Instance()

    assert schedules._direct_odm_batch_has_active_run(instance) is True
    assert instance.filters.job_name == "map_direct_odm_batch_job"
    assert set(instance.filters.statuses) == {
        status
        for status in dagster.DagsterRunStatus
        if status
        not in {
            dagster.DagsterRunStatus.SUCCESS,
            dagster.DagsterRunStatus.FAILURE,
            dagster.DagsterRunStatus.CANCELED,
        }
    }


def test_dagster_assets_are_split_into_operator_groups() -> None:
    """The asset UI should not put every operator action in the default group."""

    definitions = load_optional_dagster_definitions()
    if definitions is None:
        return

    asset_graph = definitions.get_repository_def().asset_graph
    groups = {
        group: {key.to_user_string() for key in asset_graph.asset_keys_for_group(group)}
        for group in asset_graph.all_group_names
    }
    assert "default" not in groups
    assert "validation_reports" not in groups
    assert "cluster_smoke" not in groups
    assert "operator_guide" not in groups
    assert groups["operator_review"] == {
        "operator_review_actions",
        "operator_sorted_mismatch_corrections",
        "operator_review_table",
        "operator_review_unsorted_intake",
    }
    assert groups["standalone_sorted_media"] == {
        "standalone_sorted_media_metadata_report",
        "standalone_sorted_media_registration",
    }
    assert groups["standalone_validation"] == {"standalone_validation_reports_summary"}
    assert groups["standalone_smoke"] == {"standalone_cluster_smoke_summary"}
    assert groups["direct_odm_batch"] == {"map_direct_odm_batch"}
    assert groups["orthophoto_review"] == {"map_orthophoto_review_backfill"}
    assert groups["reflectance_calibration"] == {
        "map_reflectance_scale",
        "map_reflectance_verify",
    }
    assert groups["production_pipeline"] == {
        "map_ingestion_01_unsorted_intake",
        "map_ingestion_02_spatial_classification",
        "map_ingestion_03_asset_organization",
        "map_ingestion_04_derivative_planning",
        "map_ingestion_05_storage_locations",
        "map_ingestion_06_stac_registration",
        "map_ingestion_07_publish_decision",
        "map_ingestion_08_pipeline_summary",
    }


@pytest.mark.parametrize("exists", [True, False])
def test_direct_odm_schedule_uses_worker_approval_probe(monkeypatch, tmp_path, exists):
    """Remote approval gates scheduling while worker approval creation stays disabled."""
    import dagster
    from ingestion.dagster.jobs import schedules

    definitions = load_optional_dagster_definitions()
    schedule = definitions.resolve_schedule_def("map_direct_odm_batch_schedule")
    paths = []

    def probe(path):
        paths.append(path)
        return exists

    monkeypatch.setattr(schedules, "approval_manifest_exists", probe)
    monkeypatch.setattr(schedules, "_direct_odm_batch_has_active_run", lambda _: False)
    with dagster.DagsterInstance.local_temp(str(tmp_path)) as instance:
        result = schedule.evaluate_tick(dagster.build_schedule_context(instance=instance))
    assert paths == [schedules._DIRECT_ODM_BATCH_DEFAULTS["approval_manifest_path"]]
    if exists:
        assert len(result.run_requests) == 1
        config = result.run_requests[0].run_config["ops"]["map_direct_odm_batch"]["config"]
        assert config["create_approval"] is False
        assert config["submit"] is True
    else:
        assert not result.run_requests
        assert "explicit direct-ODM approval" in result.skip_message


def test_direct_odm_schedule_surfaces_unavailable_approval_storage(monkeypatch, tmp_path):
    """Storage failures remain visible and cannot produce a run request."""
    import dagster
    from ingestion.dagster.jobs import schedules

    definitions = load_optional_dagster_definitions()
    schedule = definitions.resolve_schedule_def("map_direct_odm_batch_schedule")

    def unavailable(_path):
        raise RuntimeError("Approval storage is unavailable.")

    monkeypatch.setattr(schedules, "approval_manifest_exists", unavailable)
    monkeypatch.setattr(schedules, "_direct_odm_batch_has_active_run", lambda _: False)
    from dagster._core.errors import ScheduleExecutionError

    with dagster.DagsterInstance.local_temp(str(tmp_path)) as instance:
        with pytest.raises(ScheduleExecutionError) as error:
            schedule.evaluate_tick(dagster.build_schedule_context(instance=instance))
    assert str(error.value.__cause__) == "Approval storage is unavailable."

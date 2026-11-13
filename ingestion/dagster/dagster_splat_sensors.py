"""Trigger 3DGS planning after incoming or sorted report materializations."""

from __future__ import annotations

from typing import Any

from dagster import (  # type: ignore[import-not-found]
    AssetKey,
    DefaultSensorStatus,
    RunRequest,
    SkipReason,
    asset_sensor,
)

from ingestion.dagster.dagster_splat_assets import history_report_path


def build_splat_sensors(job: Any) -> list[Any]:
    """Build plan-only sensors with stable event keys and no compute submission."""

    def build(name, asset_name):
        @asset_sensor(
            name=name,
            asset_key=AssetKey(asset_name),
            job=job,
            default_status=DefaultSensorStatus.RUNNING,
        )
        def capture_report_sensor(context, asset_event):
            materialization = asset_event.asset_materialization
            metadata = materialization.metadata if materialization else {}
            published = metadata.get("s3_reports")
            published_paths = published.value if published else {}
            output = metadata.get("output_path")
            path = published_paths.get("sorted_metadata") or (output.value if output else "")
            if not path:
                yield SkipReason("Capture materialization has no report path")
                return
            paths = [str(path)]
            history = history_report_path()
            if asset_name == "map_ingestion_04_derivative_planning" and history not in paths:
                paths.insert(0, history)
            yield RunRequest(
                run_key=f"{name}:{asset_event.run_id}:{asset_event.timestamp}",
                run_config={
                    "ops": {"map_splat_01_discovery": {"config": {"report_paths": paths}}}
                },
                tags={
                    "splat/trigger-asset": asset_name,
                    "splat/source-run": asset_event.run_id or "",
                },
            )

        return capture_report_sensor

    return [
        build("map_splat_incoming_sensor", "map_ingestion_04_derivative_planning"),
        build("map_splat_sorted_sensor", "standalone_sorted_media_metadata_report"),
    ]


__all__ = ["build_splat_sensors"]

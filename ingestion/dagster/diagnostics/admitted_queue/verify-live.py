import hashlib
import json
from pathlib import Path
from dagster import DagsterInstance, DagsterRunStatus, RunsFilter
from ingestion.dagster import dagster_report_queue as queue
from ingestion.dagster import dagster_report_coordination as coordination

if queue.__file__ is None or coordination.__file__ is None:
    raise ValueError("Queue runtime modules have no source paths")
source_paths = [Path(queue.__file__), Path(coordination.__file__)]

with DagsterInstance.get() as instance:
    runs = instance.get_runs(
        filters=RunsFilter(
            statuses=[
                DagsterRunStatus.QUEUED,
                DagsterRunStatus.STARTING,
                DagsterRunStatus.STARTED,
            ]
        )
    )
    reports = [
        {
            "run_id": r.run_id,
            "status": r.status.value,
            "waiting_inventory": r.tags.get(queue.WAIT_TAG),
            "start_deadline": r.tags.get("ihv/media-report-start-deadline"),
        }
        for r in runs
        if r.job_name in queue.REPORT_JOBS
    ]
    print(
        json.dumps(
            {
                "reports": reports,
                "run_slot_wait_seconds": getattr(queue, "RUN_SLOT_WAIT_SECONDS", None),
                "source_hashes": {
                    path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in source_paths
                },
            }
        )
    )

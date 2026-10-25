"""Report queue state, deployment class, and live ticket ownership without credentials."""

import json
from dagster import DagsterInstance, RunsFilter, DagsterRunStatus
from ingestion.dagster.dagster_report_queue import report_lock_store, WAIT_TAG, TOKEN_TAG
from kubernetes import config, client

config.load_incluster_config()
with DagsterInstance.get() as instance:
    runs = instance.get_runs(
        filters=RunsFilter(
            job_name="operator_review_table_job",
            statuses=[
                DagsterRunStatus.QUEUED,
                DagsterRunStatus.STARTING,
                DagsterRunStatus.STARTED,
            ],
        ),
        limit=5,
    )
    rows = []
    for run in runs:
        pods = (
            client.CoreV1Api()
            .list_namespaced_pod("ihv-cenic", label_selector=f"dagster/run-id={run.run_id}")
            .items
        )
        pod_names = []
        for pod in pods:
            assert pod.metadata is not None and pod.metadata.name
            pod_names.append(pod.metadata.name)
        rows.append(
            {
                "run_id": run.run_id,
                "status": run.status.value,
                "waiting_inventory": run.tags.get(WAIT_TAG),
                "token": run.tags.get(TOKEN_TAG),
                "pods": pod_names,
            }
        )
    print(
        json.dumps(
            {
                "coordinator": type(instance.run_coordinator).__name__,
                "runs": rows,
                "tickets": [
                    {k: p.get(k) for k in ["token", "owner", "operation", "expires_at"]}
                    for p in report_lock_store().list()
                ],
            }
        )
    )

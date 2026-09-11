"""Submit one regeneration through the deployed inventory admission coordinator."""

import argparse
import json
import requests
from dagster import DagsterInstance, RunsFilter, DagsterRunStatus
from ingestion.dagster.dagster_defs import load_definitions
from ingestion.dagster.dagster_report_queue import MediaReportRunCoordinator


def main(argv: list[str] | None = None) -> int:
    """Preview regeneration of a selected run or submit it with --apply."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--location", default="map_ingestion")
    parser.add_argument("--repository", default="__repository__")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    with DagsterInstance.get() as instance:
        assert isinstance(instance.run_coordinator, MediaReportRunCoordinator)
        assert "media_report_queue_sensor" in [s.name for s in load_definitions().sensors]
        old = instance.get_run_by_id(args.run_id)
        if old is None:
            parser.error(f"Run not found: {args.run_id}")
        active = instance.get_runs(
            filters=RunsFilter(
                job_name=old.job_name,
                statuses=[
                    DagsterRunStatus.QUEUED,
                    DagsterRunStatus.STARTING,
                    DagsterRunStatus.STARTED,
                ],
            )
        )
        if active:
            print(json.dumps({"existing_active": [r.run_id for r in active]}))
        else:
            params = {
                "selector": {
                    "repositoryLocationName": args.location,
                    "repositoryName": args.repository,
                    "jobName": old.job_name,
                },
                "runConfigData": json.loads(json.dumps(old.run_config)),
                "executionMetadata": {
                    "tags": [{"key": "ihv/regenerates_run", "value": old.run_id}]
                },
            }
            if not args.apply:
                print(json.dumps({"apply": False, "execution_params": params}))
                return 0
            query = (
                "mutation($p:ExecutionParams!){launchRun(executionParams:$p){__typename ... on"
                " LaunchRunSuccess{run{runId status}} ... on PythonError{message stack} ... on"
                " RunConfigValidationInvalid{errors{message}}}}"
            )
            response = requests.post(
                "http://localhost:3000/graphql",
                json={"query": query, "variables": {"p": params}},
                timeout=60,
            )
            response.raise_for_status()
            result = response.json()
            print(json.dumps(result))
            assert (
                result.get("data", {}).get("launchRun", {}).get("__typename")
                == "LaunchRunSuccess"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

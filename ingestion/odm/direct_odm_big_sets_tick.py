"""Advance only the new Big mission through the existing Dagster job and quality gates."""

from pathlib import Path
from typing import Any
import json
import urllib.request

APPROVAL = Path("/var/lib/map-ingestion/reports/big-sets-20261027-r2/approval.json")
URL = "http://map-dagster-webserver:3000/graphql"
ROOT = "/var/lib/map-ingestion/reports/big-sets-20261027-r2"


def request(query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    """Send a GraphQL request and read one bounded Dagster response."""
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
        req, timeout=30
    ) as response:
        raw = response.read(1024**2 + 1)
    if len(raw) > 1024**2:
        raise RuntimeError("Dagster response exceeds bound")
    result = json.loads(raw)
    if result.get("errors"):
        raise RuntimeError("Dagster query failed")
    return result["data"]


def run_config() -> dict[str, Any]:
    """Build the existing Dagster configuration for the scoped approval."""
    return {
        "ops": {
            "map_direct_odm_batch": {
                "config": {
                    "approval_manifest_path": str(APPROVAL),
                    "approved_by": "Joseph Ording",
                    "create_approval": False,
                    "metadata_report_path": ROOT + "/metadata-report.json",
                    "report_root": ROOT,
                    "store_kind": "live",
                    "store_root": ROOT + "/catalog",
                    "submit": True,
                    "titiler_url": "http://map-titiler.ihv-cenic.svc:8000",
                }
            }
        }
    }


def main() -> None:
    """Submit the approved mission when no direct ODM run is active."""
    if not APPROVAL.is_file():
        print(json.dumps({"status": "awaiting_verified_preflight_activation"}))
        return
    manifest = json.loads(APPROVAL.read_text())
    entries = manifest.get("candidates", [])
    if (
        len(entries) != 1
        or entries[0]["dataset_id"] != "drone-multispectral-20260925-mission-big-1-4-20260925"
    ):
        raise RuntimeError("unexpected scoped approval identity")
    state = entries[0]["execution"]["state"]
    if state in {"completed", "failed"}:
        print(json.dumps({"status": "terminal", "state": state}))
        return
    active = request(
        'query BigBatchActive {runsOrError(filter:{pipelineName:"map_direct_odm_batch_job",'
        "statuses:[CANCELING,MANAGED,NOT_STARTED,QUEUED,STARTED,STARTING]},limit:21)"
        "{__typename ... on Runs{count results{runId status}}}}"
    )["runsOrError"]
    if active.get("__typename") != "Runs":
        raise RuntimeError("Dagster active-run read unavailable")
    if active["count"]:
        print(
            json.dumps(
                {"status": "waiting_for_existing_direct_odm_run", "count": active["count"]}
            )
        )
        return
    config = run_config()
    params = {
        "selector": {
            "repositoryLocationName": "map_ingestion",
            "repositoryName": "__repository__",
            "pipelineName": "map_direct_odm_batch_job",
        },
        "runConfigData": config,
        "mode": "default",
        "executionMetadata": {"tags": [{"key": "ihv/batch", "value": "big-sets-20261027"}]},
    }
    result = request(
        "mutation($p:ExecutionParams!){launchRun(executionParams:$p){__typename "
        "... on LaunchRunSuccess{run{runId status}} ... on PythonError{message} "
        "... on RunConfigValidationInvalid{errors{message}}}}",
        {"p": params},
    )["launchRun"]
    if result.get("__typename") != "LaunchRunSuccess":
        raise RuntimeError("scoped Dagster launch failed: " + json.dumps(result))
    print(
        json.dumps({"status": "launched", "batch": "big-sets-20261027", "run": result["run"]}),
        flush=True,
    )


if __name__ == "__main__":
    main()

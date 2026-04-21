#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def _load_run_text_command():
    repo_root = Path(__file__).resolve().parents[1]
    mcp_src = repo_root / "mcp" / "src"
    for path in (str(repo_root), str(mcp_src)):
        if path not in sys.path:
            sys.path.insert(0, path)

    from ihv.subprocess_helpers import run_text_command

    return run_text_command


run_text_command = _load_run_text_command()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clone a failed Kubernetes Job into a new Job name for retry."
    )
    parser.add_argument("source_job", help="Existing Job name to clone")
    parser.add_argument("new_job", help="New Job name to create")
    parser.add_argument(
        "--namespace",
        default="default",
        help="Kubernetes namespace containing the Job",
    )
    parser.add_argument(
        "--backoff-limit",
        type=int,
        default=None,
        help="Optional override for spec.backoffLimit on the cloned Job",
    )
    return parser.parse_args()


def load_job(namespace: str, source_job: str) -> dict:
    result = run_text_command(
        ["kubectl", "-n", namespace, "get", "job", source_job, "-o", "json"],
        check=True,
    )
    return json.loads(result.stdout)


def sanitize_job(job: dict, new_job: str, backoff_limit: int | None) -> dict:
    job.pop("status", None)

    metadata = job.setdefault("metadata", {})
    for key in (
        "creationTimestamp",
        "deletionTimestamp",
        "deletionGracePeriodSeconds",
        "generation",
        "managedFields",
        "resourceVersion",
        "selfLink",
        "uid",
    ):
        metadata.pop(key, None)
    metadata["name"] = new_job

    metadata_labels = metadata.setdefault("labels", {})
    for key in ("controller-uid", "batch.kubernetes.io/controller-uid"):
        metadata_labels.pop(key, None)
    metadata_labels["job-name"] = new_job
    metadata_labels["batch.kubernetes.io/job-name"] = new_job

    spec = job.setdefault("spec", {})
    spec.pop("selector", None)
    if backoff_limit is not None:
        spec["backoffLimit"] = backoff_limit

    template = spec.setdefault("template", {})
    template_metadata = template.setdefault("metadata", {})
    template_labels = template_metadata.setdefault("labels", {})
    for key in ("controller-uid", "batch.kubernetes.io/controller-uid"):
        template_labels.pop(key, None)
    template_labels["job-name"] = new_job
    template_labels["batch.kubernetes.io/job-name"] = new_job

    return job


def create_job(namespace: str, job: dict) -> None:
    run_text_command(
        ["kubectl", "-n", namespace, "create", "-f", "-"],
        check=True,
        input_text=json.dumps(job),
    )


def main() -> int:
    args = parse_args()
    try:
        job = load_job(args.namespace, args.source_job)
        job = sanitize_job(job, args.new_job, args.backoff_limit)
        create_job(args.namespace, job)
    except subprocess.CalledProcessError as exc:
        if exc.stderr:
            sys.stderr.write(exc.stderr)
        return exc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

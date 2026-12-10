#!/usr/bin/env python3
"""Clone a failed Kubernetes Job into a new Job name for manual retry.

Usage:
    python -m k8s.jobs.retry_k8s_job <job-name> <new-job> [--namespace NS]

Reads the existing Job spec, strips cluster-managed fields, and submits a
fresh Job under a new name so the failed run can be replayed without editing
the manifest by hand.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import json
import subprocess
import sys

from common.io import kubectl


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for the job retry CLI.

    Args:
        argv: Optional explicit argument vector to parse instead of process-level ``sys.argv``.

    Returns:
        The populated argparse namespace for the retry command.
    """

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
    return parser.parse_args(argv)


def load_job(namespace: str, source_job: str) -> dict:
    """Fetch the current JSON manifest for an existing Kubernetes Job.

    Args:
        namespace: Namespace containing the source Job.
        source_job: Existing Job name to clone.

    Returns:
        The decoded Job manifest returned by ``kubectl``.

    Raises:
        kubectl.KubectlError: If ``kubectl get job`` exits with an error. ``main`` turns it
            into the command's exit status.
    """

    return kubectl.run_json("get", "job", source_job, "-o", "json", namespace=namespace)


def sanitize_job(job: dict, new_job: str, backoff_limit: int | None) -> dict:
    """Strip cluster-managed fields and retarget a Job manifest for re-submission.

    Args:
        job: Decoded source Job manifest.
        new_job: Name to assign to the cloned Job.
        backoff_limit: Optional ``spec.backoffLimit`` override.

    Returns:
        The sanitized manifest ready to send back to Kubernetes.
    """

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
    """Submit a sanitized Job manifest to Kubernetes.

    Args:
        namespace: Namespace where the cloned Job should be created.
        job: Sanitized Job manifest to pipe into ``kubectl create``.

    Raises:
        kubectl.KubectlError: If ``kubectl create`` exits with an error. ``main`` turns it into
            the command's exit status.
    """

    kubectl.run("create", "-f", "-", namespace=namespace, input_text=json.dumps(job))


def main(argv: Sequence[str] | None = None) -> int:
    """Clone the requested Job and return a shell-friendly exit code.

    Args:
        argv: Optional explicit argument vector to parse instead of process-level ``sys.argv``.

    Returns:
        ``0`` when the cloned Job is created successfully, otherwise the underlying ``kubectl``
        exit code.
    """

    args = parse_args(argv)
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

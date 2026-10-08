"""Require a completed matching schema Job before changing field-capture Pods."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
from typing import Any

import yaml


def _matches(expected: Any, actual: Any) -> bool:
    """Compare explicit settings while allowing Kubernetes default fields."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _matches(value, actual[key]) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(_matches(left, right) for left, right in zip(expected, actual))
        )
    return type(expected) is type(actual) and expected == actual


def verify_completed_migration(
    expected: dict[str, Any], actual: dict[str, Any], namespace: str
) -> None:
    """Reject unfinished Jobs or mismatched migration images, trust, and settings."""
    pod = expected["spec"]["template"]["spec"]
    container = pod["containers"][0]
    if (
        expected.get("kind") != "Job"
        or not re.fullmatch(r".+@sha256:[0-9a-f]{64}", container["image"])
        or container["command"] != ["python", "-m", "map.field_capture.migrate"]
        or expected["spec"].get("backoffLimit") != 0
        or pod.get("restartPolicy") != "Never"
    ):
        raise ValueError("Field-capture migration manifest is invalid")
    if (
        actual.get("kind") != "Job"
        or actual["metadata"].get("namespace") != namespace
        or actual["metadata"].get("deletionTimestamp")
        or not _matches(expected["spec"], actual.get("spec"))
    ):
        raise ValueError("Field-capture migration Job does not match the release")
    actual_pod = actual["spec"]["template"]["spec"]
    actual_container = actual_pod["containers"][0]
    if (
        actual_pod.get("initContainers")
        or actual_container.get("args", []) != container.get("args", [])
        or actual_container.get("workingDir", "/workspace")
        != container.get("workingDir", "/workspace")
    ):
        raise ValueError("Field-capture migration invocation does not match the release")
    status = actual.get("status", {})
    conditions = {item["type"]: item["status"] for item in status.get("conditions", [])}
    if (
        conditions.get("Complete") != "True"
        or conditions.get("Failed") == "True"
        or status.get("succeeded") != 1
        or status.get("active", 0)
        or status.get("failed", 0)
    ):
        raise ValueError("Field-capture migration Job has not completed successfully")


def main() -> None:
    """Read the existing Job without starting or retrying a migration."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument("--namespace", default="ihv-cenic")
    args = parser.parse_args()
    result = subprocess.run(
        [
            "kubectl",
            "--request-timeout=15s",
            "-n",
            args.namespace,
            "get",
            "job",
            args.job,
            "-o",
            "json",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    verify_completed_migration(
        yaml.safe_load(args.manifest.read_text()), json.loads(result.stdout), args.namespace
    )
    print("Field-capture migration Job matches the release and completed successfully")


if __name__ == "__main__":
    main()

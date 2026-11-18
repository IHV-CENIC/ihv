"""Reject unsafe field-capture migration prerequisites before deployment."""

from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
import yaml

from map.scripts.verify_field_capture_migration import verify_completed_migration


def completed_job() -> tuple[dict[str, Any], dict[str, Any]]:
    """Return a rendered release and its completed admitted Job."""
    expected = yaml.safe_load(
        Path("map/k8s/field-capture-schema-migration.yaml")
        .read_text()
        .replace("__MAP_FIELD_CAPTURE_IMAGE__", "registry/api@sha256:" + "a" * 64)
    )
    actual = deepcopy(expected)
    actual["metadata"]["name"] = "map-field-capture-schema-release-1"
    actual["metadata"]["uid"] = "owned-job"
    actual["spec"]["completions"] = 1
    actual["spec"]["parallelism"] = 1
    actual["spec"]["template"]["spec"]["volumes"][0]["secret"]["defaultMode"] = 420
    actual["status"] = {
        "succeeded": 1,
        "conditions": [{"type": "Complete", "status": "True"}],
    }
    return expected, actual


def test_completed_release_allows_admission_defaults() -> None:
    """Kubernetes defaults do not prevent reuse of the same completed Job."""
    expected, actual = completed_job()
    verify_completed_migration(expected, actual, "ihv-cenic")
    verify_completed_migration(expected, actual, "ihv-cenic")


@pytest.mark.parametrize(
    "failure",
    [
        "unfinished",
        "failed",
        "deleting",
        "namespace",
        "image",
        "command",
        "trust",
        "ca",
        "args",
        "working_directory",
        "init_container",
    ],
)
def test_release_rejects_unsafe_or_unfinished_job(failure: str) -> None:
    """Changed trust, migration code, or Job state must block deployment."""
    expected, actual = completed_job()
    container = actual["spec"]["template"]["spec"]["containers"][0]
    if failure == "unfinished":
        actual["status"] = {"active": 1}
    elif failure == "failed":
        actual["status"]["conditions"].append({"type": "Failed", "status": "True"})
    elif failure == "deleting":
        actual["metadata"]["deletionTimestamp"] = "2026-10-07T20:00:00Z"
    elif failure == "namespace":
        actual["metadata"]["namespace"] = "another-tenant"
    elif failure == "image":
        container["image"] = "registry/api@sha256:" + "b" * 64
    elif failure == "command":
        container["command"] = ["true"]
    elif failure == "trust":
        next(e for e in container["env"] if e["name"] == "PGSSLMODE")["value"] = "require"
    elif failure == "ca":
        actual["spec"]["template"]["spec"]["volumes"][0]["secret"]["items"] = []
    elif failure == "args":
        container["args"] = ["different-invocation"]
    elif failure == "working_directory":
        container["workingDir"] = "/different-source"
    else:
        actual["spec"]["template"]["spec"]["initContainers"] = [
            {"name": "unexpected", "image": container["image"], "command": ["true"]}
        ]
    with pytest.raises(ValueError):
        verify_completed_migration(expected, actual, "ihv-cenic")


def test_stack_checks_completed_migration_before_mutations() -> None:
    """The stack helper observes a Job before migration or manifest application."""
    script = Path("map/scripts/deploy_map_stack.sh").read_text()
    check = script.index("-m map.scripts.verify_field_capture_migration")
    assert check < script.index("-m k8s.migrations.sensor_migration_deploy")
    assert check < script.index('"$repo_root/map/scripts/deploy_titiler.sh"')
    assert check < script.index('apply -f "$rendered_field_capture_manifest"')

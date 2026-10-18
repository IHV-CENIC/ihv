"""Keep the sorter credential repair separate from its notification runtime."""

from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("template", ["sort-unsorted-job.yaml", "sort-unsorted-cronjob.yaml"])
def test_sorter_installs_only_the_repaired_credential_wrapper(template: str) -> None:
    """Patch the upload wrapper without replacing shared notification helpers."""
    document = yaml.safe_load((ROOT / "mcp/k8s" / template).read_text())
    job = document["spec"].get("jobTemplate", document)
    pod = job["spec"]["template"]["spec"]
    installers = pod["initContainers"]
    assert [container["name"] for container in installers[:2]] == [
        "install-runtime-scripts",
        "secure-rclone-failure-wrapper",
    ]
    assert installers[0]["image"].endswith(
        "@sha256:97e52aa3487d8d65736c04cfc3f5b16022abc8572f5f5652839d99d500ae3113"
    )
    repair = installers[1]
    assert repair["image"].endswith(
        "@sha256:c6dfe4dcbad21efc83d4cd380dff887813c2b70f4e97340b3b97b6b3383571f6"
    )
    assert repair["command"] == ["/bin/sh", "-ec"]
    assert repair["args"] == [
        "cp /opt/ihv-runtime/k8s/run_with_rclone_failure_logging.sh "
        "/runtime/k8s/run_with_rclone_failure_logging.sh"
    ]
    assert repair["resources"] == installers[0]["resources"]
    assert repair["securityContext"] == installers[0]["securityContext"]
    assert repair["volumeMounts"] == [{"name": "scripts-volume", "mountPath": "/runtime"}]
    assert "envFrom" not in repair
    assert pod["containers"][0]["command"][0] == (
        "/scripts/k8s/run_with_rclone_failure_logging.sh"
    )

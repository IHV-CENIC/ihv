"""Keep credentials out of the sorter init containers during runtime qualification."""

from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("template", "sender_digest"),
    [
        (
            "sort-unsorted-job.yaml",
            "93bb717c931e265ecba9b5664b216a2cf964643931682f5bcffd46c44bde3e21",
        ),
        (
            "sort-unsorted-cronjob.yaml",
            "93bb717c931e265ecba9b5664b216a2cf964643931682f5bcffd46c44bde3e21",
        ),
    ],
)
def test_sorter_keeps_wrapper_credentials_isolated(template: str, sender_digest: str) -> None:
    """Preserve the wrapper repair while the scheduled sender receives paired updates."""
    document = yaml.safe_load((ROOT / "ingestion/sorter/k8s" / template).read_text())
    job = document["spec"].get("jobTemplate", document)
    pod = job["spec"]["template"]["spec"]
    installers = pod["initContainers"]
    assert [container["name"] for container in installers[:2]] == [
        "install-runtime-scripts",
        "secure-rclone-failure-wrapper",
    ]
    assert installers[0]["image"].endswith("@sha256:" + sender_digest)
    repair = installers[1]
    assert repair["image"].endswith(
        "@sha256:93bb717c931e265ecba9b5664b216a2cf964643931682f5bcffd46c44bde3e21"
    )
    assert repair["command"] == ["/bin/sh", "-ec"]
    assert repair["args"] == [
        "cp /opt/ihv-runtime/k8s/failure_logging/run_with_rclone_failure_logging.sh "
        "/runtime/k8s/failure_logging/run_with_rclone_failure_logging.sh"
    ]
    assert repair["resources"] == installers[0]["resources"]
    assert repair["securityContext"] == installers[0]["securityContext"]
    assert repair["volumeMounts"] == [{"name": "scripts-volume", "mountPath": "/runtime"}]
    assert "envFrom" not in repair
    assert pod["containers"][0]["command"][0] == (
        "/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh"
    )

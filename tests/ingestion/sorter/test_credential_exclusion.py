"""Keep credentials out of the sorter init containers."""

from pathlib import Path

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("template", ["sort-unsorted-job.yaml", "sort-unsorted-cronjob.yaml"])
def test_sorter_keeps_wrapper_credentials_isolated(template: str) -> None:
    """Install the packaged rclone wrapper from one init container with no credentials."""
    document = yaml.safe_load((ROOT / "ingestion/deploy/sorter/k8s" / template).read_text())
    pod = pod_spec_of(document)
    [installer] = pod["initContainers"]
    assert installer["name"] == "install-runtime-scripts"
    assert installer["args"] == ["cp -R /opt/ihv-runtime/. /runtime/"]
    assert installer["volumeMounts"] == [{"name": "scripts-volume", "mountPath": "/runtime"}]
    assert "env" not in installer
    assert "envFrom" not in installer
    assert pod["containers"][0]["command"][0] == (
        "/scripts/k8s/failure_logging/run_with_rclone_failure_logging.sh"
    )

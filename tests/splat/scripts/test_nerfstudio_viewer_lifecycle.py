"""Exercise viewer ownership and empty Pod-list handling through the shell entrypoint."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest
import yaml
from tests.support.shell_script_test_support import write_executable


ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("running", [False, True])
def test_viewer_service_requires_running_pod_and_tracks_job(
    tmp_path: Path, running: bool
) -> None:
    """Do not create dangling Services, and let Job deletion collect valid Services."""
    kubectl = tmp_path / "kubectl"
    capture = tmp_path / "applied.yaml"
    write_executable(
        kubectl,
        "#!/usr/bin/env bash\n"
        'case " $* " in\n'
        '  *" get job "*) printf job-uid ;;\n'
        '  *" get pod "*) [[ "$*" == *"status.phase=Running"* ]] || exit 9; '
        '[[ "$VIEWER_TEST_RUNNING" == 1 ]] && printf pod/viewer; exit 0 ;;\n'
        '  *" apply "*) cat "${@: -1}" > "$VIEWER_TEST_CAPTURE" ;;\n'
        "  *) exit 8 ;;\n"
        "esac\n",
    )
    result = subprocess.run(
        ["bash", str(ROOT / "splat/scripts/expose_nerfstudio_viewer.sh"), "viewer-job"],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "K8S_NAMESPACE": "ihv-cenic",
            "VIEWER_TEST_RUNNING": str(int(running)),
            "VIEWER_TEST_CAPTURE": str(capture),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    if not running:
        assert result.returncode == 2
        assert not capture.exists()
        return
    assert result.returncode == 0, result.stderr
    service = yaml.safe_load(capture.read_text(encoding="utf-8"))
    assert service["metadata"]["ownerReferences"] == [
        {"apiVersion": "batch/v1", "kind": "Job", "name": "viewer-job", "uid": "job-uid"}
    ]
    assert service["spec"]["selector"] == {"job-name": "viewer-job"}

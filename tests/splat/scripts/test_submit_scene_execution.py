"""Guard direct scene-submission lifecycle owners and their stage ordering."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.shell_script_test_support import read_lines, run_shell


ROOT = Path(__file__).parents[3]
SCRIPT_ROOT = ROOT / "splat/scripts"
ENTRYPOINT = SCRIPT_ROOT / "submit_scene.sh"
LOCAL_OWNER = SCRIPT_ROOT / "submit_scene_local_execution.sh"
SERVER_OWNER = SCRIPT_ROOT / "submit_scene_server_execution.sh"
RENDER_OWNER = SCRIPT_ROOT / "submit_scene_rendering.sh"


def test_submit_scene_lifecycles_have_direct_owners() -> None:
    """Keep local and server functions out of the CLI composition root."""

    entrypoint_source = ENTRYPOINT.read_text(encoding="utf-8")
    owner_sources = {
        "local": LOCAL_OWNER.read_text(encoding="utf-8"),
        "server": SERVER_OWNER.read_text(encoding="utf-8"),
        "render": RENDER_OWNER.read_text(encoding="utf-8"),
    }
    functions_by_owner = {
        "local": (
            "submit_optional_staged_scene_job",
            "print_render_only_scene_output",
            "prepare_local_scene_job_state",
            "submit_local_scene_pipeline_jobs",
            "submit_local_scene_runner",
        ),
        "server": (
            "print_scene_runner_tracking_instructions",
            "apply_server_scene_manifests",
            "submit_server_scene_runner",
        ),
    }

    for owner_name, function_names in functions_by_owner.items():
        for function_name in function_names:
            definition = f"{function_name}()"
            assert definition in owner_sources[owner_name]
            assert definition not in entrypoint_source
            assert all(
                definition not in source
                for other_name, source in owner_sources.items()
                if other_name != owner_name
            )

    for filename in (
        "submit_scene_rendering.sh",
        "submit_scene_local_execution.sh",
        "submit_scene_server_execution.sh",
    ):
        assert filename in entrypoint_source
    assert "require_colmap_submission_inputs()" in entrypoint_source
    assert 'submit_server_scene_runner "${K8S_NAMESPACE}"' in entrypoint_source
    assert 'submit_local_scene_runner "${K8S_NAMESPACE}"' in entrypoint_source


@pytest.mark.parametrize(
    ("namespace", "apply_mode", "claim"),
    [
        ("demo-ns", "plain", "missing"),
        ("ihv-cenic", "archive-rejection", "missing"),
        ("ihv-cenic", "archive-rejection", "present"),
        ("ihv-cenic", "archive-rejection", "unreadable"),
    ],
)
def test_local_scene_owner_submits_enabled_stages_in_order(
    tmp_path: Path, namespace: str, apply_mode: str, claim: str
) -> None:
    """Create a missing claim before the Jobs, never re-apply an existing one."""

    event_log = tmp_path / "events.log"
    for filename in ("pvc.yaml", "colmap-sfm.job.yaml", "train-3dgs.job.yaml"):
        (tmp_path / filename).touch()
    lookup = {
        "present": "echo persistentvolumeclaim/shared-claim",
        "missing": "echo 'Error from server (NotFound): not found' >&2; return 1",
        "unreadable": "echo 'Unable to connect to the server' >&2; return 1",
    }[claim]

    script = f"""
        set -euo pipefail
        source "{LOCAL_OWNER}"
        apply_staged_k8s_manifest() {{ printf 'apply:%s:%s\n' "$1" "$2" >>"{event_log}"; }}
        run_staged_k8s_job() {{
          printf 'run:%s:%s:%s:%s:%s\n' "$1" "$2" "$3" "$4" "$5" >>"{event_log}"
        }}
        kubectl() {{
          printf 'kubectl:%s\n' "$*" >>"{event_log}"
          if [[ "$*" == "-n {namespace} get pvc shared-claim -o name" ]]; then {lookup}; fi
        }}
        tmpdir="{tmp_path}"
        PVC_NAME=shared-claim
        RUN_COLMAP=1
        RUN_TRAIN=1
        WAIT_FOR_JOBS=0
        SCENE_ID_K8S=demo-scene
        RUN_ID_K8S=run-42
        prepare_local_scene_job_state
        submit_local_scene_pipeline_jobs {namespace}
    """

    proc = run_shell(script)

    events = [f"kubectl:-n {namespace} get pvc shared-claim -o name"]
    if claim == "unreadable":
        assert proc.returncode != 0
        assert "Cannot read claim shared-claim" in proc.stderr
        assert read_lines(event_log) == events
        return
    assert proc.returncode == 0, proc.stderr
    if claim == "missing":
        events.append(f"apply:{tmp_path}/pvc.yaml:{namespace}")
    assert read_lines(event_log) == [
        *events,
        f"run:{tmp_path}/colmap-sfm.job.yaml:{namespace}:colmap-sfm-demo-scene-run-42:"
        f"required:{apply_mode}",
        f"run:{tmp_path}/train-3dgs.job.yaml:{namespace}:train-3dgs-demo-scene-run-42:"
        f"skip:{apply_mode}",
    ]
    assert ("existing claim shared-claim" in proc.stderr) is (claim == "present")


def test_server_scene_owner_applies_rbac_before_the_runner(tmp_path: Path) -> None:
    """Preflight once, then apply RBAC before the runner."""

    event_log = tmp_path / "events.log"
    for filename in ("rbac.yaml", "runner.yaml"):
        (tmp_path / filename).touch()

    script = f"""
        set -euo pipefail
        source "{SERVER_OWNER}"
        stage_submit_scene_manifests_for_mode() {{ printf 'stage:%s\n' "$1" >>"{event_log}"; }}
        run_gpu_driver_preflight() {{
          printf 'preflight:%s:%s:%s:%s:%s\n' "$1" "$2" "$3" "$4" "$5" >>"{event_log}"
        }}
        apply_staged_k8s_manifest() {{ printf 'apply:%s:%s\n' "$1" "$2" >>"{event_log}"; }}
        tmpdir="{tmp_path}"
        SCENE_ID_K8S=demo-scene
        RUN_ID_K8S=run-42
        COLMAP_IMAGE=colmap-image
        COLMAP_GPU_COUNT=1
        COLMAP_NODE_SELECTOR=
        RUN_TRAIN=0
        submit_server_scene_runner demo-ns
    """

    proc = run_shell(script)

    assert proc.returncode == 0, proc.stderr
    assert read_lines(event_log) == [
        "stage:server",
        "preflight:colmap:colmap-image:1::demo-ns",
        "stage:server",
        f"apply:{tmp_path}/rbac.yaml:demo-ns",
        f"apply:{tmp_path}/runner.yaml:demo-ns",
    ]
    assert "scene-runner-demo-scene-run-42" in proc.stderr

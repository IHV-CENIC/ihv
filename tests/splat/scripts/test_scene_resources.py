"""Exercise scene resource settings through both submitters and the server runner program."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from k8s.nodes.cluster_node_exclusions import constrain_job_nodes
from k8s.dev.k8s_resource_ratio import find_ratio_violations
from tests.support.image_pin_support import assert_pinned
from tests.support.k8s_manifest_support import manifest_documents, pod_spec_of
from tests.support.shell_script_test_support import write_executable


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "tests/fixtures/splat-scene-resources.json"
# A hang guard for each submitter and runner subprocess. The NRP test job runs these 10 to 15
# times slower than our Mac. On December 23 two cases that take 1.3 s on the Mac reached a 20 s
# limit in pipeline 99752.
SUBPROCESS_TIMEOUT = 120
PROFILES = {
    "alpha": {
        "COLMAP_CPU_REQUEST": "2",
        "COLMAP_CPU_LIMIT": "2.2",
        "COLMAP_MEMORY_REQUEST": "1000Mi",
        "COLMAP_MEMORY_LIMIT": "1100Mi",
        "TRAIN_CPU_REQUEST": "3",
        "TRAIN_CPU_LIMIT": "3.3",
        "TRAIN_MEMORY_REQUEST": "2000Mi",
        "TRAIN_MEMORY_LIMIT": "2200Mi",
        "SCENE_RUNNER_CPU": "300m",
        "SCENE_RUNNER_MEMORY": "384Mi",
        "LOCAL_COLMAP_EPHEMERAL_STORAGE": "50Gi",
        "LOCAL_TRAIN_EPHEMERAL_STORAGE": "75Gi",
    },
    "beta": {
        "COLMAP_CPU_REQUEST": "4",
        "COLMAP_CPU_LIMIT": "4.4",
        "COLMAP_MEMORY_REQUEST": "3000Mi",
        "COLMAP_MEMORY_LIMIT": "3300Mi",
        "TRAIN_CPU_REQUEST": "5",
        "TRAIN_CPU_LIMIT": "5.5",
        "TRAIN_MEMORY_REQUEST": "4000Mi",
        "TRAIN_MEMORY_LIMIT": "4400Mi",
        "SCENE_RUNNER_CPU": "400m",
        "SCENE_RUNNER_MEMORY": "768Mi",
        "LOCAL_COLMAP_EPHEMERAL_STORAGE": "100Gi",
        "LOCAL_TRAIN_EPHEMERAL_STORAGE": "125Gi",
    },
}


def capture_scene(tmp_path, mode, resources=None, overrides=None, profile_override=1):
    """Run the real submitter with a strict kubectl fake, then execute the server program."""
    settings = {
        "K8S_NAMESPACE": "scene-resource-test",
        "PVC_NAME": "scene-resource-pvc",
        "SCENE_ID": "resource-proof",
        "RUN_ID": "run-proof",
        "S3_BUCKET": "scene-bucket",
        "S3_PREFIX_IN": "inputs/",
        "S3_PREFIX_OUT": "outputs/",
        "S3_SECRET_NAME": "scene-s3",
        "COLMAP_IMAGE": "registry.example/colmap:proof",
        "TRAIN_IMAGE": "registry.example/train:proof",
        "COLMAP_GPU_COUNT": "1",
        "TRAIN_GPU_COUNT": "1",
        "COLMAP_NODE_SELECTOR": "",
        "TRAIN_NODE_SELECTOR": "",
        "IMAGE_PULL_SECRET_NAME": "scene-registry",
        "RUN_COLMAP": "1",
        "RUN_TRAIN": "1",
        "WAIT_FOR_JOBS": "0",
        "RENDER_ONLY": "0",
    }
    config = tmp_path / "scene.yaml"
    config.write_text(yaml.safe_dump({"env": settings | (resources or {})}))
    storage = tmp_path / "storage.yaml"
    storage.write_text("env: {}\n")
    captured = tmp_path / "captured"
    captured.mkdir()
    fake = tmp_path / "bin/kubectl"
    fake.parent.mkdir()
    write_executable(
        fake,
        f"#!{sys.executable}\n"
        "import os, pathlib, sys\n"
        "args = sys.argv[1:]\n"
        "assert args[:2] == ['-n', 'scene-resource-test'], args\n"
        "if args[2:4] == ['apply', '-f'] and len(args) == 5:\n"
        "    body = sys.stdin.read() if args[4] == '-' "
        "else pathlib.Path(args[4]).read_text()\n"
        "    target = pathlib.Path(os.environ['SCENE_CAPTURE_DIRECTORY'])\n"
        "    (target / f'{len(list(target.glob(\"*.yaml\")))}.yaml').write_text(body)\n"
        "    if pathlib.Path(args[4]).name == 'pvc.yaml' "
        "and os.environ.get('SCENE_CAPTURE_ARTIFACT') == '1':\n"
        "        artifact = pathlib.Path(args[4]).parent / 'upload.job.yaml'\n"
        "        (target.parent / 'artifact-upload.yaml').write_bytes(artifact.read_bytes())\n"
        "elif args[2:4] == ['get', 'pvc'] and args[4] == 'scene-resource-pvc':\n"
        "    if os.environ['SCENE_CLAIM_PRESENT'] != '1':\n"
        "        raise SystemExit('Error from server (NotFound): claim not found')\n"
        "elif args[2:4] == ['get', 'job'] and len(args) == 7 and args[5] == '-o':\n"
        "    assert args[6] in ['jsonpath={.status.succeeded}', "
        "'jsonpath={.status.failed}'], args\n"
        "    print('1' if args[6].endswith('succeeded}') else '0')\n"
        "elif args[2] == 'wait':\n"
        "    if '--for=condition=complete' in args: print('complete:0')\n"
        "elif args[2] == 'logs':\n"
        "    pass\n"
        "else:\n"
        "    raise SystemExit('Unexpected Kubernetes operation: ' + repr(args))\n",
    )
    keys = (
        set(settings)
        | set(PROFILES["alpha"])
        | {
            "SCENE_CONFIG_LOADED",
            "STORAGE_CONFIG_LOADED",
            "BUILD_CONTEXT_CONFIG_PATH",
            "ARTIFACT_UPLOAD_CPU_REQUEST",
            "ARTIFACT_UPLOAD_CPU_LIMIT",
            "ARTIFACT_UPLOAD_MEMORY",
        }
    )
    env = {k: v for k, v in os.environ.items() if k not in keys}
    env.update(
        PATH=f"{fake.parent}:{env['PATH']}",
        PYTHON_BIN=sys.executable,
        SCENE_CONFIG_PATH=str(config),
        SCENE_CONFIG_OVERRIDE=str(profile_override),
        STORAGE_CONFIG_PATH=str(storage),
        STORAGE_LOAD_K8S_SECRET="0",
        SECRET_SOURCE_NAMESPACE="scene-resource-test",
        GPU_PREFLIGHT_ENABLED="0",
        SCENE_CAPTURE_DIRECTORY=str(captured),
        # Server submission requires an existing claim. Local submission creates a missing one.
        SCENE_CLAIM_PRESENT="1" if mode == "server" else "0",
    )
    env.update(overrides or {})
    result = subprocess.run(
        ["bash", str(ROOT / "splat/scripts/submit_scene.sh")]
        + (["--server"] if mode == "server" else []),
        env=env,
        text=True,
        capture_output=True,
        timeout=SUBPROCESS_TIMEOUT,
    )
    assert result.returncode == 0, result.stderr

    def jobs():
        return [
            doc
            for path in sorted(captured.glob("*.yaml"))
            for doc in manifest_documents(path)
            if doc.get("kind") == "Job"
        ]

    if mode == "server":
        runner = pod_spec_of(jobs()[0])["containers"][0]
        runner_env = env | {entry["name"]: entry["value"] for entry in runner["env"]}
        result = subprocess.run(
            runner["command"] + runner["args"],
            env=runner_env,
            text=True,
            capture_output=True,
            timeout=SUBPROCESS_TIMEOUT,
        )
        assert result.returncode == 0, result.stderr
    result_jobs = {}
    for job in jobs():
        prefix = job["metadata"]["name"].split("-resource-proof-", 1)[0]
        role = {"colmap-sfm": "colmap", "train-3dgs": "train", "scene-runner": "runner"}[
            prefix
        ]
        assert role not in result_jobs
        result_jobs[role] = job
    assert set(result_jobs) == (
        {"colmap", "train", "runner"} if mode == "server" else {"colmap", "train"}
    )
    return result_jobs


@pytest.mark.parametrize("mode", ["local", "server"])
@pytest.mark.parametrize("scenario", ["default", "alpha", "beta", "export", "force-profile"])
def test_scene_resource_defaults_profiles_and_precedence(tmp_path, mode, scenario):
    """Keep default resources and carry tenant selections through local and server children."""
    profile = PROFILES.get(scenario, PROFILES["alpha"]) if scenario != "default" else None
    overrides = PROFILES["beta"] if scenario in {"export", "force-profile"} else None
    selected = overrides if scenario == "export" else profile
    jobs = capture_scene(
        tmp_path,
        mode,
        profile,
        overrides,
        profile_override=0 if scenario == "export" else 1,
    )
    expected = copy.deepcopy(json.loads(FIXTURE.read_text())[mode])
    if selected:
        for role in ["colmap", "train"]:
            for section, suffix in [("requests", "REQUEST"), ("limits", "LIMIT")]:
                for metric in ["cpu", "memory"]:
                    expected[role][section][metric] = selected[
                        f"{role.upper()}_{metric.upper()}_{suffix}"
                    ]
                if mode in {"local", "server"}:
                    expected[role][section]["ephemeral-storage"] = selected[
                        f"LOCAL_{role.upper()}_EPHEMERAL_STORAGE"
                    ]
        if mode == "server":
            quantities = {
                "cpu": selected["SCENE_RUNNER_CPU"],
                "memory": selected["SCENE_RUNNER_MEMORY"],
            }
            expected["runner"] = {"requests": quantities, "limits": quantities}
    actual = {
        role: pod_spec_of(job)["containers"][0]["resources"] for role, job in jobs.items()
    }
    assert actual == expected
    assert find_ratio_violations(tmp_path, 1.2, ["captured"]) == []
    assert find_ratio_violations(tmp_path, 1.0, ["captured"])


@pytest.mark.parametrize("scenario", ["default", "alpha", "beta", "export", "force-profile"])
def test_artifact_upload_resource_configuration(tmp_path, scenario):
    """Configure the public submitter's staged upload without changing its apply lifecycle."""
    alpha = {
        "ARTIFACT_UPLOAD_CPU_REQUEST": "200m",
        "ARTIFACT_UPLOAD_CPU_LIMIT": "240m",
        "ARTIFACT_UPLOAD_MEMORY": "256Mi",
    }
    beta = {
        "ARTIFACT_UPLOAD_CPU_REQUEST": "500m",
        "ARTIFACT_UPLOAD_CPU_LIMIT": "600m",
        "ARTIFACT_UPLOAD_MEMORY": "768Mi",
    }
    profile = beta if scenario == "beta" else alpha if scenario != "default" else {}
    overrides = beta if scenario in {"export", "force-profile"} else {}
    capture_scene(
        tmp_path,
        "local",
        profile,
        overrides | {"SCENE_CAPTURE_ARTIFACT": "1"},
        profile_override=0 if scenario == "export" else 1,
    )
    actual = yaml.safe_load((tmp_path / "artifact-upload.yaml").read_text())
    expected = json.loads((ROOT / "tests/fixtures/splat-artifact-upload.json").read_text())
    selected = overrides if scenario == "export" else profile
    if selected:
        pod_spec_of(expected)["containers"][0]["resources"] = {
            "requests": {
                "cpu": selected["ARTIFACT_UPLOAD_CPU_REQUEST"],
                "memory": selected["ARTIFACT_UPLOAD_MEMORY"],
            },
            "limits": {
                "cpu": selected["ARTIFACT_UPLOAD_CPU_LIMIT"],
                "memory": selected["ARTIFACT_UPLOAD_MEMORY"],
            },
        }
    expected = constrain_job_nodes(expected, profiles=["dagster-runs"])
    assert_pinned(
        pod_spec_of(actual)["containers"][0].pop("image"), "amazon/aws-cli", r"2\.\d+\.\d+"
    )
    assert actual == expected
    assert find_ratio_violations(tmp_path, 1.2, [], ["artifact-upload.yaml"]) == []
    assert find_ratio_violations(tmp_path, 1.0, [], ["artifact-upload.yaml"])


@pytest.mark.parametrize("tenant", ["alpha", "beta"])
def test_scene_modes_share_children_and_configured_paths(tmp_path, tenant):
    """Keep all scene controls in both modes and preserve the caller's chosen paths."""
    selected = {
        "SCENE_WORK_DIR": f"/{tenant}/work",
        "SCENE_SCRATCH_DIR": f"/{tenant}/scratch",
        "COLMAP_CONFIGMAP_NAME": f"{tenant}-colmap",
        "NS_METHOD": "splatfacto-big",
        "EXTRACT_VIDEO_FRAMES": "1",
        "VIDEO_FPS": "2",
        "COLMAP_GPU_COUNT": "0",
        "COLMAP_SFM_MODE": "global",
        "EXPORT_VIDEO_ARGS": "--camera-path-filename alternate.json",
        "PVC_STORAGE_SIZE": "30Gi",
        "PVC_STORAGE_CLASS": f"storage-{tenant}",
        "SCENE_RUNNER_SERVICE_ACCOUNT": f"{tenant}-runner",
    }
    jobs = {}
    for mode in ["local", "server"]:
        directory = tmp_path / mode
        directory.mkdir()
        jobs[mode] = capture_scene(directory, mode, selected)
    for role in ["colmap", "train"]:
        assert jobs["local"][role] == jobs["server"][role]
        spec = pod_spec_of(jobs["local"][role])
        container = spec["containers"][0]
        values = {entry["name"]: entry.get("value") for entry in container["env"]}
        assert values["WORK_DIR"] == f"/{tenant}/work"
        assert values["SCRATCH_DIR"] == f"/{tenant}/scratch"
        assert values["IMAGES_DIR"] == f"/{tenant}/work/input/images"
        assert container["volumeMounts"][0]["mountPath"] == f"/{tenant}/work"
        if role == "colmap":
            assert "nvidia.com/gpu" not in container["resources"]["requests"]
            assert values["VIDEO_FPS"] == "2"
            assert values["COLMAP_SFM_MODE"] == "global"
            assert spec["volumes"][-1]["configMap"]["name"] == f"{tenant}-colmap"
        else:
            assert values["NS_METHOD"] == "splatfacto-big"
            assert values["EXPORT_VIDEO_ARGS"].endswith("alternate.json")
    assert pod_spec_of(jobs["server"]["runner"])["serviceAccountName"] == f"{tenant}-runner"


@pytest.mark.parametrize("colmap,train", [("0", "1"), ("1", "0")])
def test_server_render_only_is_read_only_and_honors_stage_selection(tmp_path, colmap, train):
    """Render without Secret writes and execute only the selected delegated stage."""
    fake = tmp_path / "kubectl"
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"unrelated-job": "preserve"}))
    write_executable(
        fake,
        f"#!{sys.executable}\n"
        "import json, os, pathlib, sys, yaml\n"
        "args = sys.argv[1:]\n"
        "path = pathlib.Path(os.environ['QUALIFICATION_STATE'])\n"
        "if os.environ.get('READ_ONLY_RENDER') == '1':\n"
        "    raise SystemExit('Unexpected Kubernetes call while rendering')\n"
        "assert args[:2] == ['-n', 'isolated-scene'], args\n"
        "if args[2:4] == ['apply', '-f'] and args[4] == '-':\n"
        "    job = yaml.safe_load(sys.stdin.read())\n"
        "    data = json.loads(path.read_text())\n"
        "    data[job['metadata']['name']] = job['kind']\n"
        "    path.write_text(json.dumps(data))\n"
        "elif args[2:4] == ['get', 'pvc']: pass\n"
        "elif args[2:4] == ['get', 'job']:\n"
        "    print('1' if args[-1].endswith('succeeded}') else '0')\n"
        "else: raise SystemExit('Unexpected call: ' + repr(args))\n",
    )
    scene = tmp_path / "scene.yaml"
    scene.write_text(
        yaml.safe_dump(
            {
                "env": {
                    "K8S_NAMESPACE": "isolated-scene",
                    "PVC_NAME": "isolated-work",
                    "SCENE_ID": "selected",
                    "RUN_ID": "run-proof",
                    "S3_BUCKET": "isolated-bucket",
                    "S3_PREFIX_IN": "inputs/",
                    "S3_PREFIX_OUT": "outputs/",
                    "COLMAP_IMAGE": "example/colmap:proof",
                    "TRAIN_IMAGE": "example/train:proof",
                    "RUN_COLMAP": colmap,
                    "RUN_TRAIN": train,
                    "RENDER_ONLY": "1",
                }
            }
        )
    )
    env = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "PYTHON_BIN": sys.executable,
        "SCENE_CONFIG_PATH": str(scene),
        "STORAGE_LOAD_K8S_SECRET": "0",
        "READ_ONLY_RENDER": "1",
        "QUALIFICATION_STATE": str(state),
    }
    result = subprocess.run(
        ["bash", str(ROOT / "splat/scripts/submit_scene.sh"), "--server"],
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT,
    )
    assert result.returncode == 0, result.stderr
    runner = pod_spec_of(yaml.safe_load(result.stdout))["containers"][0]
    assert json.loads(state.read_text()) == {"unrelated-job": "preserve"}
    env.update({entry["name"]: entry["value"] for entry in runner["env"]})
    env["READ_ONLY_RENDER"] = "0"
    result = subprocess.run(
        runner["command"] + runner["args"],
        env=env,
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT,
    )
    assert result.returncode == 0, result.stderr
    expected = "colmap-sfm" if colmap == "1" else "train-3dgs"
    assert json.loads(state.read_text()) == {
        "unrelated-job": "preserve",
        f"{expected}-selected-run-proof": "Job",
    }


def test_artifact_upload_preserves_configured_path_arguments(tmp_path):
    """Upload both trees when the configured work path contains spaces and shell syntax."""
    work = tmp_path / "scene data; preserve"
    for tree in ["out", "logs"]:
        (work / tree).mkdir(parents=True)
    capture_scene(
        tmp_path, "local", {"SCENE_WORK_DIR": str(work)}, {"SCENE_CAPTURE_ARTIFACT": "1"}
    )
    job = yaml.safe_load((tmp_path / "artifact-upload.yaml").read_text())
    container = pod_spec_of(job)["containers"][0]
    aws = tmp_path / "bin/aws"
    calls = tmp_path / "aws.jsonl"
    write_executable(
        aws,
        f"#!{sys.executable}\nimport json, os, sys\n"
        "with open(os.environ['AWS_CALLS'], 'a') as log:\n"
        "    log.write(json.dumps(sys.argv[1:]) + '\\n')\n",
    )
    env = {
        **os.environ,
        "PATH": f"{aws.parent}:{os.environ['PATH']}",
        "AWS_CALLS": str(calls),
        "S3_ENDPOINT_URL": "",
    }
    env.update({entry["name"]: entry["value"] for entry in container["env"]})
    result = subprocess.run(
        container["command"] + container["args"],
        env=env,
        text=True,
        capture_output=True,
        timeout=SUBPROCESS_TIMEOUT,
    )
    assert result.returncode == 0, result.stderr
    uploads = [json.loads(line) for line in calls.read_text().splitlines()]
    assert uploads == [
        ["s3", "sync", "--no-progress", str(work / tree), f"s3://scene-bucket/outputs/{tree}/"]
        for tree in ["out", "logs"]
    ]


@pytest.mark.parametrize("mode", ["local", "server"])
@pytest.mark.parametrize("cpu_override", [False, True])
def test_scene_mapping_defaults_to_gpu_and_preserves_explicit_cpu(
    tmp_path, mode, cpu_override
):
    """Use the qualified GPU path by default while retaining explicit CPU allocations."""
    selected = {"COLMAP_MAPPER_USE_GPU": "0", "COLMAP_GPU_COUNT": "0"} if cpu_override else {}
    jobs = capture_scene(tmp_path, mode, selected)
    container = pod_spec_of(jobs["colmap"])["containers"][0]
    values = {entry["name"]: entry.get("value") for entry in container["env"]}
    assert values["COLMAP_MAPPER_USE_GPU"] == ("0" if cpu_override else "1")
    assert container["resources"]["requests"].get("nvidia.com/gpu", "0") == (
        "0" if cpu_override else "1"
    )

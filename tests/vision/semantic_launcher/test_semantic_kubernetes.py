"""Protect semantic Job reconciliation and generated Kubernetes transport."""

import gzip
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.support.k8s_manifest_support import (
    REPO_ROOT,
    assert_mounts_published_node_list,
    manifest_resource,
    pod_spec_of,
)
from tests.support.shell_script_test_support import write_executable


def _gpu_run_spec(segment_counts: list[int]) -> dict:
    """Return a fresh run specification with an image-owned worker and pinned inputs."""
    return {
        "id": "a" * 20,
        "launcher_image": "registry.example/launcher@sha256:" + "a" * 64,
        "gpu_image": "pinned-gpu",
        "segment_counts": segment_counts,
        "model_etag": "model-etag",
        "runtime_etag": "runtime-etag",
        "worker_source": "launcher-image",
        "profile_hashes": {"worker.py": "b" * 64},
    }


def test_simultaneous_job_create_accepts_existing_job(monkeypatch, launcher):
    """Accept the matching Job when another submitter wins the create race."""
    controller = launcher
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

    existing = SimpleNamespace(
        metadata=SimpleNamespace(labels={"app.kubernetes.io/name": "semantic-launcher"}),
        spec=SimpleNamespace(
            template=SimpleNamespace(
                spec=SimpleNamespace(
                    containers=[SimpleNamespace(image="pinned", command=["run"], args=None)]
                )
            )
        ),
    )
    reads = iter((None, existing))
    monkeypatch.setattr(kube, "get_job", lambda _name: next(reads))
    monkeypatch.setattr(
        kube,
        "BATCH",
        SimpleNamespace(
            create_namespaced_job=lambda *_args: (_ for _ in ()).throw(
                controller.ApiException(status=409)
            )
        ),
    )
    kube.create_job(
        {
            "metadata": {
                "name": "same-job",
                "labels": {"app.kubernetes.io/name": "semantic-launcher"},
            },
            "spec": {
                "template": {
                    "spec": {
                        "containers": [
                            {"name": "worker", "image": "pinned", "command": ["run"]}
                        ]
                    }
                }
            },
        }
    )


@pytest.mark.parametrize("stage", ["inspection", "prepare", "gpu", "dirt", "import"])
def test_generated_job_model_preserves_complete_manifest(monkeypatch, stage, launcher):
    """Keep every stage manifest intact through generated Kubernetes models."""
    from vision.cvat.semantic_launcher import jobs
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

    from kubernetes import client

    spec = _gpu_run_spec([3, 2])
    manifests = {
        "inspection": lambda: jobs.inspection_job("inspect", {"key": "clip.mp4"}, "identity"),
        "prepare": lambda: jobs.prepare_job("prepare", spec),
        "gpu": lambda: jobs.gpu_job("gpu", spec, 2),
        "dirt": lambda: jobs.dirt_job("dirt", spec, [3, 2]),
        "import": lambda: jobs.import_job("import", spec, spec["id"]),
    }
    manifest = manifests[stage]()
    if stage in {"prepare", "dirt", "import"}:
        worker = pod_spec_of(manifest)["containers"][0]
        assert worker["image"] == spec["launcher_image"]
        module = "media" if stage == "prepare" else "postprocess"
        assert f"python -m vision.semantic_launcher.{module}" in " ".join(worker["command"])
    if stage == "gpu":
        pod = pod_spec_of(manifest)
        args = pod["containers"][0]["args"][0]
        install, fetch = pod["initContainers"]
        assert install["image"] == spec["launcher_image"]
        assert {"name": "WORKER_SHA256", "value": "b" * 64} in install["env"]
        assert fetch["name"] == "fetch-runtime-and-model"
        assert {"name": "MODEL_ETAG", "value": "model-etag"} in fetch["env"]
        assert pod["containers"][0]["image"] == spec["gpu_image"]
        assert "python /image-worker/worker.py" in args
        assert "/scripts/worker.py" not in args
        assert {
            "name": "image-worker",
            "mountPath": "/image-worker",
            "readOnly": True,
        } in (pod["containers"][0]["volumeMounts"])
    sent = []
    monkeypatch.setattr(kube, "get_job", lambda _: None)
    monkeypatch.setattr(
        kube,
        "BATCH",
        SimpleNamespace(create_namespaced_job=lambda namespace, body: sent.append(body)),
    )
    kube.create_job(manifest)
    assert isinstance(sent[0], client.V1Job)
    assert client.ApiClient().sanitize_for_serialization(sent[0]) == manifest


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("worker_source", None, "Launch the selection again"),
        ("worker_source", "configmap", "Launch the selection again"),
        ("worker_source", "unknown", "Launch the selection again"),
        ("launcher_image", "registry.example/launcher:latest", "digest-pinned"),
        ("profile_hashes", {}, "valid worker checksum"),
    ],
)
def test_image_worker_rejects_an_unpinned_run(launcher, field, value, message):
    """Reject saved worker references that cannot be reproduced."""
    from vision.cvat.semantic_launcher import jobs

    spec = _gpu_run_spec([1])
    if value is None:
        del spec[field]
    else:
        spec[field] = value
    with pytest.raises(ValueError, match=message):
        jobs.gpu_job("gpu", spec, 1)


def test_gpu_worker_installs_pkg_resources_before_the_worker_starts(launcher):
    """Install a Setuptools release that ships pkg_resources before the worker starts.

    The SAM3 runtime archive imports pkg_resources in sam3/model_builder.py. Setuptools
    82.0.0 removed that module, and the December 7 SAM3 image does not include it.
    """
    from vision.cvat.semantic_launcher import jobs

    spec = _gpu_run_spec([1])
    pod = pod_spec_of(jobs.gpu_job("gpu", spec, 1))
    script = pod["containers"][0]["args"][0]
    pins = list(re.finditer(r"'setuptools==(\d+)\.\d+\.\d+'", script))
    # One exact pin, from a release before 82.0.0, which removed pkg_resources.
    assert len(pins) == 1
    assert int(pins[0].group(1)) < 82
    worker_start = re.search(r"^python /\S+/worker\.py$", script, re.MULTILINE)
    assert worker_start is not None
    assert pins[0].start() < worker_start.start()


def test_gpu_jobs_avoid_the_hosts_that_the_published_list_names(
    launcher, tmp_path, monkeypatch
):
    """Read the sam3-gpu hosts from the published list at each GPU Job, not from the image.

    The launcher Pod mounts the ihv-node-exclusions claim. The next GPU Job reads a new
    list without an image build. A missing list stops the Job.
    """
    from vision.cvat.semantic_launcher import jobs

    registry = json.loads((REPO_ROOT / "k8s/config/cluster-node-exclusions.json").read_text())
    hosts = list(registry["profiles"]["sam3-gpu"])
    added = sorted(set(registry["nodes"]) - set(hosts))[0]

    def placement() -> list[dict]:
        pod = pod_spec_of(jobs.gpu_job("gpu", _gpu_run_spec([1]), 1))
        node_affinity = pod["affinity"]["nodeAffinity"]
        required = node_affinity["requiredDuringSchedulingIgnoredDuringExecution"]
        (term,) = required["nodeSelectorTerms"]
        return term["matchExpressions"]

    a10 = {"key": "nvidia.com/gpu.product", "operator": "In", "values": ["NVIDIA-A10"]}
    monkeypatch.delenv("IHV_NODE_EXCLUSIONS_PATH", raising=False)
    assert placement() == [
        a10,
        {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": sorted(hosts)},
    ]

    # The classes give the lists, so a new hold changes the list.
    registry["nodes"][added] = {**registry["nodes"][added], "classes": ["unusable"]}
    registry["nodes"][added].pop("holds", None)
    published = tmp_path / "cluster-node-exclusions.json.gz"
    published.write_bytes(gzip.compress(json.dumps(registry).encode()))
    monkeypatch.setenv("IHV_NODE_EXCLUSIONS_PATH", str(published))
    assert placement()[1]["values"] == sorted([*hosts, added])

    published.unlink()
    with pytest.raises(FileNotFoundError):
        placement()


def test_launcher_pod_reads_the_published_node_exclusion_list():
    """The launcher Deployment mounts the list that its GPU Job placement reads."""
    pod = pod_spec_of(
        manifest_resource("vision/cvat/k8s/cvat-semantic-launcher.yaml", "Deployment")
    )
    (web,) = pod["containers"]
    assert_mounts_published_node_list(
        {item["name"]: item.get("value") for item in web["env"]},
        web["volumeMounts"],
        {volume["name"]: volume.get("persistentVolumeClaim") for volume in pod["volumes"]},
    )


@pytest.mark.parametrize("override", ["", "pinned", "mutable"])
def test_launcher_deploy_sends_only_profile_parameters(tmp_path, override):
    """Deploy the data-only profile through the release entry point or reject a bad pin."""
    root = Path(__file__).resolve().parents[3]
    kubectl = shutil.which("kubectl")
    if kubectl is None:
        pytest.skip("kubectl is required to render the launcher patch")
    manifest = tmp_path / "manifest.yaml"
    profile = tmp_path / "profile.json"
    command = tmp_path / "kubectl"
    write_executable(
        command,
        f"#!{sys.executable}\n"
        "import json, pathlib, subprocess, sys\n"
        "if sys.argv[1] == 'kustomize':\n"
        f"    sys.exit(subprocess.call([{kubectl!r}, *sys.argv[1:]]))\n"
        "args = sys.argv[3:]\n"
        "if args[:2] == ['create', 'configmap']:\n"
        "    entries = dict(arg.removeprefix('--from-file=').split('=', 1)\n"
        "                   for arg in args if arg.startswith('--from-file='))\n"
        "    assert all(pathlib.Path(p).is_file() for p in entries.values())\n"
        "    print(json.dumps({'name': args[2], 'files': sorted(entries)}))\n"
        "elif args == ['apply', '-f', '-']:\n"
        f"    pathlib.Path({str(profile)!r}).write_text(sys.stdin.read())\n"
        "elif args[:2] == ['apply', '-f']:\n"
        "    result = pathlib.Path(args[2]).read_bytes()\n"
        f"    pathlib.Path({str(manifest)!r}).write_bytes(result)\n"
        "else:\n"
        "    raise AssertionError(args)\n",
    )
    image = {
        "": "",
        "mutable": "registry.example/launcher:latest",
        "pinned": "registry.example/launcher@sha256:" + "a" * 64,
    }[override]
    deploy_env = {
        **os.environ,
        "PATH": str(tmp_path) + os.pathsep + os.environ["PATH"],
        "CVAT_SEMANTIC_LAUNCHER_IMAGE": image,
    }
    result = subprocess.run(
        ["bash", str(root / "vision/cvat/scripts/deploy_cvat_semantic_launcher.sh")],
        env=deploy_env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if override == "mutable":
        assert result.returncode == 2
        assert "CVAT_SEMANTIC_LAUNCHER_IMAGE" in result.stderr
        assert not profile.exists() and not manifest.exists()
        return
    assert result.returncode == 0, result.stderr
    created = json.loads(profile.read_text())
    assert created == {
        "name": "semantic-launcher-data",
        "files": ["labels.json", "prompts.json"],
    }
    deployment = manifest_resource(manifest, "Deployment")
    pod = pod_spec_of(deployment)
    assert pod["volumes"][0]["configMap"]["name"] == "semantic-launcher-data"
    (web,) = pod["containers"]
    env = {setting["name"]: setting.get("value") for setting in web["env"]}
    assert web["image"] == env["SEMANTIC_LAUNCHER_IMAGE"]
    if image:
        assert web["image"] == image
    else:
        assert web["image"].startswith(
            "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/cvat-semantic-launcher@sha256:"
        )


def test_job_without_status_stays_running(monkeypatch, launcher):
    """Treat an unobserved Job as running with its declared parallelism."""
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

    from kubernetes import client

    job = client.V1Job(spec=client.V1JobSpec(template=client.V1PodTemplateSpec()))
    monkeypatch.setattr(kube, "get_job", lambda _: job)
    assert kube.job_state("new-job") == {
        "state": "running",
        "name": "new-job",
        "active": 0,
        "succeeded": 0,
        "failed": 0,
        "completions": 1,
        "parallelism": 0,
    }


def test_generated_job_request_reaches_transport_with_auth_and_complete_body(
    monkeypatch, launcher
):
    """Send the exact Job body and authorization through generated transport."""
    from vision.cvat.semantic_launcher import jobs
    from vision.cvat.semantic_launcher import kubernetes_runtime as kube

    from kubernetes import client

    class CapturedRequest(Exception):
        pass

    captured = []
    configuration = client.Configuration(host="https://cluster.invalid")
    configuration.api_key["BearerToken"] = "Bearer synthetic-token"
    api = client.ApiClient(configuration)

    def request(method, url, **kwargs):
        captured.append((method, url, kwargs))
        raise CapturedRequest

    monkeypatch.setattr(api.rest_client, "request", request)
    monkeypatch.setattr(kube, "BATCH", client.BatchV1Api(api))
    monkeypatch.setattr(kube, "get_job", lambda _: None)
    manifest = jobs.inspection_job("inspect", {"key": "clip.mp4"}, "identity")
    with pytest.raises(CapturedRequest):
        kube.create_job(manifest)
    method, url, kwargs = captured[0]
    assert method == "POST"
    assert url == f"https://cluster.invalid/apis/batch/v1/namespaces/{jobs.NAMESPACE}/jobs"
    assert kwargs["body"] == manifest
    assert kwargs["headers"]["authorization"] == "Bearer synthetic-token"

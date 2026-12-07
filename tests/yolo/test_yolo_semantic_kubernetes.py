"""Protect semantic Job reconciliation and generated Kubernetes transport."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml


def test_simultaneous_job_create_accepts_existing_job(monkeypatch, launcher):
    """Accept the matching Job when another submitter wins the create race."""
    controller = launcher
    from yolo.semantic_launcher import kubernetes_runtime as kube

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


@pytest.mark.parametrize(
    "stage", ["inspection", "prepare", "gpu", "gpu-image-worker", "dirt", "import"]
)
def test_generated_job_model_preserves_complete_manifest(monkeypatch, stage, launcher):
    """Keep every stage manifest intact through generated Kubernetes models."""
    from yolo.semantic_launcher import kubernetes_runtime as kube
    from kubernetes import client
    from yolo.semantic_launcher import jobs

    spec = {
        "id": "a" * 20,
        "launcher_image": "pinned-launcher",
        "gpu_image": "pinned-gpu",
        "segment_counts": [3, 2],
        "model_etag": "model-etag",
        "runtime_etag": "runtime-etag",
    }
    if stage == "gpu-image-worker":
        spec.update(
            launcher_image="registry.example/launcher@sha256:" + "a" * 64,
            worker_source="launcher-image",
            profile_hashes={"worker.py": "b" * 64},
        )
    manifests = {
        "inspection": lambda: jobs.inspection_job("inspect", {"key": "clip.mp4"}, "identity"),
        "prepare": lambda: jobs.prepare_job("prepare", spec),
        "gpu": lambda: jobs.gpu_job("gpu", spec, 2),
        "gpu-image-worker": lambda: jobs.gpu_job("gpu-image-worker", spec, 2),
        "dirt": lambda: jobs.dirt_job("dirt", spec, [3, 2]),
        "import": lambda: jobs.import_job("import", spec, spec["id"]),
    }
    manifest = manifests[stage]()
    if stage.startswith("gpu"):
        pod = manifest["spec"]["template"]["spec"]
        args = pod["containers"][0]["args"][0]
        if stage == "gpu-image-worker":
            install, fetch = pod["initContainers"]
            assert install["image"] == spec["launcher_image"]
            assert {"name": "WORKER_SHA256", "value": "b" * 64} in install["env"]
            assert fetch["name"] == "fetch-runtime-and-model"
            assert {"name": "MODEL_ETAG", "value": "model-etag"} in fetch["env"]
            assert pod["containers"][0]["image"] == spec["gpu_image"]
            assert "python /image-worker/worker.py" in args
            assert {
                "name": "image-worker",
                "mountPath": "/image-worker",
                "readOnly": True,
            } in (pod["containers"][0]["volumeMounts"])
        else:
            assert [item["name"] for item in pod["initContainers"]] == [
                "fetch-runtime-and-model"
            ]
            assert "python /scripts/worker.py" in args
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
        ("worker_source", "unknown", "Unknown semantic worker source"),
        ("launcher_image", "registry.example/launcher:latest", "digest-pinned"),
        ("profile_hashes", {}, "valid worker checksum"),
    ],
)
def test_image_worker_rejects_an_unpinned_run(launcher, field, value, message):
    """Reject saved worker references that cannot be reproduced."""
    from yolo.semantic_launcher import jobs

    spec = {
        "id": "a" * 20,
        "launcher_image": "registry.example/launcher@sha256:" + "a" * 64,
        "gpu_image": "pinned-gpu",
        "segment_counts": [1],
        "model_etag": "model-etag",
        "runtime_etag": "runtime-etag",
        "worker_source": "launcher-image",
        "profile_hashes": {"worker.py": "b" * 64},
    }
    spec[field] = value
    with pytest.raises(ValueError, match=message):
        jobs.gpu_job("gpu", spec, 1)


@pytest.mark.parametrize("worker_source", ["configmap", "launcher-image"])
def test_gpu_worker_installs_pkg_resources_before_the_worker_starts(launcher, worker_source):
    """Install a Setuptools release that ships pkg_resources before the worker starts.

    The SAM3 runtime archive imports pkg_resources in sam3/model_builder.py. Setuptools
    82.0.0 removed that module, and the December 7 SAM3 image does not include it.
    """
    from yolo.semantic_launcher import jobs

    spec = {
        "id": "a" * 20,
        "launcher_image": "registry.example/launcher@sha256:" + "a" * 64,
        "gpu_image": "pinned-gpu",
        "segment_counts": [1],
        "model_etag": "model-etag",
        "runtime_etag": "runtime-etag",
        "worker_source": worker_source,
        "profile_hashes": {"worker.py": "b" * 64},
    }
    pod = jobs.gpu_job("gpu", spec, 1)["spec"]["template"]["spec"]
    script = pod["containers"][0]["args"][0]
    pins = list(re.finditer(r"'setuptools==(\d+)\.\d+\.\d+'", script))
    # One exact pin, from a release before 82.0.0, which removed pkg_resources.
    assert len(pins) == 1
    assert int(pins[0].group(1)) < 82
    worker_start = re.search(r"^python /\S+/worker\.py$", script, re.MULTILINE)
    assert worker_start is not None
    assert pins[0].start() < worker_start.start()


@pytest.mark.parametrize(
    "source, override, expected_profile",
    [
        ("configmap", "", "semantic-launcher-profile"),
        ("configmap", "pinned", "semantic-launcher-profile"),
        ("launcher-image", "pinned", "semantic-launcher-data"),
        ("launcher-image", "", "semantic-launcher-data"),
        (None, "", "semantic-launcher-data"),
        ("launcher-image", "mutable", None),
    ],
)
def test_launcher_deploy_pairs_profile_and_worker_source(
    tmp_path, source, override, expected_profile
):
    """Deploy the right profile through the release entry point or reject an invalid pin."""
    root = Path(__file__).resolve().parents[2]
    kubectl = shutil.which("kubectl")
    if kubectl is None:
        pytest.skip("kubectl is required to render the launcher patch")
    manifest = tmp_path / "manifest.yaml"
    profile = tmp_path / "profile.json"
    command = tmp_path / "kubectl"
    command.write_text(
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
        "    raise AssertionError(args)\n"
    )
    command.chmod(0o700)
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
    deploy_env.pop("CVAT_SEMANTIC_WORKER_SOURCE", None)
    if source is not None:
        deploy_env["CVAT_SEMANTIC_WORKER_SOURCE"] = source
    result = subprocess.run(
        ["bash", str(root / "yolo/scripts/deploy_cvat_semantic_launcher.sh")],
        env=deploy_env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if expected_profile is None:
        assert result.returncode == 2
        assert "CVAT_SEMANTIC_LAUNCHER_IMAGE" in result.stderr
        assert not profile.exists() and not manifest.exists()
        return
    assert result.returncode == 0, result.stderr
    created = json.loads(profile.read_text())
    assert created["name"] == expected_profile
    expected_source = source or "launcher-image"
    assert created["files"] == ["labels.json", "prompts.json"] + (
        ["worker.py"] if expected_source == "configmap" else []
    )
    deployment = next(
        x for x in yaml.safe_load_all(manifest.read_text()) if x["kind"] == "Deployment"
    )
    pod = deployment["spec"]["template"]["spec"]
    assert pod["volumes"][0]["configMap"]["name"] == expected_profile
    (web,) = pod["containers"]
    env = {setting["name"]: setting.get("value") for setting in web["env"]}
    assert web["image"] == env["SEMANTIC_LAUNCHER_IMAGE"]
    assert env["SEMANTIC_WORKER_SOURCE"] == expected_source
    if image:
        assert web["image"] == image
    else:
        assert web["image"].startswith(
            "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/cvat-semantic-launcher@sha256:"
        )


def test_job_without_status_stays_running(monkeypatch, launcher):
    """Treat an unobserved Job as running with its declared parallelism."""
    from yolo.semantic_launcher import kubernetes_runtime as kube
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
    from yolo.semantic_launcher import kubernetes_runtime as kube
    from kubernetes import client
    from yolo.semantic_launcher import jobs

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

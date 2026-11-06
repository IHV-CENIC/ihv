"""Protect semantic Job reconciliation and generated Kubernetes transport."""

from types import SimpleNamespace

import pytest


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


@pytest.mark.parametrize("stage", ["inspection", "prepare", "gpu", "dirt", "import"])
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
    manifests = {
        "inspection": lambda: jobs.inspection_job("inspect", {"key": "clip.mp4"}, "identity"),
        "prepare": lambda: jobs.prepare_job("prepare", spec),
        "gpu": lambda: jobs.gpu_job("gpu", spec, 2),
        "dirt": lambda: jobs.dirt_job("dirt", spec, [3, 2]),
        "import": lambda: jobs.import_job("import", spec, spec["id"]),
    }
    manifest = manifests[stage]()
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

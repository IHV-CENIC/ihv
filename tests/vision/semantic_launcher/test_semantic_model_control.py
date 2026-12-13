"""Protect reviewed model admission, scaling and observed readiness."""

from types import SimpleNamespace

import pytest


def test_yolo_without_observed_status_stays_starting(monkeypatch, launcher):
    """Keep an unobserved model deployment starting with zero ready replicas."""
    from vision.semantic_launcher import kubernetes_runtime as kube
    from kubernetes import client
    from vision.semantic_launcher import yolo_control

    deployment = client.V1Deployment(
        spec=client.V1DeploymentSpec(
            selector=client.V1LabelSelector(), template=client.V1PodTemplateSpec(), replicas=1
        )
    )
    monkeypatch.setattr(
        yolo_control, "APPS", SimpleNamespace(read_namespaced_deployment=lambda *_: deployment)
    )
    monkeypatch.setattr(yolo_control, "staged_model", lambda _: None)
    monkeypatch.setattr(
        kube,
        "CORE",
        SimpleNamespace(
            list_namespaced_pod=lambda *args, **kwargs: client.V1PodList(
                items=[client.V1Pod()]
            )
        ),
    )
    state = yolo_control.status("semantic")
    assert state["state"] == "starting"
    assert state["ready"] == 0


def test_yolo_controller_refuses_missing_checkpoint_before_scaling(monkeypatch, launcher):
    """Reject a missing model checkpoint before scaling any deployment."""
    from vision.semantic_launcher import yolo_control

    monkeypatch.setattr(yolo_control, "staged_model", lambda _role: {"available": False})
    monkeypatch.setattr(
        yolo_control.APPS,
        "patch_namespaced_deployment_scale",
        lambda *_args, **_kwargs: pytest.fail("must not scale a missing model"),
    )
    with pytest.raises(ValueError, match="Stage a matching checkpoint"):
        yolo_control.set_running("semantic", True)


def test_instance_requires_reviewed_approval(monkeypatch, launcher):
    """Keep an instance checkpoint unavailable without reviewed approval."""
    from vision.semantic_launcher import yolo_control

    class S3:
        def get_object(self, **_kwargs):
            import io

            return {
                "Body": io.BytesIO(
                    b'{"model_family":"YOLO26","model_role":"instance",'
                    b'"checkpoint":"best.pt","checkpoint_sha256":"'
                    + b"a"
                    * 64
                    + b'","labels":["vine","trunk","grape_cluster","trellis_post",'
                    b'"disease_region"],"validation_status":"technical_trial_only"}'
                )
            }

        def head_object(self, **_kwargs):
            return {"ContentLength": 1}

    monkeypatch.setattr(yolo_control, "s3_client", S3)
    result = yolo_control.staged_model("instance")
    assert result["available"] is False
    assert "reviewed approval" in result["reason"]


def test_semantic_trial_cannot_be_restarted_for_annotation(monkeypatch, launcher):
    """Reject a technical-trial semantic model for annotation restart."""
    from vision.semantic_launcher import yolo_control

    class S3:
        def get_object(self, **_kwargs):
            import io

            return {
                "Body": io.BytesIO(
                    b'{"model_family":"YOLO26","model_role":"semantic",'
                    b'"checkpoint":"best.pt","checkpoint_sha256":"'
                    + b"a"
                    * 64
                    + b'","labels":["canopy","sky","dirt","ground_cover",'
                    b'"pole","fence_post","trunk","pipe","cluster","human",'
                    b'"vehicle"],"validation_status":"technical_trial_only"}'
                )
            }

        def head_object(self, **_kwargs):
            return {"ContentLength": 1}

    monkeypatch.setattr(yolo_control, "s3_client", S3)
    monkeypatch.setattr(
        yolo_control,
        "expected_labels",
        lambda _role: (
            "canopy",
            "sky",
            "dirt",
            "ground_cover",
            "pole",
            "fence_post",
            "trunk",
            "pipe",
            "cluster",
            "human",
            "vehicle",
        ),
    )
    result = yolo_control.staged_model("semantic")
    assert result["available"] is False
    assert "reviewed approval" in result["reason"]


def test_yolo_controller_scales_only_the_selected_detector(monkeypatch, launcher):
    """Scale only the selected model role and report its resulting state."""
    from vision.semantic_launcher import yolo_control

    calls = []
    monkeypatch.setattr(yolo_control, "staged_model", lambda _role: {"available": True})
    monkeypatch.setattr(
        yolo_control.APPS,
        "patch_namespaced_deployment_scale",
        lambda *args: calls.append(args),
    )
    monkeypatch.setattr(
        yolo_control.APPS,
        "read_namespaced_deployment",
        lambda *_args: SimpleNamespace(
            spec=SimpleNamespace(replicas=1),
            status=SimpleNamespace(ready_replicas=0, conditions=[]),
        ),
    )
    monkeypatch.setattr(
        yolo_control.kube.CORE,
        "list_namespaced_pod",
        lambda *_args, **_kwargs: SimpleNamespace(items=[]),
    )
    result = yolo_control.set_running("semantic", True)
    assert result["state"] == "starting"
    assert calls == [("cvat-yolo26-sem-shim", "ihv-cenic", {"spec": {"replicas": 1}})]

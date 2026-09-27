"""Check the accepted-mask conversion and guarded CVAT model controls."""

import os
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import pytest

os.environ.setdefault("SEMANTIC_LAUNCHER_IMAGE", "test-launcher")

from yolo.scripts.cvat_semantic_export_to_yolo import decode_mask, semantic_map
from yolo.semantic_launcher import yolo_control


def test_smaller_cvat_mask_wins_overlap_and_unknown_pixels_stay_ignored():
    image = ET.fromstring("""<image width="3" height="2">
      <mask label="canopy" left="0" top="0" width="2" height="2" rle="0, 4" />
      <mask label="pipe" left="0" top="0" width="1" height="1" rle="0, 1" />
    </image>""")
    classes, stats = semantic_map(image)
    assert classes.tolist() == [[7, 0, 255], [0, 0, 255]]
    assert stats == {"regions": 2, "overlap_pixels": 1, "ignored_pixels": 2}


def test_cvat_mask_decoder_rejects_invalid_extent():
    mask = ET.fromstring('<mask left="1" top="0" width="2" height="1" rle="0, 2" />')
    with pytest.raises(ValueError, match="bounds"):
        decode_mask(mask, (2, 2))


def test_yolo_controller_refuses_missing_checkpoint_before_scaling(monkeypatch):
    monkeypatch.setattr(yolo_control, "staged_model", lambda _role: {"available": False})
    monkeypatch.setattr(
        yolo_control.APPS,
        "patch_namespaced_deployment_scale",
        lambda *_args, **_kwargs: pytest.fail("must not scale a missing model"),
    )
    with pytest.raises(ValueError, match="Stage a matching checkpoint"):
        yolo_control.set_running("semantic", True)


def test_instance_requires_reviewed_approval(monkeypatch):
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


def test_semantic_trial_cannot_be_restarted_for_annotation(monkeypatch):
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


def test_yolo_controller_scales_only_the_selected_detector(monkeypatch):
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
        yolo_control.controller.CORE,
        "list_namespaced_pod",
        lambda *_args, **_kwargs: SimpleNamespace(items=[]),
    )
    result = yolo_control.set_running("semantic", True)
    assert result["state"] == "starting"
    assert calls == [("cvat-yolo26-sem-shim", "ihv-cenic", {"spec": {"replicas": 1}})]

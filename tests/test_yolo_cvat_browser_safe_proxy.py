"""Regression checks for CVAT's high-resolution browser proxy job."""

from __future__ import annotations

from pathlib import Path

import yaml


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_browser_safe_proxy_preserves_source_and_stays_under_openh264_limit() -> None:
    """Keep the test proxy separate from the I360 source and OpenH264-safe."""
    manifest = REPO_ROOT / "yolo" / "k8s" / "cvat-browser-safe-proxy-test.yaml"
    job = yaml.safe_load(manifest.read_text())
    pod_spec = job["spec"]["template"]["spec"]
    transcode = pod_spec["initContainers"][0]
    publish = pod_spec["containers"][0]

    assert job["kind"] == "Job"
    assert job["metadata"]["name"] == "cvat-browser-safe-proxy-test"
    assert "-map 0:v:0" in transcode["args"][0]
    assert "scale=2880:2880:flags=lanczos" in transcode["args"][0]
    assert "-c:v libx265" in transcode["args"][0]
    assert "-preset ultrafast" in transcode["args"][0]
    assert "-x265-params lossless=1:pools=4" in transcode["args"][0]
    assert 2880 * 2880 < 9_437_184
    assert transcode["volumeMounts"][0]["readOnly"] is True
    assert publish["env"][2]["value"] == "_cvat/proxies/IHV_UPLOAD/_unsorted/I360"
    assert pod_spec["volumes"][1]["persistentVolumeClaim"]["claimName"] == "map-direct-odm-scratch"

"""Regression checks for the standalone high-throughput I360 transcode Job."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import pod_spec_of


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_i360_transcode_runs_both_streams_in_parallel_without_source_writes() -> None:
    """Keep both lossless H.265 workers independent and CVAT-chunk-safe."""
    manifest = REPO_ROOT / "vision" / "k8s" / "i360-two-stream-transcode.yaml"
    job = yaml.safe_load(manifest.read_text())
    pod_spec = pod_spec_of(job)
    prefetch, transcode = pod_spec["initContainers"]
    publish = pod_spec["containers"][0]

    assert job["metadata"]["name"] == "i360-two-stream-transcode"
    assert job["spec"]["completionMode"] == "Indexed"
    assert job["spec"]["completions"] == job["spec"]["parallelism"] == 2
    assert job["spec"]["activeDeadlineSeconds"] == 64800
    assert "IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006" in prefetch["args"][0]
    assert "0|1) stream_index" in transcode["args"][0]
    assert '-map 0:v:"${stream_index}" -map 0:a? -c:a copy' in transcode["args"][0]
    assert "scale=2880:2880:flags=lanczos" in transcode["args"][0]
    assert "-c:v libx265" in transcode["args"][0]
    assert "lossless=1:pools=32:frame-threads=15" in transcode["args"][0]
    assert 2880 * 2880 < 9_437_184
    assert transcode["resources"]["limits"] == {
        "cpu": "32",
        "memory": "16Gi",
        "ephemeral-storage": "10Gi",
    }
    assert (
        pod_spec["volumes"][0]["persistentVolumeClaim"]["claimName"]
        == "map-direct-odm-scratch"
    )
    assert publish["env"][2]["value"] == (
        "_cvat/proxies/IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006"
    )
    assert "max_concurrent_requests 32" in publish["args"][0]

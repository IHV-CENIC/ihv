"""Regression checks for the standalone high-throughput I360 transcode Job."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.support.k8s_manifest_support import pod_spec_of


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_i360_transcode_runs_both_streams_in_parallel_without_source_writes() -> None:
    """Keep both lossless H.265 workers independent and CVAT-chunk-safe."""
    folder = REPO_ROOT / "vision" / "k8s" / "i360-two-stream-transcode"
    job = yaml.safe_load((folder / "job.yaml").read_text())
    pod_spec = pod_spec_of(job)
    transcode = pod_spec["initContainers"][1]
    publish = pod_spec["containers"][0]
    prefetch_script, transcode_script, publish_script = (
        (folder / name).read_text()
        for name in ("fetch-sorted-source.sh", "transcode.sh", "publish.sh")
    )

    assert job["metadata"]["name"] == "i360-two-stream-transcode"
    assert job["spec"]["completionMode"] == "Indexed"
    assert job["spec"]["completions"] == job["spec"]["parallelism"] == 2
    assert job["spec"]["activeDeadlineSeconds"] == 64800
    assert "IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006" in prefetch_script
    assert "0|1) stream_index" in transcode_script
    assert '-map 0:v:"${stream_index}" -map 0:a? -c:a copy' in transcode_script
    assert "scale=2880:2880:flags=lanczos" in transcode_script
    assert "-c:v libx265" in transcode_script
    assert "lossless=1:pools=32:frame-threads=15" in transcode_script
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
    assert "max_concurrent_requests 32" in publish_script

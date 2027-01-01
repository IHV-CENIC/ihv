"""Protect the I360 seed frame Job and the two CVAT seed-task creators.

The sampler Job publishes the 178 frames that the I360 creator lists.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from tests.support.k8s_manifest_support import pod_spec_of

REPO_ROOT = Path(__file__).resolve().parents[3]


SAMPLER = REPO_ROOT / "vision" / "k8s" / "i360-fisheye-frame-sampler"


def _i360_fisheye_frame_sampler() -> dict[str, Any]:
    """Load the standalone raw-fisheye frame extraction Job."""
    return yaml.safe_load((SAMPLER / "job.yaml").read_text())


def test_i360_fisheye_frame_sampler_preserves_source_geometry() -> None:
    """Extract and publish a bounded lossless image set before CVAT import."""
    sampler = _i360_fisheye_frame_sampler()
    prefetch, extract = pod_spec_of(sampler)["initContainers"]
    publish = pod_spec_of(sampler)["containers"][0]
    prefetch_script, extract_script, publish_script = (
        (SAMPLER / name).read_text()
        for name in ("fetch-sorted-source.sh", "extract.sh", "publish.sh")
    )

    assert sampler["metadata"]["name"] == "i360-fisheye-frame-sampler"
    assert sampler["spec"]["backoffLimit"] == 0
    assert sampler["spec"]["activeDeadlineSeconds"] == 21600
    assert "IHV/SORTED/BLOCKS/Cc/2026-07-17/i360/20260717_164253_006" in prefetch_script
    assert 'destination="/work/i360-fisheye-source/' in prefetch_script
    assert prefetch["envFrom"] == [{"secretRef": {"name": "s3-credentials"}}]
    assert extract["resources"] == {
        "requests": {"cpu": "8", "memory": "16Gi", "ephemeral-storage": "64Gi"},
        "limits": {"cpu": "8", "memory": "16Gi", "ephemeral-storage": "64Gi"},
    }
    assert pod_spec_of(sampler)["volumes"] == [
        {"name": "work", "emptyDir": {"sizeLimit": "60Gi"}},
        {"name": "scripts", "configMap": {"name": "i360-fisheye-frame-sampler-scripts"}},
    ]
    for container in (prefetch, extract, publish):
        assert container["resources"]["limits"]["ephemeral-storage"] == "64Gi"
    assert "select='not(mod(n\\\\,300))'" in extract_script
    assert '"${frames}/raw-fisheye-%06d.png"' in extract_script
    assert 'test "${frame_count}" = "178"' in extract_script
    assert "raw-dual-fisheye" in extract_script
    assert publish["env"][2] == {
        "name": "S3_PREFIX",
        "value": "_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1",
    }
    assert 'test "${published_count}" = "178"' in publish_script
    assert 'aws ${endpoint_args} s3 sync "${workdir}" "${destination}"' in publish_script


def test_seed_task_creators_keep_each_source_representation_explicit() -> None:
    """Keep M3M and raw-I360 seed tasks separately reproducible."""
    from vision.cvat.scripts.create_vineyard_i360_semantic_seed_task import (
        DEFAULT_CLOUD_STORAGE_ID,
        DEFAULT_FRAME_COUNT,
        DEFAULT_FRAME_PREFIX,
        DEFAULT_SEGMENT_SIZE,
        frame_paths,
    )
    from vision.cvat.scripts.create_vineyard_semantic_seed_task import (
        DEFAULT_FLIGHTS,
        select_evenly,
    )

    labels_path = REPO_ROOT / "vision/cvat/config/vineyard-semantic.cvat-labels.json"
    labels = json.loads(labels_path.read_text())

    assert DEFAULT_FLIGHTS == (
        "IHV/SORTED/BLOCKS/G/2026-03-03/m3m/DJI_202603031411_002",
        "IHV/SORTED/BLOCKS/F/2026-07-15/m3m/DJI_202607151133_004",
    )
    assert [label["name"] for label in labels] == [
        "canopy",
        "ground_soil",
        "sky_road",
        "trellis_row",
    ]
    assert select_evenly([str(index) for index in range(10)], 4) == ["0", "3", "6", "9"]
    assert DEFAULT_CLOUD_STORAGE_ID == 2
    assert DEFAULT_FRAME_COUNT == 178
    assert DEFAULT_FRAME_PREFIX == "seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames"
    assert DEFAULT_SEGMENT_SIZE == 60
    assert frame_paths(DEFAULT_FRAME_PREFIX, 2) == [
        "_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames/raw-fisheye-000001.png",
        "_cvat/seed/i360/VID_20260717_164253_00_006-fisheye-v1/frames/raw-fisheye-000002.png",
    ]
    client = (
        REPO_ROOT / "vision" / "cvat" / "scripts" / "cvat_seed_task_client.py"
    ).read_text()
    assert '"--image_quality"' in client
    assert '"--segment_size"' in client
    assert '"--use_cache"' in client
    assert '"--cloud_storage_id"' in client
    m3m_creator = (
        REPO_ROOT / "vision" / "cvat" / "scripts" / "create_vineyard_semantic_seed_task.py"
    ).read_text()
    i360_creator = (
        REPO_ROOT
        / "vision"
        / "cvat"
        / "scripts"
        / "create_vineyard_i360_semantic_seed_task.py"
    ).read_text()
    assert 'source="remote"' in m3m_creator
    assert "cloud_storage_id=arguments.cloud_storage_id" in m3m_creator
    assert 'source="remote"' in i360_creator
    assert "cloud_storage_id=arguments.cloud_storage_id" in i360_creator

"""Run tags of the direct-ODM and orthophoto review jobs.

Each job that writes the direct-ODM approval manifest asks for the run Pod resources of the
direct-ODM batch and carries the manifest tag. The run coordinator of ``dagster.yaml`` admits
one run with that tag at a time, so the batch tick, the rerun job, and the promote job never
write the manifest together.

The orthophoto review jobs only list maps, create Jobs, or write small JSON records. At 1 CPU
and 2 GiB, NRP does not count their Pods as under-used.
"""

from __future__ import annotations

import json

from ingestion.odm.direct.batch_reruns import MANIFEST_RUN_TAG

DIRECT_ODM_RUN_TAGS = {
    "dagster-k8s/config": json.dumps(
        {
            "container_config": {
                "resources": {
                    "requests": {"cpu": "1", "memory": "4Gi"},
                    "limits": {"cpu": "1200m", "memory": "4608Mi"},
                },
            },
        },
        sort_keys=True,
    ),
    MANIFEST_RUN_TAG: "true",
}

ORTHOPHOTO_REVIEW_RUN_TAGS = {
    "dagster-k8s/config": json.dumps(
        {
            "container_config": {
                "resources": {
                    "requests": {"cpu": "1", "memory": "2Gi"},
                    "limits": {"cpu": "1200m", "memory": "2400Mi"},
                },
            },
        },
        sort_keys=True,
    ),
}

__all__ = ["DIRECT_ODM_RUN_TAGS", "MANIFEST_RUN_TAG", "ORTHOPHOTO_REVIEW_RUN_TAGS"]

"""Run tags of the Dagster jobs that write the direct-ODM approval manifest.

Each such job asks for the run Pod resources of the direct-ODM batch and carries the manifest
tag. The run coordinator of ``dagster.yaml`` admits one run with that tag at a time, so the
batch tick, the rerun job, and the promote job never write the manifest together.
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

__all__ = ["DIRECT_ODM_RUN_TAGS", "MANIFEST_RUN_TAG"]

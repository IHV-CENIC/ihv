"""Name the vineyard label sets that the CVAT detectors and the semantic launcher share.

The position of each label is its class ID. ``SEMANTIC_LABELS`` matches
``vision/cvat/config/vineyard-semantic-v2.cvat-labels.json`` and the ``names`` of
``vision/config/vineyard-semantic-v2.dataset.yaml``. ``INSTANCE_LABELS`` matches
``vision/cvat/config/vineyard-instance-v1-draft.cvat-labels.json``.
``tests/vision/cvat/test_vineyard_labels.py`` checks both, and it finds any other copy.
"""

from __future__ import annotations

SEMANTIC_LABELS = (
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
)
INSTANCE_LABELS = ("vine", "trunk", "grape_cluster", "trellis_post", "disease_region")

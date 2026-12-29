"""Keep our Pods off the nodes that NRP reserves for other groups.

NRP taints each reserved node with ``nautilus.io/reservation=<group>:NoSchedule``. The taint
keeps every Pod off the node unless the Pod tolerates it, so we need no list of reserved
hosts. Until December 29, 2026, our InfluxDB Pods tolerated any reservation, and the primary
and the standby ran on nodes of the ``osdf`` and ``csuf`` groups. No group gave us access, so
no tracked manifest, Helm values included, may tolerate the taint. A toleration without a key
tolerates every taint, so it counts too. The alert ``IHVPodOnReservedNode`` of
``k8s/nodes/placement_rule.py`` finds a toleration that a live patch adds.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import subprocess
from typing import Any

import yaml

from k8s.nodes.placement_rule import RESERVATION_TAINT

ROOT = Path(__file__).resolve().parents[3]


def _tolerations(node: Any, where: str = "") -> Iterator[tuple[str, Any]]:
    """Yield the path and each item of each ``tolerations`` list in a document."""
    if isinstance(node, dict):
        for key, value in node.items():
            path = f"{where}.{key}" if where else str(key)
            if key == "tolerations" and isinstance(value, list):
                for index, item in enumerate(value):
                    yield f"{path}[{index}]", item
            yield from _tolerations(value, path)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            yield from _tolerations(item, f"{where}[{index}]")


def _tolerates_a_reservation(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    key = item.get("key")
    return key == RESERVATION_TAINT or (not key and item.get("operator") == "Exists")


def _reservation_tolerations(name: str, text: str) -> list[str]:
    """Return each toleration of a reservation in one file, as ``path: location``."""
    try:
        documents = list(yaml.safe_load_all(text))
    except yaml.YAMLError:
        # A Helm template that does not parse: read its text.
        return [f"{name}: names {RESERVATION_TAINT}"] if RESERVATION_TAINT in text else []
    return [
        f"{name}: {where}"
        for document in documents
        for where, item in _tolerations(document)
        if _tolerates_a_reservation(item)
    ]


def test_the_scan_finds_a_toleration_of_a_reservation_in_a_pod_spec_and_in_values() -> None:
    """Find the key, also in Helm values, and a toleration without a key."""
    text = """\
kind: CronJob
spec:
  jobTemplate:
    spec:
      template:
        spec:
          tolerations:
            - key: nautilus.io/reservation
              operator: Exists
            - key: nvidia.com/gpu
              operator: Exists
---
redis:
  master:
    tolerations:
      - operator: Exists
"""

    assert _reservation_tolerations("a.yaml", text) == [
        "a.yaml: spec.jobTemplate.spec.template.spec.tolerations[0]",
        "a.yaml: redis.master.tolerations[0]",
    ]


def test_a_null_toleration_list_of_a_patch_passes() -> None:
    """A strategic patch deletes the tolerations of a live object with null."""
    text = "spec:\n  template:\n    spec:\n      tolerations: null\n"

    assert _reservation_tolerations("patch.yaml", text) == []


def test_no_tracked_manifest_tolerates_a_reservation() -> None:
    """Fail on each tracked YAML file outside ``tmp/`` that tolerates a reserved node."""
    names = subprocess.check_output(
        ["git", "ls-files", "*.yaml", "*.yml", ":!tmp/**"], cwd=ROOT, text=True
    ).splitlines()
    found = [
        finding
        for name in names
        for finding in _reservation_tolerations(
            name, (ROOT / name).read_text(encoding="utf-8")
        )
    ]

    assert not found, "\n".join(found)

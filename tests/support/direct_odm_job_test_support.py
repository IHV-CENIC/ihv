"""Supply approved source entries, node rules, and pose-script stand-ins for ODM Job tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REGISTRY = Path(__file__).resolve().parents[2] / "k8s/config/cluster-node-exclusions.json"

# Case arms for the two pose scripts of /opt/ihv-odm in a stand-in python3. pose_gate.py logs
# its options and copies the record of the scenario to its last argument: the heading check of
# a triangulation pass has its own record. heading_offset.py refuses a second offset, keeps the
# photo list, and logs the number that it got, or the offset of each flight of a check record.
POSE_SCRIPT_STANDINS = r"""
  /opt/ihv-odm/pose_gate.py)
    printf '%s\n' "${*:2}" >> "$FAKE/gate.log"
    out="${@: -1}"
    case " $* " in
      *" --heading-check "*)
        case "$out" in
          *triangulation*) cp "$FAKE/check-triangulation.json" "$out" ;;
          *) cp "$FAKE/check.json" "$out" ;;
        esac
        ;;
      *) cp "$FAKE/gate.json" "$out" ;;
    esac
    ;;
  /opt/ihv-odm/heading_offset.py)
    if [ -f "$WORK/images.tags.json" ]; then echo "offset applied before" >&2; exit 1; fi
    cp "$2" "$WORK/images.tags.json"
    if [ -f "$3" ]; then
      "$REAL_PYTHON" -c 'import json, sys; check = json.load(open(sys.argv[1]))
[print(flight["offset"]) for flight in check["flights"]]' "$3" >> "$FAKE/offset.log"
    else
      printf '%s\n' "$3" >> "$FAKE/offset.log"
    fi
    ;;
"""


def direct_odm_entry() -> dict[str, str]:
    """Return a fresh approved multispectral entry for ODM Job tests.

    Returns:
        Independent mutable fields with the canonical dataset and source prefix.
    """

    return {
        "asset_class": "drone_multispectral",
        "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
        "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
    }


def local_rgb_entry() -> dict[str, object]:
    """Return an approved native RGB source."""
    return {
        "dataset_id": "rgb-example",
        "set_prefix": "IHV/SORTED/example",
        "asset_class": "drone_rgb_image",
        "file_count": 141,
        "total_size": 8 * 1024**3,
        "source_image_scope": "root_native_only",
    }


def stage_node_affinity(*failed_nodes: str, west_required: bool = False) -> dict[str, Any]:
    """Return the node affinity that a direct-ODM stage Job must carry.

    The expected node list comes from the registry file, not from the code under test.

    Args:
        failed_nodes: Nodes that a retry Job also avoids, in the order that it adds them.
        west_required: Whether the Job must run in us-west. Otherwise it requires a North
            America region and prefers us-west.

    Returns:
        A required rule that avoids each node of the ``dagster-runs`` exclusion profile and
        each failed node. A Job that must run in us-west has that region in its required
        rule. Any other Job has the North America regions in its required rule and a
        preferred rule for us-west.
    """
    profile = json.loads(REGISTRY.read_text())["profiles"]["dagster-runs"]
    west = {"key": "topology.kubernetes.io/region", "operator": "In", "values": ["us-west"]}
    north_america = {
        "key": "topology.kubernetes.io/region",
        "operator": "In",
        "values": ["us-west", "us-mountain", "us-central", "us-east"],
    }
    expressions = [
        {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": sorted(profile)},
        west if west_required else north_america,
        *(
            {"key": "kubernetes.io/hostname", "operator": "NotIn", "values": [node]}
            for node in failed_nodes
        ),
    ]
    affinity: dict[str, Any] = {
        "requiredDuringSchedulingIgnoredDuringExecution": {
            "nodeSelectorTerms": [{"matchExpressions": expressions}]
        }
    }
    if not west_required:
        affinity["preferredDuringSchedulingIgnoredDuringExecution"] = [
            {"weight": 100, "preference": {"matchExpressions": [west]}}
        ]
    return affinity

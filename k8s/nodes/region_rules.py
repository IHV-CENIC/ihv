"""The region rules of our Pods: prefer us-west inside North America, or require us-west.

Our persistent data lives in us-west. A Pod that reads a West CephFS claim in bulk, or that
mounts a West rook-ceph-block claim, requires us-west. Any other Pod prefers us-west and can
run in another North America region when West has no room. A preference alone let the
scheduler start kafka-0 and a bucket-mirror Pod in Korea on December 28, 2026, so a Pod that
prefers us-west also requires a North America region.
"""

from __future__ import annotations

from typing import Any

REGION_LABEL = "topology.kubernetes.io/region"
WEST = "us-west"
# The US regions of NRP. The order puts West first, as the manifests write it.
NORTH_AMERICA = ("us-west", "us-mountain", "us-central", "us-east")


def west_expression() -> dict[str, Any]:
    """Return a new node selector expression for the us-west region."""

    return {"key": REGION_LABEL, "operator": "In", "values": [WEST]}


def north_america_expression() -> dict[str, Any]:
    """Return a new node selector expression for the North America regions."""

    return {"key": REGION_LABEL, "operator": "In", "values": list(NORTH_AMERICA)}


def west_preference() -> dict[str, Any]:
    """Return a new preferred scheduling term of weight 100 for the us-west region."""

    return {"weight": 100, "preference": {"matchExpressions": [west_expression()]}}


def set_region(node_affinity: dict[str, Any], *, require_west: bool) -> dict[str, Any]:
    """Set our region rule in a node affinity, in place, and replace an earlier one.

    Each required term gets the us-west expression when ``require_west`` is true, else the
    North America expression, after its other expressions. A Pod that does not require
    us-west also gets the us-west preference. A builder that changes the volumes of a placed
    Pod can call the function again.

    Args:
        node_affinity: The ``nodeAffinity`` mapping of a Pod spec. Without a required term,
            the function adds one.
        require_west: Whether the Pod must run in us-west.

    Returns:
        The same mapping.
    """

    ours = (west_expression(), north_america_expression())
    required = node_affinity.setdefault("requiredDuringSchedulingIgnoredDuringExecution", {})
    terms = required.setdefault("nodeSelectorTerms", [])
    if not terms:
        terms.append({})
    for term in terms:
        kept = [item for item in term.get("matchExpressions", []) if item not in ours]
        region = west_expression() if require_west else north_america_expression()
        term["matchExpressions"] = [*kept, region]
    preferred = [
        rule
        for rule in node_affinity.pop("preferredDuringSchedulingIgnoredDuringExecution", [])
        if rule.get("preference") != west_preference()["preference"]
    ]
    if not require_west:
        preferred.append(west_preference())
    if preferred:
        node_affinity["preferredDuringSchedulingIgnoredDuringExecution"] = preferred
    return node_affinity

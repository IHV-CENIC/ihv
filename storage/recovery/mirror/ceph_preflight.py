"""Stop a mirror copy before it starts when a Ceph cluster that it uses has unavailable PGs.

From December 22 to 30, each daily run of the Pacific mirror stalled after its inventory. Its
checkers waited on the Pacific metadata server, and the run held its Pod until the 20-hour
deadline. Pacific Ceph reported ``PG_AVAILABILITY`` the whole time, for 5 incomplete placement
groups. In the 14 days to December 30 that flag was set on ``rook-pacific`` all the time, and
on each other Ceph cluster less than 0.1% of the time.

The ``IHV_CEPH_PREFLIGHT`` variable of the mirror container names the Ceph namespaces of its
source and destination claims, such as ``rook,rook-pacific``. The check reads the public NRP
Prometheus. When Prometheus gives no usable answer, the copy goes on, because the check only
saves a run that cannot finish.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
import http.client
import re

from common.io import prometheus

ENVIRONMENT = "IHV_CEPH_PREFLIGHT"
BLOCKED_EXIT = 3
PROMETHEUS_QUERY_URL = "https://prometheus.nrp-nautilus.io/api/v1/query"
USER_AGENT = "ihv-mirror-ceph-preflight"
TIMEOUT_SECONDS = 30

Answer = Callable[[str], object]


def _query(query: str) -> object:
    """Send one instant query to the public NRP Prometheus."""
    return prometheus.get_answer(
        PROMETHEUS_QUERY_URL,
        [("query", query)],
        user_agent=USER_AGENT,
        timeout_seconds=TIMEOUT_SECONDS,
    )


def namespaces_from(value: str) -> list[str]:
    """Return the Ceph namespaces of a comma-separated ``IHV_CEPH_PREFLIGHT`` value."""
    return [name for name in (part.strip() for part in value.split(",")) if name]


def unavailable_clusters(
    namespaces: Sequence[str], answer: Answer | None = None
) -> list[str] | None:
    """Return the namespaces whose Ceph cluster reports ``PG_AVAILABILITY``.

    Args:
        namespaces: Ceph namespaces, such as ``rook`` and ``rook-pacific``.
        answer: Sends one PromQL query and returns the decoded answer. Default: the public NRP
            Prometheus.

    Returns:
        The flagged namespaces in order, or None when Prometheus gives no usable answer.
    """
    # PromQL strings take a backslash as an escape, so each regex backslash is doubled.
    pattern = "|".join(re.escape(name) for name in namespaces).replace("\\", "\\\\")
    query = (
        "max by (namespace) "
        f'(ceph_health_detail{{name="PG_AVAILABILITY",namespace=~"{pattern}"}}) > 0'
    )
    try:
        document = (answer or _query)(query)
        samples = prometheus.instant_vector(prometheus.complete_answer(document))
        return sorted({str(sample["metric"]["namespace"]) for sample in samples})
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return None


def blocked_message(value: str, answer: Answer | None = None) -> str | None:
    """Return why the copy must not start, or None when it can start.

    Args:
        value: The ``IHV_CEPH_PREFLIGHT`` value. An empty value turns the check off.
        answer: Sends one PromQL query and returns the decoded answer.
    """
    namespaces = namespaces_from(value)
    if not namespaces:
        return None
    flagged = unavailable_clusters(namespaces, answer)
    if flagged is None:
        print(
            "The Ceph preflight got no answer from Prometheus, so the copy starts.", flush=True
        )
        return None
    if not flagged:
        return None
    return (
        f"Ceph reports unavailable placement groups in {', '.join(flagged)}. A copy there "
        "stalls until its deadline, so this run stops before it starts."
    )

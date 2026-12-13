"""Read the Prometheus HTTP API for the alert and archive checks.

The alert bridge, the external cluster monitor, and the WAL archive receipt check read
Prometheus through Thanos. Each request carries ``partial_response=false``, so Thanos fails a
query that misses a store and does not answer from the stores that it reached. This module
sends the request and checks the shape of the answer. Each caller keeps its own User-Agent,
timeout, retries, and use of the samples.

The alert bridge and the external monitor also reject an answer with warnings, because a
partial alert list would clear alerts that nobody saw. The WAL check reads its answer without
that check.
"""

from __future__ import annotations

from collections.abc import Sequence
import json
from typing import Any
from urllib.parse import urlencode
import urllib.request


def get_answer(
    url: str,
    parameters: Sequence[tuple[str, str]],
    *,
    user_agent: str,
    timeout_seconds: float,
) -> object:
    """Send one GET request to a Prometheus API endpoint and decode the JSON answer.

    Args:
        url: The API endpoint, for example ``.../api/v1/query``. It can already hold query
            parameters.
        parameters: Query parameters. ``partial_response=false`` comes after them.
        user_agent: The ``User-Agent`` header that names the caller.
        timeout_seconds: The request timeout.

    Returns:
        The decoded JSON document. The caller checks its shape.

    Raises:
        OSError: If the request fails.
        http.client.HTTPException: If the connection ends during the answer.
        ValueError: If the answer is not JSON.
    """

    separator = "&" if "?" in url else "?"
    request = urllib.request.Request(
        f"{url}{separator}{urlencode([*parameters, ('partial_response', 'false')])}",
        headers={"Accept": "application/json", "User-Agent": user_agent},
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        return json.loads(response.read().decode("utf-8"))


def complete_answer(answer: object) -> dict[str, Any]:
    """Return an answer with status ``success`` and no warnings.

    Args:
        answer: A document from :func:`get_answer`.

    Returns:
        The same document.

    Raises:
        ValueError: If the status is not ``success`` or the answer has warnings.
    """

    if not isinstance(answer, dict) or answer.get("status") != "success":
        detail = answer.get("error") if isinstance(answer, dict) else "invalid payload"
        raise ValueError(f"Prometheus API did not return success: {detail}")
    if answer.get("warnings"):
        raise ValueError("Prometheus API returned a partial response")
    return answer


def instant_vector(answer: object) -> list[Any]:
    """Return the samples of a successful instant-vector answer.

    Args:
        answer: A document from :func:`get_answer`.

    Returns:
        The ``data.result`` list. The caller checks each sample.

    Raises:
        ValueError: If the status is not ``success`` or the data is not an instant vector
            with a result list.
    """

    data = None
    if isinstance(answer, dict) and answer.get("status") == "success":
        data = answer.get("data")
    if (
        not isinstance(data, dict)
        or data.get("resultType") != "vector"
        or not isinstance(data.get("result"), list)
    ):
        raise ValueError("Prometheus did not return an instant vector")
    return data["result"]


__all__ = ["complete_answer", "get_answer", "instant_vector"]

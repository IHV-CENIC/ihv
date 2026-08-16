"""Stream unannotated InfluxDB Flux-query rows through one HTTP transport.

Recovery workflows retain their Flux source, timeout, row interpretation, and retry policy.
This module owns the shared token-authenticated JSON dialect request and CSV response stream.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def stream_flux_csv_rows(
    base_url: str,
    token: str,
    org: str,
    query: str,
    *,
    timeout: int,
) -> Iterator[dict[str, str]]:
    """Yield rows from an unannotated InfluxDB Flux-query CSV response.

    Args:
        base_url: InfluxDB API base URL.
        token: Token authorized to query the selected bucket.
        org: InfluxDB organization name.
        query: Flux source text.
        timeout: Request timeout in seconds.

    Yields:
        CSV rows keyed by the projected header columns.

    Raises:
        HTTPError: If InfluxDB rejects the query.
        URLError: If the endpoint cannot be reached.
    """

    body = json.dumps(
        {
            "query": query,
            "type": "flux",
            "dialect": {"annotations": [], "header": True, "delimiter": ","},
        }
    ).encode()
    request = Request(
        f"{base_url.rstrip('/')}/api/v2/query?{urlencode({'org': org})}",
        data=body,
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "application/json",
            "Accept": "text/csv",
        },
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        yield from csv.DictReader(io.TextIOWrapper(response, encoding="utf-8", newline=""))


__all__ = ["stream_flux_csv_rows"]

"""Stream unannotated InfluxDB Flux-query rows through the shared HTTP executor.

Recovery workflows retain their Flux source, timeout, row interpretation, and retry policy.
This module owns InfluxDB endpoint, token, JSON-dialect, and CSV decoding policy while
``sensors.transport.http_transport`` owns request construction and execution.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from urllib.parse import urlencode

from sensors.transport.http_transport import open_http_response as _open_http_response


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
        ValueError: If a record has a different column count than its table header.
    """

    body = json.dumps(
        {
            "query": query,
            "type": "flux",
            "dialect": {"annotations": [], "header": True, "delimiter": ","},
        }
    ).encode()
    with _open_http_response(
        f"{base_url.rstrip('/')}/api/v2/query?{urlencode({'org': org})}",
        method="POST",
        headers={
            "Authorization": f"Token {token}",
            "Content-Type": "application/json",
            "Accept": "text/csv",
        },
        timeout_seconds=timeout,
        payload=body,
    ) as response:
        columns: list[str] | None = None
        for cells in csv.reader(io.TextIOWrapper(response, encoding="utf-8", newline="")):
            # Flux starts a new header after an empty row between table schemas.
            if not cells:
                columns = None
            elif columns is None:
                columns = cells
            else:
                if len(cells) != len(columns):
                    raise ValueError(
                        "Flux CSV record has a different column count than its header"
                    )
                yield dict(zip(columns, cells, strict=True))


__all__ = ["stream_flux_csv_rows"]

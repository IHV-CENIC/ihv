"""Check Dagster persisted run reads and its configured repository through GraphQL."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence


QUERY = """query MonitoringApplicationHealth {
  version
  runsOrError(limit: 1) {
    __typename
    ... on Runs { results { runId } }
  }
  repositoriesOrError {
    __typename
    ... on RepositoryConnection { nodes { name location { name } } }
  }
}"""
MAX_RESPONSE_BYTES = 1024 * 1024


def _failure_class(error: OSError) -> str:
    """Name the class of a failed request without its host, port, or message.

    ``URLError`` wraps the socket error in ``reason``, so a refusal and a timeout stay
    distinct in the log. The name holds no connection detail.
    """
    reason = getattr(error, "reason", None)
    return type(reason if isinstance(reason, BaseException) else error).__name__


def check_application(url: str, *, timeout: float, location: str) -> None:
    """Require a persisted run query and the configured repository to answer.

    A successful HTTP status alone is insufficient. GraphQL errors, PythonError
    unions, malformed results, and a missing code location fail this check.
    The query reads storage through the application's existing database identity.
    It does not start runs or change storage.
    """
    request = urllib.request.Request(
        url,
        data=json.dumps({"query": QUERY}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise ValueError("Dagster GraphQL returned an unexpected status.")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as error:
        with error:
            raise ValueError(f"Dagster GraphQL returned HTTP {error.code}.") from None
    except (OSError, TimeoutError) as error:
        kind = _failure_class(error)
        raise ValueError(f"Dagster GraphQL request failed ({kind}).") from error
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Dagster GraphQL response exceeds the size limit.")
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError) as error:
        raise ValueError("Dagster GraphQL response is not valid JSON.") from error
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("Dagster GraphQL reported errors.")
    data = payload.get("data")
    if not isinstance(data, dict) or not isinstance(data.get("version"), str):
        raise ValueError("Dagster GraphQL application data is missing.")
    runs = data.get("runsOrError")
    if not isinstance(runs, dict) or runs.get("__typename") != "Runs":
        raise ValueError("Dagster persisted run query failed.")
    results = runs.get("results")
    if not isinstance(results, list) or any(
        not isinstance(run, dict) or not isinstance(run.get("runId"), str) for run in results
    ):
        raise ValueError("Dagster persisted run results are invalid.")
    repositories = data.get("repositoriesOrError")
    if (
        not isinstance(repositories, dict)
        or repositories.get("__typename") != "RepositoryConnection"
    ):
        raise ValueError("Dagster repository query failed.")
    nodes = repositories.get("nodes")
    if not isinstance(nodes, list) or not any(
        isinstance(node, dict)
        and isinstance(node.get("location"), dict)
        and node["location"].get("name") == location
        and isinstance(node.get("name"), str)
        for node in nodes
    ):
        raise ValueError("Dagster configured repository is unavailable.")


def main(argv: Sequence[str] | None = None) -> int:
    """Run a bounded read-only application probe and print a redacted result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://map-dagster-webserver:3000/graphql")
    parser.add_argument("--timeout", type=float, default=15)
    parser.add_argument("--location", default="map_ingestion")
    args = parser.parse_args(argv)
    if not 0 < args.timeout <= 60:
        parser.error("Timeout must be greater than zero and no more than 60 seconds.")
    try:
        check_application(args.url, timeout=args.timeout, location=args.location)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    print("Dagster persisted run read and configured repository checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

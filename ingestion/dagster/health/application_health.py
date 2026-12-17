"""Check Dagster persisted run reads and its configured repository through GraphQL."""

from __future__ import annotations

import argparse
import json
import re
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
MAX_SUMMARIZED_ERRORS = 3
MAX_CAUSE_DEPTH = 3
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}")


def _error_classes(error: dict[str, object]) -> list[str]:
    """Return the class chain of one resolver error, outermost first.

    Dagster packs the Python error of a failed resolver, with its causes, under
    ``extensions.errorInfo``. A repeated name, such as a SQLAlchemy error that wraps
    the driver error of the same name, appears once.
    """
    extensions = error.get("extensions")
    info = extensions.get("errorInfo") if isinstance(extensions, dict) else None
    classes: list[str] = []
    for _ in range(MAX_CAUSE_DEPTH):
        if not isinstance(info, dict):
            break
        name = info.get("cls_name")
        if isinstance(name, str) and _NAME.fullmatch(name) and name not in classes[-1:]:
            classes.append(name)
        info = info.get("cause")
    return classes


def _error_summary(payload: object) -> str:
    """Name the failed field and error classes of each GraphQL error, never a message.

    Messages and stacks can hold hosts and database details, so the summary keeps
    only path parts and class names that are identifiers.
    """
    errors = payload.get("errors") if isinstance(payload, dict) else None
    if not isinstance(errors, list):
        return ""
    parts = []
    for error in errors[:MAX_SUMMARIZED_ERRORS]:
        if not isinstance(error, dict):
            continue
        path = error.get("path")
        field = ".".join(
            part
            for part in (path if isinstance(path, list) else [])
            if isinstance(part, str) and _NAME.fullmatch(part)
        )
        classes = " from ".join(_error_classes(error))
        part = ": ".join(text for text in (field, classes) if text)
        if part:
            parts.append(part)
    if len(errors) > MAX_SUMMARIZED_ERRORS and parts:
        parts.append(f"and {len(errors) - MAX_SUMMARIZED_ERRORS} more")
    return "; ".join(parts)


def _with_summary(text: str, payload: object) -> str:
    """End a failure sentence with the redacted error summary, when there is one."""
    summary = _error_summary(payload)
    return f"{text} ({summary})." if summary else f"{text}."


def _json_or_none(raw: bytes) -> object:
    """Parse a bounded response body, or return None when it is not JSON."""
    if len(raw) > MAX_RESPONSE_BYTES:
        return None
    try:
        return json.loads(raw)
    except (ValueError, UnicodeError):
        return None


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
            body = _json_or_none(error.read(MAX_RESPONSE_BYTES + 1))
            raise ValueError(
                _with_summary(f"Dagster GraphQL returned HTTP {error.code}", body)
            ) from None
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
        raise ValueError(_with_summary("Dagster GraphQL reported errors", payload))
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

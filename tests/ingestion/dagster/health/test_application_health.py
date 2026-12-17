"""Reject false Dagster health from Ready Pods or an HTTP-only GraphQL response."""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from ingestion.dagster.health.application_health import check_application, main

from tests.support.dagster_run_pod_health_test_support import run_health_script
from tests.support.http_server_support import serving

HEALTHY = {
    "data": {
        "version": "1.13.18",
        "runsOrError": {"__typename": "Runs", "results": [{"runId": "retained-run"}]},
        "repositoriesOrError": {
            "__typename": "RepositoryConnection",
            "nodes": [{"name": "__repository__", "location": {"name": "map_ingestion"}}],
        },
    }
}


@contextmanager
def graphql_server(payload, status=200):
    """Serve a real bounded HTTP response and record the GraphQL request."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler)) as server:
        yield f"http://127.0.0.1:{server.server_port}/graphql", requests


def test_application_health_reads_runs_and_repository():
    """A passing check must traverse persisted run storage and the expected code location."""
    with graphql_server(HEALTHY) as (url, requests):
        check_application(url, timeout=1, location="map_ingestion")
    query = requests[0]["query"]
    assert "runsOrError(limit: 1)" in query
    assert "repositoriesOrError" in query
    assert "mutation" not in query


@pytest.mark.parametrize(
    "payload,status",
    [
        (HEALTHY, 500),
        ({"data": HEALTHY["data"], "errors": [{"message": "private database URL"}]}, 200),
        ({"data": {**HEALTHY["data"], "runsOrError": {"__typename": "PythonError"}}}, 200),
        (
            {
                "data": {
                    **HEALTHY["data"],
                    "runsOrError": {"__typename": "Runs", "results": None},
                }
            },
            200,
        ),
        (
            {
                "data": {
                    **HEALTHY["data"],
                    "repositoriesOrError": {"__typename": "PythonError"},
                }
            },
            200,
        ),
        (
            {
                "data": {
                    **HEALTHY["data"],
                    "repositoriesOrError": {"__typename": "RepositoryConnection", "nodes": []},
                }
            },
            200,
        ),
        ({"data": None}, 200),
        ([], 200),
        (b"not json", 200),
        (b"x" * (1024 * 1024 + 1), 200),
    ],
)
def test_application_health_rejects_failed_or_incomplete_responses(payload, status, capsys):
    """HTTP success cannot hide database, repository or malformed-response failure."""
    with graphql_server(payload, status) as (url, _):
        assert main(["--url", url, "--timeout", "1"]) == 1
    output = capsys.readouterr()
    assert output.err
    assert "private database URL" not in output.err


@pytest.mark.parametrize("timeout", ["0", "-1", "61", "nan"])
def test_application_timeout_is_bounded(timeout):
    """Invalid bounds must fail before a remote request."""
    with pytest.raises(SystemExit) as failure:
        main(["--timeout", timeout])
    assert failure.value.code == 2


def test_healthy_launcher_pods_cannot_hide_application_failure(tmp_path: Path):
    """Healthy launcher Pods cannot hide failed GraphQL in the maintained shell flow."""
    analyzer = (
        Path(__file__).resolve().parents[4] / "ingestion/dagster/health/application_health.py"
    )
    with graphql_server(HEALTHY, 500) as (url, requests):
        result = run_health_script(
            tmp_path,
            {"items": []},
            extra_env={
                "MAP_DAGSTER_APPLICATION_HEALTH_ANALYZER": str(analyzer),
                "MAP_DAGSTER_GRAPHQL_URL": url,
            },
        )
    assert result.returncode == 1
    assert "no launcher pod health issues" in result.stdout
    assert "HTTP 500" in result.stderr
    assert len(requests) == 1


def test_application_cli_accepts_an_empty_persisted_run_table(capsys):
    """A successful storage read remains healthy when no runs exist yet."""
    payload = {
        "data": {**HEALTHY["data"], "runsOrError": {"__typename": "Runs", "results": []}}
    }
    with graphql_server(payload) as (url, _):
        assert main(["--url", url, "--timeout", "1"]) == 0
    assert "persisted run read" in capsys.readouterr().out


def resolver_error(path, *classes):
    """Build a Dagster resolver error whose packed error chain names the given classes."""
    info = None
    for name in reversed(classes):
        info = {
            "__class__": "SerializableErrorInfo",
            "message": "connection to private-db-host failed",
            "stack": ["private stack line"],
            "cls_name": name,
            "cause": info,
            "context": None,
        }
    return {
        "message": "connection to private-db-host failed",
        "path": path,
        "extensions": {"errorInfo": info},
    }


@pytest.mark.parametrize(
    "status,expected",
    [
        (
            500,
            "Dagster GraphQL returned HTTP 500 (runsOrError: OperationalError from "
            "AdminShutdown; repositoriesOrError: OperationalError).",
        ),
        (
            200,
            "Dagster GraphQL reported errors (runsOrError: OperationalError from "
            "AdminShutdown; repositoriesOrError: OperationalError).",
        ),
    ],
)
def test_application_errors_name_the_failed_fields_and_error_classes(status, expected, capsys):
    """A failed check keeps the field and error classes of each resolver error in its log.

    A switchover failure then leaves a trace, but no message, host or stack line.
    """
    payload = {
        "data": None,
        "errors": [
            resolver_error(
                ["runsOrError"], "OperationalError", "OperationalError", "AdminShutdown"
            ),
            resolver_error(["repositoriesOrError"], "OperationalError"),
        ],
    }
    with graphql_server(payload, status) as (url, _):
        assert main(["--url", url, "--timeout", "1"]) == 1
    error = capsys.readouterr().err.strip()
    assert error == expected
    assert "private" not in error


def test_application_error_summary_drops_names_that_are_not_identifiers(capsys):
    """A class name or path part that could carry message text never reaches the log."""
    payload = {
        "errors": [
            resolver_error(["runsOrError", "host=private-db-host"], "bad name; private"),
            *[resolver_error([f"field{index}"], "OperationalError") for index in range(4)],
        ]
    }
    with graphql_server(payload, 500) as (url, _):
        assert main(["--url", url, "--timeout", "1"]) == 1
    error = capsys.readouterr().err.strip()
    assert error == (
        "Dagster GraphQL returned HTTP 500 (runsOrError; field0: OperationalError; "
        "field1: OperationalError; and 2 more)."
    )


def test_application_connection_failure_is_redacted(capsys):
    """An unreachable endpoint names the error class but no connection details."""
    with graphql_server(HEALTHY) as (url, _):
        pass
    assert main(["--url", url, "--timeout", "1"]) == 1
    error = capsys.readouterr().err.strip()
    assert error == "Dagster GraphQL request failed (ConnectionRefusedError)."
    assert url.rsplit(":", 1)[-1].split("/")[0] not in error


def test_application_timeout_names_the_error_class(capsys):
    """A server that answers too late fails as a timeout, so a log tells it from a refusal."""
    release = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            release.wait(5)

        def log_message(self, format, *args):
            pass

    with serving(ThreadingHTTPServer(("127.0.0.1", 0), Handler)) as server:
        url = f"http://127.0.0.1:{server.server_port}/graphql"
        try:
            assert main(["--url", url, "--timeout", "0.2"]) == 1
        finally:
            release.set()
    assert capsys.readouterr().err.strip() == "Dagster GraphQL request failed (TimeoutError)."

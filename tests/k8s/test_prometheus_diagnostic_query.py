"""Check diagnostic query selection and failure behavior without a live server."""

from io import BytesIO
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from k8s.diagnostics import prometheus_query


@pytest.mark.parametrize("range_args", [[], ["--start", "100", "--end", "200", "--step", "5"]])
def test_query_saves_response(tmp_path: Path, monkeypatch, range_args: list[str]) -> None:
    """Preserve the expression and choose the requested API without fixed output paths."""
    payload = {"status": "success", "data": {"resultType": "vector", "result": []}}
    calls = []

    def request(url: str, *, timeout: int) -> BytesIO:
        calls.append((urlsplit(url), timeout))
        return BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(prometheus_query, "urlopen", request)
    output = tmp_path / "reports" / "query.json"
    expression = 'up{namespace="example"} + 1'
    assert (
        prometheus_query.main(
            ["--url", "http://localhost:9090/", "--query", expression, "--output", str(output)]
            + range_args
        )
        == 0
    )
    url, timeout = calls[0]
    assert url.netloc == "localhost:9090"
    assert url.path == ("/api/v1/query_range" if range_args else "/api/v1/query")
    parameters = {"query": [expression]}
    if range_args:
        parameters.update(start=["100"], end=["200"], step=["5"])
    assert parse_qs(url.query) == parameters
    assert timeout == 60
    assert json.loads(output.read_text()) == payload


def test_incomplete_range_cannot_send_request(tmp_path: Path, monkeypatch) -> None:
    """Reject a partial time range before any network request or output mutation."""

    def unexpected_request(*args, **kwargs):
        pytest.fail("invalid options must not contact Prometheus")

    monkeypatch.setattr(prometheus_query, "urlopen", unexpected_request)
    output = tmp_path / "query.json"
    with pytest.raises(SystemExit) as error:
        prometheus_query.main(["--query", "up", "--output", str(output), "--start", "100"])
    assert error.value.code == 2
    assert not output.exists()


def test_api_error_preserves_existing_report(tmp_path: Path, monkeypatch) -> None:
    """An unsuccessful API response must not replace historical evidence."""
    monkeypatch.setattr(
        prometheus_query,
        "urlopen",
        lambda *args, **kwargs: BytesIO(b'{"status":"error","error":"bad query"}'),
    )
    output = tmp_path / "query.json"
    output.write_text("previous report")
    with pytest.raises(ValueError, match="did not return success"):
        prometheus_query.main(["--query", "up", "--output", str(output)])
    assert output.read_text() == "previous report"

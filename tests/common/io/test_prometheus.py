"""Tests for the shared Prometheus HTTP API reader."""

from __future__ import annotations

import io
import json
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import pytest

from common.io import prometheus


def _serve(monkeypatch: pytest.MonkeyPatch, answer: Any) -> list[tuple[Any, float]]:
    """Answer every request with one JSON document, and return the requests and timeouts."""
    requests: list[tuple[Any, float]] = []

    def urlopen(request: Any, timeout: float) -> io.BytesIO:
        requests.append((request, timeout))
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr(prometheus.urllib.request, "urlopen", urlopen)
    return requests


def _vector(*values: str) -> dict[str, Any]:
    result = [{"metric": {}, "value": [1765140000.5, value]} for value in values]
    return {"status": "success", "data": {"resultType": "vector", "result": result}}


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        pytest.param(
            "https://thanos.test/api/v1/query",
            [("query", "up"), ("partial_response", "false")],
            id="plain",
        ),
        pytest.param(
            "https://thanos.test/api/v1/query?dedup=true",
            [("dedup", "true"), ("query", "up"), ("partial_response", "false")],
            id="with-parameters",
        ),
    ],
)
def test_get_answer_asks_for_a_complete_answer(monkeypatch, url, expected) -> None:
    """Every request ends with ``partial_response=false`` and names its caller."""
    requests = _serve(monkeypatch, _vector("1"))

    answer = prometheus.get_answer(
        url, [("query", "up")], user_agent="ihv-test/1", timeout_seconds=7.5
    )

    assert answer == _vector("1")
    ((request, timeout),) = requests
    assert parse_qsl(urlsplit(request.full_url).query) == expected
    assert request.get_header("User-agent") == "ihv-test/1"
    assert request.get_header("Accept") == "application/json"
    assert timeout == 7.5


def test_get_answer_rejects_an_answer_that_is_not_json(monkeypatch) -> None:
    """A body that is not JSON raises ``ValueError``, which the WAL check retries."""

    def urlopen(request: Any, timeout: float) -> io.BytesIO:
        return io.BytesIO(b"<html>gateway timeout</html>")

    monkeypatch.setattr(prometheus.urllib.request, "urlopen", urlopen)
    with pytest.raises(ValueError):
        prometheus.get_answer("https://thanos.test", [], user_agent="ihv", timeout_seconds=1)


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            {"status": "error", "error": "query timed out"},
            "did not return success: query timed out",
            id="error",
        ),
        pytest.param(None, "did not return success: invalid payload", id="null"),
        pytest.param({"status": "success", "warnings": ["store down"]}, "partial", id="warn"),
    ],
)
def test_complete_answer_rejects_failed_and_partial_answers(answer, message) -> None:
    """Only a successful answer without warnings passes."""
    with pytest.raises(ValueError, match=message):
        prometheus.complete_answer(answer)


def test_complete_answer_returns_a_successful_answer() -> None:
    """A successful answer without warnings comes back unchanged."""
    answer = _vector("1")
    assert prometheus.complete_answer(answer) is answer


@pytest.mark.parametrize(
    "answer",
    [
        pytest.param(None, id="null"),
        pytest.param([], id="list"),
        pytest.param({"status": "error", "data": _vector()["data"]}, id="error"),
        pytest.param({"status": "success", "data": {"resultType": "matrix"}}, id="matrix"),
        pytest.param({"status": "success", "data": {"resultType": "vector"}}, id="no-result"),
    ],
)
def test_instant_vector_rejects_other_answers(answer) -> None:
    """Only a successful instant vector with a result list passes."""
    with pytest.raises(ValueError, match="instant vector"):
        prometheus.instant_vector(answer)


def test_instant_vector_returns_the_samples_and_keeps_warnings() -> None:
    """The vector reader returns the samples and leaves the warning policy to the caller."""
    answer = {**_vector("1", "2"), "warnings": ["store down"]}
    assert prometheus.instant_vector(answer) == answer["data"]["result"]

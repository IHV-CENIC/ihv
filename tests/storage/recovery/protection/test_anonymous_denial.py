"""Require S3 to refuse an anonymous request, and retry only temporary faults."""

from contextlib import nullcontext
from io import BytesIO
import socket
import ssl
import urllib.error
import urllib.request

import pytest

from storage.recovery.protection import anonymous_denial

URL = "https://s3-east.nrp-nautilus.io/ihv-cenic/_backups/object"


def _answers(monkeypatch, *answers):
    """Answer each anonymous request in order and record requests and waits."""
    pending, requests, waits = list(answers), [], []

    def urlopen(request, timeout):
        requests.append((request.get_method(), request.full_url, timeout))
        answer = pending.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        if answer == 200:
            return nullcontext()
        raise urllib.error.HTTPError(request.full_url, answer, "reply", {}, BytesIO())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(anonymous_denial.time, "sleep", waits.append)
    return pending, requests, waits


def test_denial_passes_after_one_head_request(monkeypatch):
    """HTTP 403 proves privacy with one HEAD request and no wait."""
    pending, requests, waits = _answers(monkeypatch, 403)
    anonymous_denial.require_anonymous_denial(URL)
    assert requests == [("HEAD", URL, 10)] and not waits and not pending


@pytest.mark.parametrize(
    ("answer", "message"),
    [(200, "permits anonymous access"), (401, r"anonymous denial is unverified \(HTTP 401\)")],
)
def test_any_answer_but_denial_fails_at_once(monkeypatch, answer, message):
    """A success or a final answer other than 403 cannot publish a receipt."""
    _, requests, waits = _answers(monkeypatch, answer)
    with pytest.raises(ValueError, match=message):
        anonymous_denial.require_anonymous_denial(URL)
    assert len(requests) == 1 and not waits


@pytest.mark.parametrize(
    "fault",
    [
        503,
        urllib.error.URLError(socket.gaierror(socket.EAI_AGAIN, "Try again")),
        urllib.error.URLError(TimeoutError("The handshake operation timed out")),
        urllib.error.URLError(ssl.SSLEOFError(8, "EOF occurred in violation of protocol")),
        urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer")),
        TimeoutError("The read operation timed out"),
    ],
    ids=["slow-down", "dns-again", "handshake-timeout", "tls-eof", "reset", "read-timeout"],
)
def test_a_temporary_fault_gets_another_attempt(monkeypatch, fault):
    """December 9 handshake faults on four sites each stopped a backup after one request."""
    pending, requests, waits = _answers(monkeypatch, fault, fault, 403)
    anonymous_denial.require_anonymous_denial(URL)
    assert len(requests) == 3 and len(set(requests)) == 1
    assert waits == [1, 2] and not pending


def test_a_lasting_network_fault_stops_after_the_attempt_bound(monkeypatch):
    """A fault on every attempt raises the last network error after 7 seconds of waits."""
    fault = urllib.error.URLError(TimeoutError("The handshake operation timed out"))
    _, requests, waits = _answers(monkeypatch, *[fault] * anonymous_denial.ATTEMPTS)
    with pytest.raises(urllib.error.URLError) as caught:
        anonymous_denial.require_anonymous_denial(URL)
    assert caught.value is fault
    assert len(requests) == anonymous_denial.ATTEMPTS == 4 and waits == [1, 2, 4]


def test_lasting_slow_down_leaves_denial_unverified(monkeypatch):
    """HTTP 503 on every attempt leaves privacy unproven."""
    _, requests, waits = _answers(monkeypatch, *[503] * anonymous_denial.ATTEMPTS)
    with pytest.raises(ValueError, match=r"unverified \(HTTP 503\)"):
        anonymous_denial.require_anonymous_denial(URL)
    assert len(requests) == 4 and waits == [1, 2, 4]


@pytest.mark.parametrize(
    "fault",
    [
        urllib.error.URLError(socket.gaierror(socket.EAI_NONAME, "Name unknown")),
        urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed")),
        urllib.error.URLError(ConnectionRefusedError(111, "Connection refused")),
    ],
    ids=["dns-name-unknown", "certificate", "refused"],
)
def test_a_permanent_fault_fails_at_once(monkeypatch, fault):
    """A fault that a retry cannot clear raises at once."""
    _, requests, waits = _answers(monkeypatch, fault)
    with pytest.raises(urllib.error.URLError) as caught:
        anonymous_denial.require_anonymous_denial(URL)
    assert caught.value is fault and len(requests) == 1 and not waits


def test_no_attempt_fails_closed(monkeypatch):
    """With no attempt the check raises, so it cannot pass without a 403."""
    _, requests, _ = _answers(monkeypatch)
    monkeypatch.setattr(anonymous_denial, "ATTEMPTS", 0)
    with pytest.raises(ValueError, match="no attempt"):
        anonymous_denial.require_anonymous_denial(URL)
    assert not requests

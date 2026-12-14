"""Tests for the GitLab registry v2 client that image publishing uses."""

from __future__ import annotations

import base64
from email.message import Message
import hashlib
from io import BytesIO
import json
from typing import Any
import urllib.error
import urllib.request

import pytest

from common.io import kubectl
from k8s.images import gitlab_registry as registry

from tests.support.http_response_support import FakeHTTPResponse


MANIFEST_URL = "https://registry.example:5000/v2/group/image/manifests/tag"
CHALLENGE = (
    'Bearer realm="https://gitlab.example/jwt/auth",'
    'service="container_registry",'
    'scope="repository:group/image:pull"'
)


def _http_error(url: str, code: int, header: str | None = None) -> urllib.error.HTTPError:
    """Return an HTTP error response with an optional ``WWW-Authenticate`` header."""
    headers = Message()
    if header:
        headers["WWW-Authenticate"] = header
    return urllib.error.HTTPError(url, code, "error", headers, BytesIO())


def _serve(monkeypatch: pytest.MonkeyPatch, *answers: object) -> list[urllib.request.Request]:
    """Answer successive urlopen calls in order and record each request."""
    requests: list[urllib.request.Request] = []
    pending = list(answers)

    def _urlopen(request: urllib.request.Request, *, timeout: int) -> object:
        assert timeout == 30
        requests.append(request)
        answer = pending.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    monkeypatch.setattr(registry.urllib.request, "urlopen", _urlopen)
    return requests


def _secret(monkeypatch: pytest.MonkeyPatch, auths: dict[str, Any]) -> list[tuple[Any, ...]]:
    """Serve one Docker config Secret through the kubectl owner and record the reads."""
    reads: list[tuple[Any, ...]] = []

    def _secret_values(name: str, keys: tuple[str, ...], *, namespace: str) -> dict[str, str]:
        reads.append((namespace, name, keys))
        return {".dockerconfigjson": json.dumps({"auths": auths})}

    monkeypatch.setattr(kubectl, "secret_values", _secret_values)
    return reads


def test_split_reference_keeps_a_registry_port_and_nested_path() -> None:
    """Keep a host port and every repository path segment when splitting a reference."""
    assert registry.split_reference("registry.example:5000/group/nested/image:review") == (
        "registry.example:5000",
        "group/nested/image",
        "review",
    )


def test_build_manifest_url_joins_registry_repo_and_tag() -> None:
    """Point the manifest URL at the repository/tag endpoint without a doubled slash."""
    assert registry.build_manifest_url(
        "gitlab-registry.nrp-nautilus.io/", "ihv-cenic1/ihv/colmap-runner", "20260414-rebuild3"
    ) == (
        "https://gitlab-registry.nrp-nautilus.io/v2/"
        "ihv-cenic1/ihv/colmap-runner/manifests/20260414-rebuild3"
    )


def test_parse_www_authenticate_extracts_realm_service_and_scope() -> None:
    """Read the scheme and quoted parameters of a challenge, and nothing from no header."""
    assert registry.parse_www_authenticate(CHALLENGE) == {
        "scheme": "Bearer",
        "realm": "https://gitlab.example/jwt/auth",
        "service": "container_registry",
        "scope": "repository:group/image:pull",
    }
    assert registry.parse_www_authenticate(None) == {}


def test_registry_credentials_accept_https_prefixed_auth_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Find credentials under an ``https://`` host key in the named Secret."""
    reads = _secret(
        monkeypatch, {"https://registry.example": {"username": "user", "password": "token"}}
    )

    credentials = registry.registry_credentials(
        "registry.example", namespace="review-ns", secret_name="push-secret"
    )

    assert credentials == ("user", "token")
    assert reads == [("review-ns", "push-secret", (".dockerconfigjson",))]


def test_registry_credentials_name_a_missing_host(monkeypatch: pytest.MonkeyPatch) -> None:
    """Name the registry host when the Secret holds no auth entry for it."""
    _secret(monkeypatch, {"other.example": {"username": "user", "password": "token"}})

    with pytest.raises(KeyError, match="registry.example not found"):
        registry.registry_credentials("registry.example")


def test_probe_registry_challenge_returns_the_unauthenticated_head_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return the status and challenge of an unauthenticated HEAD, and close the error."""
    error = _http_error(MANIFEST_URL, 401, CHALLENGE)
    requests = _serve(monkeypatch, error)

    assert registry.probe_registry_challenge(MANIFEST_URL) == (401, CHALLENGE)
    assert requests[0].get_method() == "HEAD"
    assert error.closed


def test_fetch_registry_token_exchanges_basic_credentials_at_the_challenge_realm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Send Basic credentials to the challenge realm with the quoted service and scope."""
    requests = _serve(
        monkeypatch,
        _http_error(MANIFEST_URL, 401, CHALLENGE),
        FakeHTTPResponse.from_json({"token": "bearer-token"}),
    )

    assert registry.fetch_registry_token(MANIFEST_URL, "user", "secret") == (
        "bearer-token",
        CHALLENGE,
    )
    token_request = requests[1]
    assert token_request.full_url == (
        "https://gitlab.example/jwt/auth?service=container_registry"
        "&scope=repository%3Agroup/image%3Apull"
    )
    assert token_request.get_header("Authorization") == (
        "Basic " + base64.b64encode(b"user:secret").decode()
    )


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        (
            FakeHTTPResponse(status=200),
            "Unexpectedly accessed manifest without a Bearer challenge",
        ),
        (_http_error(MANIFEST_URL, 403), "Expected 401 challenge, got 403"),
        (_http_error(MANIFEST_URL, 401, 'Basic realm="r"'), "Unparseable registry auth"),
    ],
    ids=["open", "forbidden", "no-bearer-realm"],
)
def test_fetch_registry_token_requires_a_bearer_challenge(
    monkeypatch: pytest.MonkeyPatch, answer: object, message: str
) -> None:
    """Stop before the token request when the registry sends no usable Bearer challenge."""
    requests = _serve(monkeypatch, answer)

    with pytest.raises(RuntimeError, match=message):
        registry.fetch_registry_token(MANIFEST_URL, "user", "secret")
    assert len(requests) == 1


def test_manifest_digest_hashes_the_manifest_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return the digest of the manifest bytes from an authenticated manifest request."""
    body = json.dumps({"config": {"digest": "sha256:config"}}).encode()
    headers = Message()
    headers["Docker-Content-Digest"] = "sha256:header"
    requests = _serve(
        monkeypatch,
        _http_error(MANIFEST_URL, 401, CHALLENGE),
        FakeHTTPResponse.from_json({"token": "bearer-token"}),
        FakeHTTPResponse(body, headers=headers),
    )

    digest = registry.manifest_digest("registry.example:5000/group/image:tag", ("u", "p"))

    assert digest == f"sha256:{hashlib.sha256(body).hexdigest()}"
    assert requests[2].full_url == MANIFEST_URL
    assert requests[2].get_header("Authorization") == "Bearer bearer-token"


def test_manifest_request_accepts_docker_and_oci_image_manifests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ask for both manifest types, because Kaniko pushes OCI and older builds pushed Docker.

    The registry answers 404 when a tag holds an OCI manifest that the request does not
    accept, and that 404 would read as an absent image.
    """
    requests = _serve(
        monkeypatch,
        _http_error(MANIFEST_URL, 401, CHALLENGE),
        FakeHTTPResponse.from_json({"token": "bearer-token"}),
        FakeHTTPResponse(b"{}"),
    )

    registry.manifest_digest("registry.example:5000/group/image:tag", ("u", "p"))

    accepted = {value.strip() for value in requests[2].get_header("Accept").split(",")}
    assert accepted == {
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
    }


@pytest.mark.parametrize("code", [404, 401, 500])
def test_manifest_digest_treats_only_a_manifest_404_as_absent(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    """Return ``None`` only for a manifest 404, and raise every other HTTP status."""
    _serve(
        monkeypatch,
        _http_error(MANIFEST_URL, 401, CHALLENGE),
        FakeHTTPResponse.from_json({"token": "bearer-token"}),
        _http_error(MANIFEST_URL, code),
    )
    reference = "registry.example:5000/group/image:tag"

    if code == 404:
        assert registry.manifest_digest(reference, ("u", "p")) is None
    else:
        with pytest.raises(urllib.error.HTTPError):
            registry.manifest_digest(reference, ("u", "p"))


def test_cli_prints_only_the_digest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Print only the digest, after reading the Secret that the options name."""
    reads = _secret(monkeypatch, {"registry.example:5000": {"username": "u", "password": "p"}})
    looked_up: list[tuple[str, tuple[str, str]]] = []

    def _digest(reference: str, credentials: tuple[str, str]) -> str:
        looked_up.append((reference, credentials))
        return "sha256:" + "a" * 64

    monkeypatch.setattr(registry, "manifest_digest", _digest)
    reference = "registry.example:5000/group/image:tag"

    status = registry.main(
        [reference, "--secret-namespace", "review-ns", "--secret-name", "push-secret"]
    )

    assert status == 0
    assert capsys.readouterr() == ("sha256:" + "a" * 64 + "\n", "")
    assert reads == [("review-ns", "push-secret", (".dockerconfigjson",))]
    assert looked_up == [(reference, ("u", "p"))]


def test_cli_reports_an_absent_manifest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit 1 with a reason, and print nothing on stdout, when the manifest is absent."""
    _secret(monkeypatch, {"registry.example": {"username": "u", "password": "p"}})
    monkeypatch.setattr(registry, "manifest_digest", lambda *args: None)

    assert registry.main(["registry.example/group/image:tag"]) == 1
    assert capsys.readouterr() == (
        "",
        "Registry has no manifest for registry.example/group/image:tag.\n",
    )


def test_cli_repeats_a_lost_lookup_and_prints_the_digest(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Repeat a lookup that lost its request, so a short DNS fault does not fail a build.

    On December 11 six builds of pipeline 97200 published their image, and then one lookup
    failed with ``[Errno -3] Try again`` or ``Network unreachable``.
    """
    _secret(monkeypatch, {"registry.example": {"username": "u", "password": "p"}})
    answers: list[object] = [
        urllib.error.URLError(OSError(-3, "Try again")),
        urllib.error.URLError(OSError(101, "Network unreachable")),
        "sha256:" + "b" * 64,
    ]

    def _digest(*args: object) -> str:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return str(answer)

    delays: list[float] = []
    monkeypatch.setattr(registry, "manifest_digest", _digest)
    monkeypatch.setattr(registry.time, "sleep", delays.append)

    assert registry.main(["registry.example/group/image:tag"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "sha256:" + "b" * 64 + "\n"
    assert delays == [5, 10]
    assert captured.err.splitlines() == [
        "Registry digest lookup for registry.example/group/image:tag failed: "
        "<urlopen error [Errno -3] Try again>. Next try in 5 seconds.",
        "Registry digest lookup for registry.example/group/image:tag failed: "
        "<urlopen error [Errno 101] Network unreachable>. Next try in 10 seconds.",
    ]


@pytest.mark.parametrize(
    ("error", "delays"),
    [
        (urllib.error.URLError(OSError(-3, "Try again")), [5, 10, 20]),
        (_http_error(MANIFEST_URL, 500), []),
        (RuntimeError("Expected 401 challenge, got 403"), []),
    ],
    ids=["lost", "http", "challenge"],
)
def test_cli_reports_a_failed_lookup_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception,
    delays: list[float],
) -> None:
    """Exit 1 with the image and the last error after the lookup gives up.

    A lost request gets four tries. An HTTP status or a bad challenge stops at once, because
    it is an answer from the registry.
    """
    _secret(monkeypatch, {"registry.example": {"username": "u", "password": "p"}})
    calls: list[object] = []

    def _fail(*args: object) -> str:
        calls.append(args)
        raise error

    slept: list[float] = []
    monkeypatch.setattr(registry, "manifest_digest", _fail)
    monkeypatch.setattr(registry.time, "sleep", slept.append)

    assert registry.main(["registry.example/group/image:tag"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert slept == delays
    assert len(calls) == len(delays) + 1
    assert captured.err.splitlines()[-1] == (
        f"Registry digest lookup failed for registry.example/group/image:tag: {error}"
    )


def test_cli_reports_a_secret_without_docker_config(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exit 1 with the Secret name when it has no ``.dockerconfigjson`` key."""
    monkeypatch.setattr(kubectl, "run_json", lambda *args, **kwargs: {"data": {}})

    assert registry.main(["registry.example/group/image:tag"]) == 1
    assert capsys.readouterr().err == (
        "Registry digest lookup failed for registry.example/group/image:tag: "
        "Secret ihv-cenic/gitlab-registry-push is missing required keys: .dockerconfigjson\n"
    )

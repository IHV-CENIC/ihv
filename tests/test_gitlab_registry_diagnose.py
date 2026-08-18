"""Protect direct GitLab registry diagnosis transport owners."""

from __future__ import annotations

from io import BytesIO
from email.message import Message
from pathlib import Path
import urllib.error

import pytest

from scripts.dev import gitlab_registry_challenge as challenge
from scripts.dev import gitlab_registry_diagnose as diagnose
from scripts.dev import gitlab_registry_v4_client as v4


def test_registry_diagnosis_uses_direct_transport_owners() -> None:
    """Keep challenge and API v4 transport out of the command composition owner."""

    assert challenge.__all__ == [
        "RegistryAuthOutcome",
        "classify_registry_401",
        "probe_registry_challenge",
    ]
    assert v4.__all__ == [
        "build_v4_project_url",
        "build_v4_registry_repositories_url",
        "build_v4_registry_tag_url",
        "http_get_json",
        "lookup_v4_registry_tag",
    ]
    assert diagnose.__all__ == ["main"]
    retired_command_exports = [*challenge.__all__, *v4.__all__]
    assert all(not hasattr(diagnose, name) for name in retired_command_exports)

    source = Path(diagnose.__file__).read_text(encoding="utf-8")
    assert "_challenge.probe_registry_challenge(manifest_url)" in source
    assert "_challenge.classify_registry_401(www_authenticate)" in source
    assert "_v4.lookup_v4_registry_tag(" in source


def test_registry_challenge_probe_preserves_unauthenticated_head_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return the Registry v2 status and challenge from an HTTP error response."""

    manifest_url = "https://registry.example/v2/group/image/manifests/latest"
    headers = Message()
    headers["WWW-Authenticate"] = (
        'Bearer realm="https://gitlab.example/jwt/auth",service="container_registry"'
    )
    captured: dict[str, object] = {}

    def _urlopen(request: object, *, timeout: int) -> object:
        """Capture the direct HEAD request and return the fixture challenge."""

        captured.update(request=request, timeout=timeout)
        error = urllib.error.HTTPError(
            manifest_url,
            401,
            "unauthorized",
            headers,
            BytesIO(),
        )
        captured["error"] = error
        raise error

    monkeypatch.setattr(challenge.urllib.request, "urlopen", _urlopen)

    status, header = challenge.probe_registry_challenge(manifest_url)

    assert status == 401
    assert header == headers["WWW-Authenticate"]
    assert captured["request"].get_method() == "HEAD"
    assert captured["timeout"] == 30
    assert captured["error"].closed


def test_v4_url_builders_quote_project_and_tag_paths() -> None:
    """Keep API v4 path identifiers encoded within their endpoint segments."""

    api_base = "https://gitlab.example/api/v4/"

    assert v4.build_v4_project_url(api_base, "group/project") == (
        "https://gitlab.example/api/v4/projects/group%2Fproject"
    )
    assert v4.build_v4_registry_repositories_url(api_base, 17) == (
        "https://gitlab.example/api/v4/projects/17/registry/repositories"
    )
    assert v4.build_v4_registry_tag_url(api_base, 17, 8, "release/candidate") == (
        "https://gitlab.example/api/v4/projects/17/registry/repositories/8/"
        "tags/release%2Fcandidate"
    )


def test_v4_registry_lookup_resolves_project_repository_and_tag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Follow the direct API v4 lookup sequence with one private-token header."""

    api_base = "https://gitlab.example/api/v4"
    project = {"id": 17, "path_with_namespace": "group/project"}
    repository = {"id": 8, "path": "group/project/image"}
    tag = {"name": "release/candidate", "digest": "sha256:abc"}
    responses = iter(
        [
            (200, {}, project),
            (200, {}, [{"id": 7, "path": "group/project/other"}, repository]),
            (200, {}, tag),
        ]
    )
    calls: list[tuple[str, dict[str, str]]] = []

    def _get(url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], object]:
        """Return the next deterministic API response and record its request."""

        calls.append((url, headers))
        return next(responses)

    monkeypatch.setattr(v4, "http_get_json", _get)

    result = v4.lookup_v4_registry_tag(
        api_base,
        "group/project",
        "image",
        "release/candidate",
        "private-token",
    )

    assert result == (project, repository, tag)
    assert calls == [
        (
            "https://gitlab.example/api/v4/projects/group%2Fproject",
            {"PRIVATE-TOKEN": "private-token"},
        ),
        (
            "https://gitlab.example/api/v4/projects/17/registry/repositories",
            {"PRIVATE-TOKEN": "private-token"},
        ),
        (
            "https://gitlab.example/api/v4/projects/17/registry/repositories/8/"
            "tags/release%2Fcandidate",
            {"PRIVATE-TOKEN": "private-token"},
        ),
    ]

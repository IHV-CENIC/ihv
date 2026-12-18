"""Protect the GitLab registry diagnosis command and its API v4 client."""

from __future__ import annotations

from email.message import Message
from io import BytesIO
from urllib.error import HTTPError

import pytest

from k8s.dev import gitlab_registry_diagnose as diagnose
from k8s.dev import gitlab_registry_v4_client as v4


GITLAB_CHALLENGE = (
    'Bearer realm="https://gitlab.example/jwt/auth",'
    'service="container_registry",'
    'scope="repository:group/project/image:pull"'
)


@pytest.mark.parametrize(
    ("header", "classification", "next_step"),
    [
        (
            GITLAB_CHALLENGE,
            "bearer_challenge",
            "V2_NEXT_STEP registry challenge -> use GitLab API v4 metadata lookup before"
            " calling the credentials bad",
        ),
        (
            'Basic realm="registry"',
            "unauthorized",
            "V2_NEXT_STEP registry request failed without a GitLab Bearer challenge",
        ),
        (
            'Bearer realm="https://auth.example/token",service="container_registry"',
            "unauthorized",
            "V2_NEXT_STEP registry request failed without a GitLab Bearer challenge",
        ),
    ],
    ids=["gitlab-bearer", "basic", "other-bearer"],
)
def test_diagnosis_classifies_the_registry_challenge(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    header: str,
    classification: str,
    next_step: str,
) -> None:
    """Print the challenge status, class, and next step for one unauthenticated probe."""

    probed: list[str] = []

    def _probe(manifest_url: str) -> tuple[int, str]:
        probed.append(manifest_url)
        return 401, header

    monkeypatch.setattr(diagnose, "probe_registry_challenge", _probe)

    status = diagnose.main(
        [
            "--project-path",
            "group/project",
            "--registry-repo",
            "group/project/image",
            "--tag",
            "release",
            "--registry-host",
            "registry.example",
            "--skip-v4",
        ]
    )

    assert status == 0
    assert probed == ["https://registry.example/v2/group/project/image/manifests/release"]
    lines = capsys.readouterr().out.splitlines()
    assert lines[:4] == [
        "V2_STATUS 401",
        f"V2_CLASSIFICATION {classification}",
        f"V2_WWW_AUTHENTICATE {header}",
        next_step,
    ]
    if classification == "bearer_challenge":
        assert lines[4:] == [
            "V2_REALM https://gitlab.example/jwt/auth",
            "V2_SERVICE container_registry",
            "V2_SCOPE repository:group/project/image:pull",
        ]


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
            (200, project),
            (200, [{"id": 7, "path": "group/project/other"}, repository]),
            (200, tag),
        ]
    )
    calls: list[tuple[str, str]] = []

    def _get(url: str, token: str) -> tuple[int, object]:
        """Return the next deterministic API response and record its request."""

        calls.append((url, token))
        return next(responses)

    monkeypatch.setattr(v4, "v4_get", _get)

    result = v4.lookup_v4_registry_tag(
        api_base,
        "group/project",
        "image",
        "release/candidate",
        "private-token",
    )

    assert result == (project, repository, tag)
    assert calls == [
        ("https://gitlab.example/api/v4/projects/group%2Fproject", "private-token"),
        ("https://gitlab.example/api/v4/projects/17/registry/repositories", "private-token"),
        (
            "https://gitlab.example/api/v4/projects/17/registry/repositories/8/"
            "tags/release%2Fcandidate",
            "private-token",
        ),
    ]


def test_v4_get_returns_the_status_and_message_of_an_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return GitLab's error body with its status, and send the token in its header."""

    sent = []

    def urlopen(request, timeout):
        sent.append(request.get_header("Private-token"))
        raise HTTPError(
            request.full_url, 404, "Not Found", Message(), BytesIO(b'{"message": "404"}')
        )

    monkeypatch.setattr(v4.urllib.request, "urlopen", urlopen)

    assert v4.v4_get("https://gitlab.example/api/v4/projects/1", "token") == (
        404,
        {"message": "404"},
    )
    assert sent == ["token"]


def test_v4_registry_lookup_stops_at_a_failed_project_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Raise one error with the status, before any repository or tag request."""

    calls = []

    def _get(url: str, token: str) -> tuple[int, object]:
        calls.append(url)
        return 404, {"message": "404 Project Not Found"}

    monkeypatch.setattr(v4, "v4_get", _get)

    with pytest.raises(RuntimeError, match="status 404"):
        v4.lookup_v4_registry_tag(
            "https://gitlab.example/api/v4", "group/project", "image", "tag", "token"
        )
    assert len(calls) == 1

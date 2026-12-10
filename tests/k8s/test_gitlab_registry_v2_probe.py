"""Tests for the GitLab registry v2 probe helpers."""

from __future__ import annotations

from typing import Any
import subprocess

import pytest

from k8s.dev import gitlab_registry_v2_probe as probe
from k8s.dev import gitlab_registry_challenge as challenge
from k8s.dev.registry_secret_helpers import extract_registry_credentials
from k8s.dev.gitlab_registry_v2_probe_helpers import (
    build_basic_auth_header,
    build_manifest_url,
    build_parser,
    build_token_url,
    collect_blob_digests,
    filter_trace_lines,
    parse_www_authenticate,
)


def test_parse_www_authenticate_extracts_realm_service_and_scope() -> None:
    """Verify the Bearer challenge parser captures the realm, service, and repository scope."""
    header = (
        'Bearer realm="https://gitlab.nrp-nautilus.io/jwt/auth",'
        'service="container_registry",'
        'scope="repository:ihv-cenic1/ihv/colmap-runner:pull"'
    )

    parsed = parse_www_authenticate(header)

    assert parsed["scheme"] == "Bearer"
    assert parsed["realm"] == "https://gitlab.nrp-nautilus.io/jwt/auth"
    assert parsed["service"] == "container_registry"
    assert parsed["scope"] == "repository:ihv-cenic1/ihv/colmap-runner:pull"


def test_registry_diagnose_classifies_gitlab_bearer_challenge() -> None:
    """Verify the diagnostic CLI consumes the shared challenge parser directly."""
    header = (
        'Bearer realm="https://gitlab.nrp-nautilus.io/jwt/auth",'
        'service="container_registry",'
        'scope="repository:ihv-cenic1/ihv/colmap-runner:pull"'
    )

    assert (
        challenge.classify_registry_401(header)
        == challenge.RegistryAuthOutcome.BEARER_CHALLENGE
    )
    assert (
        challenge.classify_registry_401('Basic realm="registry"')
        == challenge.RegistryAuthOutcome.UNAUTHORIZED
    )


def test_build_token_url_quotes_service_and_scope() -> None:
    """Verify token URLs percent-encode the scope while preserving the base auth endpoint."""
    token_url = build_token_url(
        "https://gitlab.nrp-nautilus.io/jwt/auth",
        "container_registry",
        "repository:ihv-cenic1/ihv/colmap-runner:pull",
    )

    assert token_url == (
        "https://gitlab.nrp-nautilus.io/jwt/auth?service=container_registry"
        "&scope=repository%3Aihv-cenic1/ihv/colmap-runner%3Apull"
    )


def test_build_basic_auth_header_encodes_credentials() -> None:
    """Verify JWT token exchange requests can authenticate preemptively."""

    assert build_basic_auth_header("gitlab-user", "gitlab-token") == (
        "Basic Z2l0bGFiLXVzZXI6Z2l0bGFiLXRva2Vu"
    )


def test_build_manifest_url_joins_registry_repo_and_tag() -> None:
    """Verify manifest URLs point at the repository/tag manifest endpoint."""
    manifest_url = build_manifest_url(
        "gitlab-registry.nrp-nautilus.io",
        "ihv-cenic1/ihv/colmap-runner",
        "20260414-rebuild3",
    )

    assert manifest_url == (
        "https://gitlab-registry.nrp-nautilus.io/v2/"
        "ihv-cenic1/ihv/colmap-runner/manifests/20260414-rebuild3"
    )


def test_build_parser_uses_registry_probe_defaults() -> None:
    """Verify the shared parser owner keeps the documented default options."""
    args = build_parser().parse_args(
        [
            "--registry-repo",
            "ihv-cenic1/ihv/colmap-runner",
            "--tag",
            "20260414-rebuild3",
        ]
    )

    assert args.registry_repo == "ihv-cenic1/ihv/colmap-runner"
    assert args.tag == "20260414-rebuild3"
    assert args.registry_host == "gitlab-registry.nrp-nautilus.io"
    assert args.secret_namespace == "ihv-cenic"
    assert args.secret_name == "gitlab-registry-push"
    assert args.layer_limit == 1


def test_extract_registry_credentials_accepts_https_prefixed_auth_keys() -> None:
    """Verify credential extraction falls back to ``https://host`` auth entries."""

    dockerconfig = {
        "auths": {
            "https://gitlab-registry.nrp-nautilus.io": {
                "username": "gitlab-user",
                "password": "gitlab-token",
            }
        }
    }

    username, password = extract_registry_credentials(
        dockerconfig,
        "gitlab-registry.nrp-nautilus.io",
    )

    assert username == "gitlab-user"
    assert password == "gitlab-token"


def test_collect_blob_digests_keeps_config_plus_limited_layers() -> None:
    """Verify blob tracing includes the config digest and only the requested layer count."""
    manifest = {
        "config": {"digest": "sha256:config"},
        "layers": [
            {"digest": "sha256:layer-1"},
            {"digest": "sha256:layer-2"},
        ],
    }

    digests = collect_blob_digests(manifest, layer_limit=1)

    assert digests == ["sha256:config", "sha256:layer-1"]


def test_filter_trace_lines_keeps_redirect_and_content_headers() -> None:
    """Verify trace filtering keeps only redirect and content headers from curl output."""
    output = "\n".join(
        [
            "HTTP/2 307 ",
            "location: https://objects.example/blob?X-Amz-Signature=secret",
            "server: envoy",
            "content-type: application/octet-stream",
            "HTTP/2 200 ",
            "docker-content-digest: sha256:abc",
            "content-length: 31519697",
        ]
    )

    assert filter_trace_lines(output) == [
        "HTTP/2 307 ",
        "location: https://objects.example/blob",
        "content-type: application/octet-stream",
        "HTTP/2 200 ",
        "docker-content-digest: sha256:abc",
        "content-length: 31519697",
    ]


@pytest.mark.parametrize(
    "digest_headers",
    [
        {"Docker-Content-Digest": "sha256:registry"},
        {"docker-content-digest": "sha256:registry"},
        {},
    ],
)
def test_complete_registry_probe_renders_acquired_evidence(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    digest_headers: dict[str, str],
) -> None:
    """Print complete acquired evidence with digest precedence and bounded blob traces."""
    header = 'Bearer realm="https://gitlab.example/jwt/auth",service="container_registry",scope="repository:ihv/image:pull"'
    calls: list[str] = []

    def token(*args: Any) -> tuple[str, str]:
        calls.append("token")
        return "fixture-token", header

    def manifest(*args: Any) -> tuple[dict[str, Any], dict[str, str], str]:
        calls.append("manifest")
        return (
            {"config": {"digest": "sha256:config"}, "layers": []},
            {**digest_headers, "Content-Length": "123", "Content-Type": "application/json"},
            "sha256:calculated",
        )

    def trace(*args: Any) -> list[str]:
        assert capsys.readouterr().out == "", "Acquire every trace before printing"
        calls.append("blob")
        return [f"trace-{index}" for index in range(9)]

    monkeypatch.setattr(probe, "load_dockerconfig", lambda *args: {})
    monkeypatch.setattr(
        probe,
        "extract_registry_credentials",
        lambda *args: ("fixture-user", "fixture-password"),
    )
    monkeypatch.setattr(probe, "fetch_registry_token", token)
    monkeypatch.setattr(probe, "fetch_manifest", manifest)
    monkeypatch.setattr(probe, "fetch_blob_trace", trace)
    assert probe.main(["--registry-repo", "ihv/image", "--tag", "fixture"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    digest = "sha256:registry" if digest_headers else "sha256:calculated"
    assert captured.out.splitlines() == [
        f"CHALLENGE {header}",
        "REALM https://gitlab.example/jwt/auth",
        "SERVICE container_registry",
        "SCOPE repository:ihv/image:pull",
        f"MANIFEST_GET 200 {digest} 123 application/json",
        "BLOB_HEAD sha256:config",
        *[f"trace-{index}" for index in range(8)],
    ]
    assert calls == ["token", "manifest", "blob"]
    assert "fixture-token" not in captured.out and "fixture-password" not in captured.out


@pytest.mark.parametrize("failed_digest", ["sha256:config", "sha256:layer"])
def test_complete_probe_failure_prints_no_partial_report(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], failed_digest: str
) -> None:
    """Retain subprocess status and error without printing incomplete acquisition results."""
    monkeypatch.setattr(probe, "load_dockerconfig", lambda *args: {})
    monkeypatch.setattr(
        probe,
        "extract_registry_credentials",
        lambda *args: ("fixture-user", "fixture-password"),
    )
    monkeypatch.setattr(
        probe, "fetch_registry_token", lambda *args: ("fixture-token", "Bearer realm=fixture")
    )
    monkeypatch.setattr(
        probe,
        "fetch_manifest",
        lambda *args: (
            {"config": {"digest": "sha256:config"}, "layers": [{"digest": "sha256:layer"}]},
            {},
            "sha256:calculated",
        ),
    )

    def trace(url: str, token: str) -> list[str]:
        if url.endswith(failed_digest):
            raise subprocess.CalledProcessError(7, "fixture-curl", stderr="fixture denied")
        return ["acquired earlier blob"]

    monkeypatch.setattr(probe, "fetch_blob_trace", trace)
    assert probe.main(["--registry-repo", "ihv/image", "--tag", "fixture"]) == 7
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == "fixture denied"


def test_secret_without_docker_config_exits_with_the_secret_name(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Report a Secret without ``.dockerconfigjson`` as a clean failure, not a traceback."""

    from common.io import kubectl

    monkeypatch.setattr(kubectl, "run_json", lambda *args, **kwargs: {"data": {}})

    assert probe.main(["--registry-repo", "ihv/image", "--tag", "fixture"]) == 1
    assert capsys.readouterr().err == (
        "Secret ihv-cenic/gitlab-registry-push is missing required keys: .dockerconfigjson\n"
    )

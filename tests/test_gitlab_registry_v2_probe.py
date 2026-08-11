"""Tests for the GitLab registry v2 probe helpers."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from scripts.dev import gitlab_registry_v2_probe as probe
from scripts.dev import gitlab_registry_challenge as challenge
from scripts.dev import gitlab_registry_v2_probe_report as probe_report
from scripts.dev.registry_secret_helpers import extract_registry_credentials
from scripts.dev.gitlab_registry_v2_probe_helpers import (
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

    secret = {
        "data": {
            ".dockerconfigjson": base64.b64encode(
                json.dumps(
                    {
                        "auths": {
                            "https://gitlab-registry.nrp-nautilus.io": {
                                "username": "gitlab-user",
                                "password": "gitlab-token",
                            }
                        }
                    }
                ).encode("utf-8")
            ).decode("utf-8")
        }
    }

    username, password = extract_registry_credentials(
        secret,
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


def test_registry_probe_report_renders_direct_typed_evidence() -> None:
    """Keep deterministic operator output in its direct owner without CLI forwarding."""

    challenge = (
        'Bearer realm="https://gitlab.example/jwt/auth",'
        'service="container_registry",scope="repository:ihv/image:pull"'
    )
    lines = probe_report.render_registry_probe_report(
        probe_report.RegistryProbeReport(
            challenge_header=challenge,
            manifest_headers={
                ":status": "200",
                "Docker-Content-Digest": "sha256:registry",
                "Content-Length": "123",
                "Content-Type": "application/json",
            },
            calculated_manifest_digest="sha256:calculated",
            blob_traces=(
                probe_report.RegistryBlobTrace(
                    digest="sha256:config",
                    lines=tuple(f"trace-{index}" for index in range(9)),
                ),
            ),
        )
    )

    assert lines == [
        f"CHALLENGE {challenge}",
        "REALM https://gitlab.example/jwt/auth",
        "SERVICE container_registry",
        "SCOPE repository:ihv/image:pull",
        "MANIFEST_GET 200 sha256:registry 123 application/json",
        "BLOB_HEAD sha256:config",
        *[f"trace-{index}" for index in range(8)],
    ]
    assert probe_report.__all__ == [
        "RegistryBlobTrace",
        "RegistryProbeReport",
        "render_registry_probe_report",
    ]
    assert not hasattr(probe, "render_registry_probe_report")
    source = Path(probe.__file__).read_text(encoding="utf-8")
    assert "_probe_report.render_registry_probe_report(report)" in source

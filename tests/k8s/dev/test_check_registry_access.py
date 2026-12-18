"""Tests for the GitLab registry access probe and its push-Secret read."""

from __future__ import annotations

import base64
import json

from common.io import kubectl
from k8s.dev import check_registry_access
from tests.support.subprocess_test_support import RecordingTextCommandRunner


def test_check_registry_access_reads_the_secret_through_the_kubectl_owner(monkeypatch, capsys):
    """Read the registry Secret through the shared kubectl owner and its text runner."""
    secret_payload = {
        "data": {
            ".dockerconfigjson": base64.b64encode(
                json.dumps(
                    {
                        "auths": {
                            "gitlab-registry.nrp-nautilus.io": {
                                "username": "gitlab-user",
                                "password": "token-value",
                            }
                        }
                    }
                ).encode("utf-8")
            ).decode("utf-8")
        }
    }
    fetch_calls: list[tuple[str, str]] = []
    runner = RecordingTextCommandRunner(stdout=json.dumps(secret_payload))
    monkeypatch.setattr(kubectl, "run_text_command", runner)

    def fake_get(url: str, token: str) -> tuple[int, object]:
        """Record GitLab API requests and return deterministic probe responses."""
        fetch_calls.append((url, token))
        if url.endswith("/projects/ihv-cenic1%2Fihv"):
            return (
                200,
                {
                    "id": 42,
                    "path_with_namespace": "ihv-cenic1/ihv",
                    "container_registry_enabled": True,
                    "container_registry_access_level": "enabled",
                },
            )
        assert url.endswith("/projects/ihv-cenic1%2Fihv/registry/repositories")
        return (200, [{"path": "repo", "status": "ready", "location": "loc"}])

    monkeypatch.setattr(check_registry_access, "v4_get", fake_get)

    exit_code = check_registry_access.main()
    assert runner.calls[0].args == [
        "kubectl",
        "-n",
        "ihv-cenic",
        "get",
        "secret",
        "gitlab-registry-push",
        "-o",
        "json",
    ]

    assert exit_code == 0
    assert [token for _, token in fetch_calls] == ["token-value", "token-value"]
    output = capsys.readouterr().out
    assert "PROJECT_STATUS 200" in output
    assert "REPOS_COUNT 1" in output


def test_check_registry_access_shows_gitlab_message_for_an_http_error(monkeypatch, capsys):
    """Print the status and GitLab's message when the token cannot read the project."""
    monkeypatch.setattr(
        check_registry_access, "registry_credentials", lambda host: ("user", "token")
    )
    monkeypatch.setattr(
        check_registry_access, "v4_get", lambda url, token: (403, {"message": "403 Forbidden"})
    )

    assert check_registry_access.main() == 0
    output = capsys.readouterr().out.splitlines()
    assert output == [
        "PROJECT_STATUS 403",
        '{"message": "403 Forbidden"}',
        "REPOS_STATUS 403",
        '{"message": "403 Forbidden"}',
    ]

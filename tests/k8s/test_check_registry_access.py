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

    def fake_fetch(url: str, token: str) -> tuple[int, str]:
        """Record GitLab API requests and return deterministic probe responses."""
        fetch_calls.append((url, token))
        if url.endswith("/projects/ihv-cenic%2Fihv"):
            return (
                200,
                json.dumps(
                    {
                        "id": 42,
                        "path_with_namespace": "ihv-cenic/ihv",
                        "container_registry_enabled": True,
                        "container_registry_access_level": "enabled",
                    }
                ),
            )
        return (200, json.dumps([{"path": "repo", "status": "ready", "location": "loc"}]))

    monkeypatch.setattr(check_registry_access, "fetch", fake_fetch)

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

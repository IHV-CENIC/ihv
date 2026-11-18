"""Tests for the shared dashboard kubectl subprocess boundary."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from sensors.transport import kubectl_transport
from sensors.purpleair import deployment as purpleair_deployment
from sensors.thingsboard import weather_gov_sync_deployment


def test_run_captures_kubectl_output_and_passes_manifest_on_stdin(monkeypatch) -> None:
    """Keep the direct transport captured, text-based, and failure-checking."""
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(command: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append((command, kwargs))
        return SimpleNamespace(stdout="rendered manifest\n")

    monkeypatch.setattr(kubectl_transport.subprocess, "run", fake_run)

    output = kubectl_transport.run(
        ["apply", "-f", "-"],
        input_text="kind: ConfigMap\n",
    )

    assert output == "rendered manifest\n"
    assert calls == [
        (
            ["kubectl", "apply", "-f", "-"],
            {
                "check": True,
                "capture_output": True,
                "text": True,
                "input": "kind: ConfigMap\n",
            },
        )
    ]


def test_apply_rendered_manifest_uses_the_shared_stdin_transport(monkeypatch) -> None:
    """Apply generated YAML without placing secret-bearing content in arguments."""
    calls: list[tuple[list[str], str | None]] = []

    def fake_run(args: list[str], *, input_text: str | None = None) -> str:
        calls.append((args, input_text))
        return ""

    monkeypatch.setattr(kubectl_transport, "run", fake_run)

    kubectl_transport.apply_rendered_manifest("kind: Secret\n")

    assert calls == [(["apply", "-f", "-"], "kind: Secret\n")]


def test_collector_deployments_do_not_retain_private_transport_copies() -> None:
    """Keep both collector commands on the shared direct kubectl owner."""
    for deployment in (purpleair_deployment, weather_gov_sync_deployment):
        assert "_run_kubectl" not in deployment.__dict__
        assert "_apply_rendered_manifest" not in deployment.__dict__
        source = Path(deployment.__file__).read_text(encoding="utf-8")
        assert "from sensors.transport import kubectl_transport" in source

"""Tests for Kubernetes service-account TLS context construction."""

from __future__ import annotations

from pathlib import Path

from scripts import k8s_service_account


class _Context:
    """Provide the verification flags mutated by the context builder."""

    verify_flags = 0b111


def test_service_account_context_disables_only_strict_x509(monkeypatch) -> None:
    """Retain certificate verification flags other than strict legacy-CA rejection."""

    context = _Context()
    requested_ca_files: list[str] = []

    def fake_create_default_context(*, cafile: str) -> _Context:
        requested_ca_files.append(cafile)
        return context

    monkeypatch.setattr(k8s_service_account.ssl, "VERIFY_X509_STRICT", 0b010)
    monkeypatch.setattr(
        k8s_service_account.ssl,
        "create_default_context",
        fake_create_default_context,
    )

    result = k8s_service_account.build_service_account_ssl_context(Path("cluster-ca.crt"))

    assert result is context
    assert requested_ca_files == ["cluster-ca.crt"]
    assert context.verify_flags == 0b101


def test_service_account_context_supports_pre_strict_python(monkeypatch) -> None:
    """Leave verification flags unchanged when Python lacks the strict flag."""

    context = _Context()
    monkeypatch.delattr(k8s_service_account.ssl, "VERIFY_X509_STRICT", raising=False)
    monkeypatch.setattr(
        k8s_service_account.ssl,
        "create_default_context",
        lambda *, cafile: context,
    )

    assert k8s_service_account.build_service_account_ssl_context() is context
    assert context.verify_flags == 0b111

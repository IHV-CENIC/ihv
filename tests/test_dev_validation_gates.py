"""Regression coverage for repository-wide first-party validation gates."""

from __future__ import annotations

from configparser import DuplicateSectionError
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.dev import check_ini_files, check_nginx_config


def test_ini_validator_rejects_duplicate_sections(tmp_path: Path) -> None:
    """Treat duplicate configuration sections as an actionable lint failure."""

    source = tmp_path / "duplicate.ini"
    source.write_text("[runtime]\nvalue=one\n[runtime]\nvalue=two\n", encoding="utf-8")

    with pytest.raises(DuplicateSectionError):
        check_ini_files.validate_ini_file(source)


def test_nginx_validator_wraps_server_fragment_for_local_parsing(tmp_path: Path) -> None:
    """Keep cluster service names out of the local syntax-check dependency boundary."""

    rendered = check_nginx_config.testable_nginx_config(
        "server { proxy_pass http://map-better-auth:3000/api/auth/; }",
        pid_path=tmp_path / "nginx.pid",
    )

    assert rendered.startswith(f"pid {tmp_path / 'nginx.pid'};\nevents {{}}\nhttp {{\n")
    assert "http://127.0.0.1:3000/api/auth/" in rendered
    assert "map-better-auth" not in rendered


def test_nginx_validator_reports_parser_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Surface Nginx's direct diagnostic when a maintained fragment is invalid."""

    source = tmp_path / "nginx.conf"
    source.write_text("server { invalid; }\n", encoding="utf-8")
    monkeypatch.setattr(check_nginx_config, "require_binary", lambda _name: "/usr/bin/nginx")
    monkeypatch.setattr(
        check_nginx_config,
        "run_text_command",
        lambda _args: SimpleNamespace(returncode=1, stderr="unknown directive", stdout=""),
    )

    with pytest.raises(RuntimeError, match="unknown directive"):
        check_nginx_config.validate_nginx_config(source)

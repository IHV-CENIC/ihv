"""Regression coverage for repository-wide first-party validation gates."""

from __future__ import annotations

from configparser import DuplicateSectionError
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace
from xml.parsers.expat import ExpatError

import pytest

from dev.checks import check_ini_files
from dev.checks import check_nginx_config
from dev.checks import check_plist_files


def test_vscode_python_tools_use_the_maintained_environments() -> None:
    """Keep both IHV Python projects explicit without a legacy default interpreter."""

    settings = Path(".vscode/settings.json").read_text(encoding="utf-8")
    extensions = json.loads(Path(".vscode/extensions.json").read_text(encoding="utf-8"))

    assert '"python.defaultInterpreterPath"' not in settings
    assert '"python-envs.workspaceSearchPaths": [".venv", "map/.venv"]' in settings
    assert settings.count('"envManager": "ms-python.python:venv"') == 2
    assert settings.count('"packageManager": "ms-python.python:pip"') == 2
    assert '"path": "."' in settings
    assert '"path": "map"' in settings
    assert '"mypy-type-checker.importStrategy": "fromEnvironment"' in settings
    assert '"mypy-type-checker.args": ["--config-file", "mypy.ini"]' in settings
    assert '"python.venvPath"' not in settings
    assert {
        "ms-python.python",
        "ms-python.vscode-python-envs",
        "ms-python.mypy-type-checker",
    } <= set(extensions["recommendations"])


def test_ini_validator_rejects_duplicate_sections(tmp_path: Path) -> None:
    """Treat duplicate configuration sections as an actionable lint failure."""

    source = tmp_path / "duplicate.ini"
    source.write_text("[runtime]\nvalue=one\n[runtime]\nvalue=two\n", encoding="utf-8")

    with pytest.raises(DuplicateSectionError):
        check_ini_files.validate_ini_file(source)


@pytest.mark.parametrize(
    ("body", "error"),
    (
        ("<dict><key>Label</key></dict>", ValueError),
        ("<dict><key>Label</key><string>x</dict>", ExpatError),
    ),
)
def test_plist_validator_rejects_malformed_property_lists(
    tmp_path: Path,
    body: str,
    error: type[Exception],
) -> None:
    """Reject a missing dictionary value and unbalanced XML in a property list."""

    source = tmp_path / "agent.plist.tpl"
    source.write_text(f'<?xml version="1.0"?>\n<plist version="1.0">{body}</plist>\n')

    with pytest.raises(error):
        check_plist_files.validate_plist_file(source)


def test_plist_validator_accepts_tracked_templates_and_deleted_paths(tmp_path: Path) -> None:
    """Parse a LaunchAgent template and pass over a tracked path the tree deleted."""

    template = Path("storage/macos/com.ihv.s3-mount.plist.tpl")

    check_plist_files.validate_plist_file(template)
    check_plist_files.validate_plist_file(tmp_path / "deleted.plist.tpl")


@pytest.mark.parametrize(
    ("module", "validator"),
    (
        (check_ini_files, check_ini_files.validate_ini_file),
        (check_nginx_config, check_nginx_config.validate_nginx_config),
        (check_plist_files, check_plist_files.validate_plist_file),
    ),
)
def test_file_validator_commands_bind_shared_path_owner(
    module: ModuleType,
    validator: object,
) -> None:
    """Bind each concrete validator and description directly to shared path dispatch."""

    assert module.main.func.__module__ == "dev.tools.path_validation"
    assert module.main.args == ()
    assert module.main.keywords == {
        "description": module.__doc__,
        "validator": validator,
    }
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "def main(" not in source
    assert "main = partial(" in source
    assert not hasattr(module, "run_path_validation_command")


def test_file_validator_commands_share_ordered_path_dispatch(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep multi-file CLI dispatch on one owner without hiding concrete validators."""

    paths = [tmp_path / "first.conf", tmp_path / "second.conf"]
    ini_paths: list[Path] = []
    nginx_paths: list[Path] = []
    monkeypatch.setitem(check_ini_files.main.keywords, "validator", ini_paths.append)
    monkeypatch.setitem(check_nginx_config.main.keywords, "validator", nginx_paths.append)

    argv = [str(path) for path in paths]
    assert check_ini_files.main(argv) == 0
    assert check_nginx_config.main(argv) == 0
    assert ini_paths == paths
    assert nginx_paths == paths


def test_shared_path_command_uses_process_arguments_when_argv_is_omitted(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Preserve the package entrypoints' no-argument process-dispatch contract."""

    source = tmp_path / "runtime.ini"
    observed: list[Path] = []
    monkeypatch.setattr("sys.argv", ["check_ini_files", str(source)])
    monkeypatch.setitem(check_ini_files.main.keywords, "validator", observed.append)

    assert check_ini_files.main() == 0
    assert observed == [source]


def test_nginx_validator_wraps_server_fragment_for_local_parsing(tmp_path: Path) -> None:
    """Keep cluster service names out of the local syntax-check dependency boundary."""

    rendered = check_nginx_config.testable_nginx_config(
        "upstream map_stac_api {\n  server map-stac-api:8080;\n  keepalive 16;\n}\n"
        "server { server_name _; proxy_pass http://map-better-auth:3000/api/auth/; "
        "proxy_pass https://s3-west.nrp-nautilus.io/bucket/; "
        "proxy_pass http://map_stac_api/; }",
        pid_path=tmp_path / "nginx.pid",
    )

    assert rendered.startswith(f"pid {tmp_path / 'nginx.pid'};\nevents {{}}\nhttp {{\n")
    assert "client_body_temp_path client_body_temp;\n" in rendered
    assert "proxy_temp_path proxy_temp;\n" in rendered
    assert "http://127.0.0.1:3000/api/auth/" in rendered
    assert "map-better-auth" not in rendered
    assert "https://127.0.0.1/bucket/" in rendered
    assert "s3-west.nrp-nautilus.io" not in rendered
    assert "\n  server 127.0.0.1:8080;\n" in rendered
    assert "map-stac-api" not in rendered
    assert "proxy_pass http://map_stac_api/;" in rendered
    assert "server_name _;" in rendered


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

"""Keep isolated SQL integration tests on one complete PostgreSQL 18 installation."""

from pathlib import Path

import pytest

from tests.support.shell_script_test_support import write_executable
from tests.support import postgres_runtime_test_support as support


def write_tools(directory: Path, *, psql_major: int = 18, major: int = 18) -> Path:
    """Create executable tool doubles that report their PostgreSQL versions."""
    directory.mkdir()
    for name in ("initdb", "postgres", "psql"):
        version = psql_major if name == "psql" else major
        write_executable(
            directory / name,
            f"#!/bin/sh\nprintf '%s\\n' '{name} (PostgreSQL) {version}.6'\n",
        )
    return directory


@pytest.fixture
def isolated_discovery(monkeypatch):
    """Exclude installed host tools so selection regressions remain deterministic."""
    monkeypatch.delenv("INFLUX_TEST_POSTGRES_BIN", raising=False)
    monkeypatch.setattr(support, "POSTGRES_18_BIN_DIRS", ())
    monkeypatch.setattr(support.shutil, "which", lambda name: None)


def test_versioned_server_install_wins_over_client_only_path(
    tmp_path, monkeypatch, isolated_discovery
):
    """Use the versioned server installation when PATH contains only client tools."""
    server = write_tools(tmp_path / "server")
    client = write_tools(tmp_path / "client")
    (client / "postgres").unlink()
    monkeypatch.setattr(support, "POSTGRES_18_BIN_DIRS", (server,))
    monkeypatch.setattr(support.shutil, "which", lambda name: str(client / name))
    assert support.postgres_bin_dir() == server


def test_explicit_directory_wins_over_discovery(tmp_path, monkeypatch, isolated_discovery):
    """Retain explicit installation selection when another valid server is installed."""
    selected = write_tools(tmp_path / "selected")
    other = write_tools(tmp_path / "other")
    monkeypatch.setenv("INFLUX_TEST_POSTGRES_BIN", str(selected))
    monkeypatch.setattr(support, "POSTGRES_18_BIN_DIRS", (other,))
    assert support.postgres_bin_dir() == selected


@pytest.mark.parametrize("case", ["missing", "old", "mixed", "broken"])
def test_bad_explicit_directory_fails_without_fallback(
    tmp_path, monkeypatch, isolated_discovery, case
):
    """Reject missing, older, mixed, and unloadable tools without fallback."""
    selected = write_tools(
        tmp_path / "selected",
        major=14 if case == "old" else 18,
        psql_major=14 if case in ("old", "mixed") else 18,
    )
    if case == "missing":
        (selected / "postgres").unlink()
    elif case == "broken":
        (selected / "initdb").write_text("#!/bin/sh\nexit 1\n")
    monkeypatch.setenv("INFLUX_TEST_POSTGRES_BIN", str(selected))
    monkeypatch.setattr(support, "POSTGRES_18_BIN_DIRS", (write_tools(tmp_path / "valid"),))
    with pytest.raises(pytest.fail.Exception, match="working PostgreSQL 18"):
        support.postgres_bin_dir()


def test_old_path_tools_do_not_run_integration_tests(
    tmp_path, monkeypatch, isolated_discovery
):
    """Skip with a version-specific reason when only PostgreSQL 14 is discoverable."""
    old = write_tools(tmp_path / "old", major=14, psql_major=14)
    monkeypatch.setattr(support.shutil, "which", lambda name: str(old / name))
    with pytest.raises(pytest.skip.Exception, match="PostgreSQL 18 server tools"):
        support.postgres_bin_dir()

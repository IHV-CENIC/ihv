"""Regression tests for repo-local MCP script path bootstrapping."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_mcp_script_bootstrap() -> ModuleType:
    """Load the script-local bootstrap module for direct assertions."""
    module_name = "mcp_script_bootstrap_under_test"
    module_path = REPO_ROOT / "mcp" / "scripts" / "mcp_script_bootstrap.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_mcp_script_bootstrap_exposes_repo_paths() -> None:
    """Resolve repo paths without importing the indexer CLI framework."""
    bootstrap = load_mcp_script_bootstrap()

    assert bootstrap.REPO_ROOT == REPO_ROOT
    assert bootstrap.MCP_SRC == REPO_ROOT / "mcp" / "src"


def test_ensure_mcp_src_on_path_adds_path_once(monkeypatch) -> None:
    """Add ``mcp/src`` to ``sys.path`` idempotently through the bootstrap owner."""
    bootstrap = load_mcp_script_bootstrap()
    original_sys_path = list(sys.path)
    filtered_sys_path = [
        entry for entry in original_sys_path if entry != str(bootstrap.MCP_SRC)
    ]
    monkeypatch.setattr(sys, "path", filtered_sys_path)

    assert bootstrap.ensure_mcp_src_on_path() == bootstrap.MCP_SRC
    assert sys.path[0] == str(bootstrap.MCP_SRC)

    bootstrap.ensure_mcp_src_on_path()

    assert sys.path.count(str(bootstrap.MCP_SRC)) == 1

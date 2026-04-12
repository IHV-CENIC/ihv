"""Shared pytest setup for repository tests."""

from __future__ import annotations

import sys

from tests.ihv_test_support import repo_path


REPO_ROOT = repo_path()
sys.path.insert(0, str(REPO_ROOT / "mcp" / "src"))

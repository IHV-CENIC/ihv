"""Tests for the sorter package initialization boundary."""

from __future__ import annotations

import importlib
import sys


def test_sorter_package_does_not_publish_bootstrap_facade() -> None:
    """Keep direct-execution bootstrap behavior out of package imports."""

    sys.modules.pop("ihv_sorter", None)
    import_paths = list(sys.path)
    ihv_sorter = importlib.import_module("ihv_sorter")

    assert sys.path == import_paths
    assert "direct_script_bootstrap" not in ihv_sorter.__dict__
    assert "bootstrap_sorter_paths" not in ihv_sorter.__dict__
    assert "__all__" not in ihv_sorter.__dict__

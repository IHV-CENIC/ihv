"""Tests for the sorter package initialization boundary."""

from __future__ import annotations

import importlib
from importlib.util import find_spec
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]


SORTER_MODULES_WITH_RETIRED_BOOTSTRAP = (
    "scripts.ihv_sorter.dji_capture_keys",
    "scripts.ihv_sorter.kmz_source",
    "scripts.ihv_sorter.sort_unsorted_media_by_block",
)


def test_sorter_package_does_not_restore_direct_execution_bootstrap() -> None:
    """Keep sorter modules on package imports without path-mutating fallback code."""

    sys.modules.pop("scripts.ihv_sorter", None)
    import_paths = list(sys.path)
    sorter = importlib.import_module("scripts.ihv_sorter")

    assert sys.path == import_paths
    assert find_spec("ihv_sorter") is None
    assert find_spec("scripts.ihv_sorter.direct_script_bootstrap") is None
    assert 'repo_root / "scripts"' not in (REPO_ROOT / "tests" / "conftest.py").read_text(
        encoding="utf-8"
    )
    assert "direct_script_bootstrap" not in sorter.__dict__
    assert "bootstrap_sorter_paths" not in sorter.__dict__
    assert "__all__" not in sorter.__dict__

    for module_name in SORTER_MODULES_WITH_RETIRED_BOOTSTRAP:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "direct_script_bootstrap" not in source
        assert "bootstrap_sorter_paths" not in source

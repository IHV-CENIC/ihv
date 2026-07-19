"""Tests for the sorter package initialization boundary."""

from __future__ import annotations

import importlib
from importlib.util import find_spec
from pathlib import Path
import sys


SORTER_MODULES_WITH_RETIRED_BOOTSTRAP = (
    "ihv_sorter.kmz_source",
    "ihv_sorter.sort_unsorted_media_by_block",
)


def test_sorter_package_does_not_restore_direct_execution_bootstrap() -> None:
    """Keep sorter modules on package imports without path-mutating fallback code."""

    sys.modules.pop("ihv_sorter", None)
    import_paths = list(sys.path)
    ihv_sorter = importlib.import_module("ihv_sorter")

    assert sys.path == import_paths
    assert find_spec("ihv_sorter.direct_script_bootstrap") is None
    assert "direct_script_bootstrap" not in ihv_sorter.__dict__
    assert "bootstrap_sorter_paths" not in ihv_sorter.__dict__
    assert "__all__" not in ihv_sorter.__dict__

    for module_name in SORTER_MODULES_WITH_RETIRED_BOOTSTRAP:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "direct_script_bootstrap" not in source
        assert "bootstrap_sorter_paths" not in source

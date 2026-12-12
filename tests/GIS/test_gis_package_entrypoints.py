"""Regression coverage for GIS package-only command entrypoints."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path


GIS_MODULES_WITH_RETIRED_BOOTSTRAPS = (
    "GIS.kmz.create_sensor_block_kmz",
    "GIS.kmz.create_sensor_label_kmz",
    "GIS.kmz.organize_ihv_kmz_photos",
    "GIS.scripts.enrich_sensor_sheet_blocks",
    "GIS.scripts.enrich_sensor_sheet_inventory",
    "GIS.scripts.enrich_sensor_sheet_postgis",
    "GIS.scripts.extract_ugcs_route_boundaries",
    "GIS.scripts.extract_ugcs_route_summaries",
)

ELEMENTTREE_KMZ_COMMAND_MODULES = (
    "GIS.kmz.add_block_labels_to_kmz",
    "GIS.kmz.create_sensor_block_kmz",
    "GIS.kmz.create_sensor_label_kmz",
    "GIS.kmz.normalize_ihv_kmz",
    "GIS.kmz.reorganize_kmz_presentation",
)


def test_gis_entrypoints_do_not_restore_direct_execution_bootstraps() -> None:
    """Keep GIS entrypoints on package imports without path-mutating fallback modules."""

    assert find_spec("GIS.kmz.direct_script_bootstrap") is None
    assert find_spec("GIS.scripts.direct_script_bootstrap") is None

    for module_name in GIS_MODULES_WITH_RETIRED_BOOTSTRAPS:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "direct_script_bootstrap" not in source
        assert "bootstrap_repo_root" not in source


def test_elementtree_kmz_commands_use_the_complete_shared_cli_lifecycle() -> None:
    """Keep parser, execution, error, and reporting orchestration in the KMZ command owner."""

    for module_name in ELEMENTTREE_KMZ_COMMAND_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert "from GIS.kmz.kmz_command import run_kmz_cli" in source
        assert "build_kmz_argument_parser" not in source
        assert "run_kmz_command" not in source
        assert ".parse_args(" not in source

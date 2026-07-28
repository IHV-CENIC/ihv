"""Tests for the shared Dagster default-schema owner."""

from __future__ import annotations

from importlib import import_module
import sys
from pathlib import Path
from types import ModuleType

from map.ingestion.dagster_schema import config_schema_from_defaults


class _FakeField:
    """Record the Dagster field arguments without requiring the optional dependency."""

    def __init__(self, dagster_type: object, *, default_value: object) -> None:
        """Store one fake config field's type and default.

        Args:
            dagster_type: Sentinel type passed by the caller.
            default_value: Default value resolved from the owner's settings.
        """

        self.dagster_type = dagster_type
        self.default_value = default_value


def _fake_asset(**options: object):
    """Return an asset decorator that retains its supplied schema for assertions.

    Args:
        **options: Dagster asset decorator options, including ``config_schema``.

    Returns:
        A decorator that attaches the requested schema to its wrapped function.
    """

    def decorate(function):
        """Attach the fake Dagster configuration schema to one asset function.

        Args:
            function: Asset function declared by the specialized module.

        Returns:
            The unchanged function with its test-visible schema attached.
        """

        function.config_schema = options["config_schema"]
        return function

    return decorate


def _assert_asset_schema(
    asset: object,
    defaults: dict[str, object],
    field_types: dict[str, object],
) -> None:
    """Assert that an imported asset preserves the declared fields, types, and defaults.

    Args:
        asset: Fake-decorated asset function carrying a test-visible configuration schema.
        defaults: Source defaults for the asset's declared config keys.
        field_types: Expected fake Dagster type for each declared config key.
    """

    schema = asset.config_schema
    assert set(schema) == set(field_types)
    assert {name: field.dagster_type for name, field in schema.items()} == field_types
    assert {name: field.default_value for name, field in schema.items()} == {
        name: defaults[name] for name in field_types
    }


def test_config_schema_from_defaults_pairs_each_type_with_its_named_default(
    monkeypatch,
) -> None:
    """The common schema owner retains the requested fields and defaults."""

    fake_dagster = ModuleType("dagster")
    fake_dagster.Field = _FakeField
    monkeypatch.setitem(sys.modules, "dagster", fake_dagster)

    schema = config_schema_from_defaults(
        {"apply": False, "output_path": "/tmp/report.json"},
        {"apply": "Bool", "output_path": "String"},
    )

    assert set(schema) == {"apply", "output_path"}
    assert schema["apply"].dagster_type == "Bool"
    assert schema["apply"].default_value is False
    assert schema["output_path"].dagster_type == "String"
    assert schema["output_path"].default_value == "/tmp/report.json"


def test_specialized_assets_do_not_restore_private_default_to_field_adapters() -> None:
    """Direct and selected-set assets must use the canonical schema builder."""

    repo_root = Path(__file__).parents[1]
    for relative_path in (
        "map/ingestion/dagster_direct_odm_batch_assets.py",
        "map/ingestion/dagster_sorted_odm_assets.py",
        "map/ingestion/dagster_sorted_extractor_assets.py",
    ):
        source = (repo_root / relative_path).read_text(encoding="utf-8")

        assert "config_schema_from_defaults as _config_schema_from_defaults" in source
        assert "def _config_field" not in source


def test_specialized_assets_keep_their_dagster_schema_contracts_without_dagster(
    monkeypatch,
) -> None:
    """Specialized assets retain their configuration fields through the shared owner."""

    fake_dagster = ModuleType("dagster")
    fake_dagster.Bool = "Bool"
    fake_dagster.Field = _FakeField
    fake_dagster.Int = "Int"
    fake_dagster.MetadataValue = object
    fake_dagster.Output = object
    fake_dagster.String = "String"
    fake_dagster.asset = _fake_asset
    module_names = (
        "map.ingestion.dagster_direct_odm_batch_assets",
        "map.ingestion.dagster_sorted_odm_assets",
        "map.ingestion.dagster_sorted_extractor_assets",
    )

    with monkeypatch.context() as isolated_modules:
        isolated_modules.setitem(sys.modules, "dagster", fake_dagster)
        for module_name in module_names:
            isolated_modules.delitem(sys.modules, module_name, raising=False)
        direct_assets, sorted_odm_assets, extractor_assets = (
            import_module(module_name) for module_name in module_names
        )

        _assert_asset_schema(
            direct_assets.map_direct_odm_batch,
            direct_assets._DIRECT_ODM_BATCH_DEFAULTS,
            {
                "approval_manifest_path": "String",
                "approved_by": "String",
                "create_approval": "Bool",
                "metadata_report_path": "String",
                "report_root": "String",
                "store_kind": "String",
                "store_root": "String",
                "submit": "Bool",
                "titiler_url": "String",
            },
        )
        _assert_asset_schema(
            sorted_odm_assets.map_sorted_odm_01_plan,
            sorted_odm_assets._SORTED_ODM_PIPELINE_DEFAULTS,
            {
                "metadata_report_path": "String",
                "plan_output_path": "String",
                "public_s3_base_url": "String",
                "selected_set_id": "String",
            },
        )
        _assert_asset_schema(
            sorted_odm_assets.map_sorted_odm_02_scaleodm_submission,
            sorted_odm_assets._SORTED_ODM_PIPELINE_DEFAULTS,
            {
                "apply_scaleodm": "Bool",
                "scaleodm_submission_output_path": "String",
                "scaleodm_url": "String",
            },
        )
        _assert_asset_schema(
            sorted_odm_assets.map_sorted_odm_03_stac_registration,
            sorted_odm_assets._SORTED_ODM_PIPELINE_DEFAULTS,
            {
                "stac_registration_output_path": "String",
                "store_kind": "String",
                "store_root": "String",
            },
        )
        _assert_asset_schema(
            extractor_assets.map_sorted_extractor,
            extractor_assets._SORTED_EXTRACTOR_DEFAULTS,
            {
                "apply_extraction": "Bool",
                "endpoint_url": "String",
                "extractor_local_root": "String",
                "extractor_s3_temp_root": "String",
                "extractor_workers": "Int",
                "max_extractor_input_bytes": "Int",
                "max_extractor_media_files": "Int",
                "max_extractor_output_bytes": "Int",
                "output_path": "String",
                "selected_set_path": "String",
                "s3_uri": "String",
            },
        )

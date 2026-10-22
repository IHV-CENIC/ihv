"""Require each shared content setting to invalidate both media report caches."""

from dataclasses import replace

import pytest

from ingestion.media_report_content_options import MediaReportContentOptions
from ingestion.metadata_report_options import MetadataReportOptions
from ingestion.sorted_set_report_cache import sorted_set_report_cache_path
from ingestion.unsorted_intake_options import UnsortedIntakeOptions
from ingestion.unsorted_set_report_cache import unsorted_set_report_cache_path

CONTENT_FIELDS = [
    name
    for name, value in vars(MediaReportContentOptions).items()
    if isinstance(value, property)
]


def _cache_path(config, revision=None):
    """Use each workflow's public cache path contract with the same empty inventory."""
    if isinstance(config, MetadataReportOptions):
        return sorted_set_report_cache_path(
            config, "bucket", "IHV/SORTED", "set", [], boundary_revision=revision
        )
    return unsorted_set_report_cache_path(config, "set", [], boundary_revision=revision)


@pytest.mark.parametrize("options", [MetadataReportOptions, UnsortedIntakeOptions])
@pytest.mark.parametrize("field", CONTENT_FIELDS)
def test_each_shared_content_setting_invalidates_each_workflow_cache(options, field):
    """Avoid stale report reuse when one extraction or spatial choice changes."""
    config = options(set_report_cache_root="s3://fixture/cache")
    original = getattr(config, field)
    changed = (
        not original
        if isinstance(original, bool)
        else original + 1
        if isinstance(original, int)
        else "fixture-setting"
    )
    assert _cache_path(config) != _cache_path(replace(config, **{field: changed}))


@pytest.mark.parametrize("options", [MetadataReportOptions, UnsortedIntakeOptions])
def test_boundary_revision_invalidates_each_workflow_cache(options):
    """Keep the boundary snapshot revision in each independent cache identity."""
    config = options(set_report_cache_root="s3://fixture/cache")
    assert _cache_path(config) != _cache_path(config, "new-boundary-revision")

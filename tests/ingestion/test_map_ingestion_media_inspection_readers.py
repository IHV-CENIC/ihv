"""Shared reader inputs preserve loader selection and extractor identity."""

import pytest
from ingestion.media import media_set_record_options as owner
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions


@pytest.mark.parametrize("single_selected", [False, True])
@pytest.mark.parametrize("batch_selected", [False, True])
def test_media_readers_preserve_single_and_batch_selection(
    monkeypatch, single_selected, batch_selected
) -> None:
    """An injected single reader suppresses only the implicit batch reader."""

    def default_single(*_):
        """Return empty GPS evidence from the default single reader."""
        return {}

    def default_batch(*_):
        """Return empty GPS evidence from the default batch reader."""
        return {}

    def single(*_):
        """Return empty GPS evidence from the injected single reader."""
        return {}

    def batch(*_):
        """Return empty GPS evidence from the injected batch reader."""
        return {}

    calls = []

    def single_factory(sample_every):
        """Record the configured sampling interval without reading media."""
        calls.append(("single", sample_every))
        return default_single

    def batch_factory(sample_every):
        """Record implicit batch selection without reading media."""
        calls.append(("batch", sample_every))
        return default_batch

    monkeypatch.setattr(owner, "_embedded_gps_loader", single_factory)
    monkeypatch.setattr(owner, "_embedded_gps_batch_loader", batch_factory)
    readers = owner.MediaInspectionReaders(
        embedded_gps_loader=single if single_selected else None,
        embedded_gps_batch_loader=batch if batch_selected else None,
    )
    assert calls == []
    result = owner.build_media_set_record_options(
        UnsortedIntakeOptions(embedded_gps_sample_every=7),
        sorted_prefix="sorted",
        max_sets=None,
        readers=readers,
    )
    assert result.embedded_gps_loader is (single if single_selected else default_single)
    expected_batch = batch if batch_selected else None if single_selected else default_batch
    assert result.embedded_gps_batch_loader is expected_batch
    expected_calls = [] if single_selected else [("single", 7)]
    if not single_selected and not batch_selected:
        expected_calls.append(("batch", 7))
    assert calls == expected_calls


def test_media_readers_preserve_sidecar_and_extractor_objects() -> None:
    """Reader transport objects reach set inspection without replacement or execution."""

    def sidecar(*_):
        """Reject any premature sidecar read."""
        raise AssertionError("unexpected sidecar read")

    def runner(*_):
        """Reject any premature extractor execution."""
        raise AssertionError("unexpected extractor execution")

    def rasterio(*_):
        """Reject any premature raster read."""
        raise AssertionError("unexpected raster read")

    result = owner.build_media_set_record_options(
        UnsortedIntakeOptions(),
        sorted_prefix="sorted",
        max_sets=2,
        readers=owner.MediaInspectionReaders(
            sidecar_loader=sidecar,
            extractor_runner=runner,
            rasterio_reader=rasterio,
        ),
    )
    assert result.sidecar_loader is sidecar
    assert result.extractor_output_config.runner is runner
    assert result.extractor_output_config.rasterio_reader is rasterio
    assert result.max_sets == 2

"""Tests for sorter orchestration GPS settings."""

from __future__ import annotations

from types import SimpleNamespace

from scripts.ihv_sorter import orchestration_gps_settings


def _args(**kwargs: object) -> SimpleNamespace:
    """Build an argparse-like namespace for GPS settings tests."""
    defaults = {
        "exiftool": None,
        "no_exiftool": False,
        "sample_density": 5,
        "max_points_per_file": 20,
        "folder_density": 4,
        "force_sidecar_and_metadata": False,
    }
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_build_gps_assignment_settings_normalizes_sampling_and_exiftool() -> None:
    """Resolve exiftool state and normalize lower-bound sampling values."""
    block_polygons = {"A": [[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]]}
    block_bounds = {"A": [(0.0, 0.0, 1.0, 1.0)]}

    settings = orchestration_gps_settings.build_gps_assignment_settings(
        _args(
            exiftool="/custom/exiftool",
            sample_density=0,
            max_points_per_file=-2,
            folder_density=8,
            force_sidecar_and_metadata=True,
        ),
        s3ctx=None,
        block_polygons=block_polygons,
        block_bounds=block_bounds,
    )

    assert settings.block_polygons is block_polygons
    assert settings.block_bounds is block_bounds
    assert settings.use_exiftool is True
    assert settings.exiftool_cmd == "/custom/exiftool"
    assert settings.sample_every == 1
    assert settings.max_points == 0
    assert settings.folder_density == 8
    assert settings.force_sidecar_and_metadata is True


def test_build_gps_assignment_settings_uses_default_exiftool_command(
    monkeypatch,
    capsys,
) -> None:
    """Use the default exiftool command label when runtime resolution has no path."""
    monkeypatch.setattr(orchestration_gps_settings.shutil, "which", lambda command: None)

    settings = orchestration_gps_settings.build_gps_assignment_settings(
        _args(no_exiftool=True),
        s3ctx=None,
        block_polygons={},
        block_bounds={},
    )

    assert settings.use_exiftool is False
    assert settings.exiftool_cmd == "exiftool"
    assert settings.sample_every == 5
    assert settings.max_points == 20
    assert "embedded metadata disabled via --no-exiftool" in capsys.readouterr().err


def test_build_gps_assignment_settings_warns_when_exiftool_is_unavailable(
    monkeypatch,
    capsys,
) -> None:
    """Keep the sorter in sidecar-only mode when ExifTool is absent from PATH."""

    monkeypatch.setattr(orchestration_gps_settings.shutil, "which", lambda command: None)

    settings = orchestration_gps_settings.build_gps_assignment_settings(
        _args(),
        s3ctx=None,
        block_polygons={},
        block_bounds={},
    )

    assert settings.use_exiftool is False
    assert settings.exiftool_cmd == "exiftool"
    assert "exiftool not available in PATH" in capsys.readouterr().err

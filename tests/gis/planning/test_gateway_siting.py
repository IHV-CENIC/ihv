"""Verify reusable terrain screening without live GIS services or incident data."""

from pathlib import Path

import numpy as np
import pytest

from gis.planning.gateway_siting import TerrainStudy, main, rank_sites


def study_with_terrain(terrain: np.ndarray) -> TerrainStudy:
    """Build a metric grid with one target for geometric test cases."""
    return TerrainStudy(
        terrain.astype(np.float32),
        [0, 1, 0, float(len(terrain)), 0, -1],
        [("block", np.array([[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]], dtype=float))],
        ["sensor"],
        np.array([[min(8.5, terrain.shape[1] - 0.5), min(5.5, terrain.shape[0] - 0.5)]]),
        np.array([1.0]),
    )


def test_interpolation_preserves_historical_sampling_modes() -> None:
    """Nearest-cell and bilinear sampling produce distinct known elevations."""
    study = study_with_terrain(np.array([[0, 10], [20, 30]]))
    assert study.elevation(np.array([1.0, 1.0])) == 15
    study.interpolation = "nearest"
    assert study.elevation(np.array([1.0, 1.0])) == 30


def test_ridge_obstructs_an_otherwise_clear_path() -> None:
    """A terrain ridge reduces visibility and adds an obstruction penalty."""
    study = study_with_terrain(np.zeros((10, 10)))
    site = np.array([[1.5, 5.5]])
    flat_score, flat_visibility, flat_clearance, distance = study.assess(site, 3)
    assert flat_visibility.tolist() == [1]
    assert flat_clearance[0, 0] > 1.2
    assert distance.tolist() == [[7]]
    study.terrain[:, 5] = 20
    hill_score, hill_visibility, hill_clearance, _ = study.assess(site, 3)
    assert hill_visibility.tolist() == [0]
    assert hill_clearance[0, 0] < -15
    assert hill_score[0] > flat_score[0]


def test_empty_candidate_search_reports_an_error() -> None:
    """An empty grid fails explicitly instead of writing a misleading ranking."""
    study = study_with_terrain(np.zeros((10, 10)))
    with pytest.raises(ValueError, match="No candidate sites"):
        rank_sites(study, np.empty((0, 2)), [3], 100, 3, None)


def test_invalid_spacing_rejected_before_loading_inputs(tmp_path: Path) -> None:
    """Reject zero spacing before trying to read absent terrain files."""
    with pytest.raises(SystemExit) as error:
        main(
            [
                "--data-dir",
                str(tmp_path),
                "--weights",
                str(tmp_path / "absent.json"),
                "--output-dir",
                str(tmp_path / "output"),
                "--spacing",
                "0",
            ]
        )
    assert error.value.code == 2
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("point", [[float("nan"), 0], [1, 2, 3], [1000, 1000]])
def test_invalid_or_uncovered_coordinates_are_rejected(point: list[float]) -> None:
    """Never substitute raster-edge elevations for absent terrain coverage."""
    study = study_with_terrain(np.zeros((10, 10)))
    with pytest.raises(ValueError, match="Coordinates"):
        study.elevation(np.asarray(point))

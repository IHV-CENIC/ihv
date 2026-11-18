"""Complete set GPS evidence preserves altitude and geometry provenance."""

import pytest

from ingestion.media.gps_metadata_summary import GpsEvidence, SetGpsEvidence


@pytest.mark.parametrize("source", ["m3m", "phone", "I360"])
def test_set_gps_altitude_uses_only_direct_evidence(source) -> None:
    """Sidecars win over embedded altitude, and I360 omits set altitude entirely."""
    sidecar_altitude = {"average_altitude_m": 10}
    embedded_altitude = {"average_altitude_m": 20}
    gps = SetGpsEvidence(
        GpsEvidence({}, (), sidecar_altitude),
        GpsEvidence({}, (), embedded_altitude),
        GpsEvidence({}, (), {"average_altitude_m": 30}),
    )
    assert gps.altitude_for_source(source) == ({} if source == "I360" else sidecar_altitude)
    embedded_only = SetGpsEvidence(GpsEvidence({}, (), {}), gps.embedded, gps.inferred)
    assert embedded_only.altitude_for_source(source) == (
        {} if source == "I360" else embedded_altitude
    )


def test_set_gps_geometry_provenance_detaches_only_inferred_projection() -> None:
    """Inferred labels retain source order without changing the caller's geometry."""
    geometry = {"type": "LineString", "coordinates": [[1, 2], [3, 4]]}
    gps = SetGpsEvidence(
        GpsEvidence({}, ((1, 2),), {}),
        GpsEvidence({}, ((3, 4),), {}),
        GpsEvidence({}, ((5, 6),), {}),
    )
    projected = gps.geometry_with_provenance(geometry)
    assert projected == {
        **geometry,
        "geometry_source": "embedded_gps+sidecar_gps+i360_timestamp_match",
        "sources": ["embedded_gps", "sidecar_gps", "i360_timestamp_match"],
    }
    assert projected is not geometry
    assert "sources" not in geometry
    assert gps.embedded_and_inferred_points == ((3, 4), (5, 6))
    direct = SetGpsEvidence(gps.sidecar, gps.embedded, GpsEvidence({}, (), {}))
    assert direct.geometry_with_provenance(geometry) is geometry
    assert gps.geometry_with_provenance(None) is None

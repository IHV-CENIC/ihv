"""Check that the map page CSP allows only the approved sensor reading origins."""

from pathlib import Path
import re

ROOT = Path(__file__).parents[3]


def test_sensor_chart_csp_allows_only_the_approved_reading_origin() -> None:
    """Allow the existing anonymous API while retaining strict script and style policies."""
    source = (ROOT / "map/frontend/index.html").read_text()
    origins = set(re.search(r"connect-src ([^;\"]+)", source).group(1).split())
    assert origins == {
        "'self'",
        "https://tile.openstreetmap.org",
        "https://tile.opentopomap.org",
        "https://server.arcgisonline.com",
        "https://s3-west.nrp-nautilus.io",
        "https://nrp-thingsboard-influxdb.nrp-nautilus.io",
    }
    assert "script-src 'self';" in source
    assert "style-src 'self';" in source

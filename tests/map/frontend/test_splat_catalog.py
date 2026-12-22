"""List published splats from the viewer catalog and open each one in the shared viewer."""

from pathlib import Path

ROOT = Path(__file__).parents[3]


def test_map_offers_published_splats_as_a_top_bar_panel() -> None:
    """Put the splat menu in the map, and load the published splats once from the catalog."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    hook = (ROOT / "map/frontend/src/hooks/usePublishedSplats.ts").read_text()

    assert "<SplatControls" in app
    assert "loadPublishedSplats()" in hook
    assert '"unavailable"' in hook

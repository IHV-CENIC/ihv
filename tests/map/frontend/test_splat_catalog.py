"""List published splats from the viewer catalog and open each one in the shared viewer."""

from pathlib import Path

ROOT = Path(__file__).parents[3]


def test_map_offers_published_splats_as_a_top_bar_panel() -> None:
    """Show published splats beside the other layer menus and keep one menu open at a time."""
    app = (ROOT / "map/frontend/src/MapApp.tsx").read_text()
    panel = (ROOT / "map/frontend/src/components/MapControlPanel.tsx").read_text()
    controls = (ROOT / "map/frontend/src/components/SplatControls.tsx").read_text()
    hook = (ROOT / "map/frontend/src/hooks/usePublishedSplats.ts").read_text()

    assert "<SplatControls" in app
    assert '"panel:splats": panelId === "panel:splats" ? expanded : false' in panel
    assert 'panelId="panel:splats"' in controls
    assert "href={splat.viewerUrl}" in controls
    assert 'rel="noopener"' in controls and 'target="_blank"' in controls
    assert "loadPublishedSplats()" in hook
    assert '"unavailable"' in hook

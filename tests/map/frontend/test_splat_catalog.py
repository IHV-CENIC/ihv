"""Load the published splats from the viewer catalog for the map splat menu."""

from pathlib import Path

ROOT = Path(__file__).parents[3]


def test_splat_menu_loads_published_splats_once() -> None:
    """Load the published splats once, and mark the menu unavailable when the import fails."""
    hook = (ROOT / "map/frontend/src/hooks/usePublishedSplats.ts").read_text()

    assert "loadPublishedSplats()" in hook
    assert '"unavailable"' in hook

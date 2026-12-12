"""Apply catalog raster visibility and opacity only to layers that the current style holds."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).parents[3]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {applyCatalogRasterState} = await import(
 pathToFileURL(process.cwd() + '/map/frontend/src/mapCatalogRaster.ts'));
const calls = [];
// A basemap switch removed layer b. The new style has not added it again yet.
const present = new Set(['a', 'c']);
const map = {
 getLayer: (id) => (present.has(id) ? {id} : undefined),
 setLayoutProperty: (id, name, value) => calls.push([id, name, value]),
 setPaintProperty: (id, name, value) => calls.push([id, name, value]),
};
const datasets = [
 {layerId: 'a', enabled: true, date: '2026-06-01'},
 {layerId: 'b', enabled: true, date: '2026-06-01'},
 {layerId: 'c', enabled: false, date: '2026-06-01'},
];
const opacity = (id) => (id === 'a' ? 40 : 100);
applyCatalogRasterState(map, datasets, {isVisible: () => true, opacity, selectedDate: null});
assert.deepEqual(calls, [
 ['a', 'visibility', 'visible'], ['a', 'raster-opacity', 0.4],
 ['c', 'visibility', 'none'], ['c', 'raster-opacity', 1],
]);
calls.length = 0;
const apply = (isVisible, selectedDate) =>
 applyCatalogRasterState(map, datasets, {isVisible, opacity, selectedDate});
apply(() => true, '2026-07-01');
assert.deepEqual(calls.filter(([, name]) => name === 'visibility'),
 [['a', 'visibility', 'none'], ['c', 'visibility', 'none']]);
calls.length = 0;
apply((id) => id !== 'a', null);
assert.deepEqual(calls[0], ['a', 'visibility', 'none']);
console.log('ok');
"""


def test_catalog_rasters_skip_layers_a_style_change_removed() -> None:
    """Visibility and opacity reach present layers only, with date and toggle rules applied."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"

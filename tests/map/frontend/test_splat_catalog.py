"""List published splats from the viewer catalog and open each one in the shared viewer."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).parents[3]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const cwd = process.cwd();
const catalog = await import(pathToFileURL(cwd + '/map/frontend/src/mapSplatCatalog.ts'));
const sha = (digit) => digit.repeat(64);
const trials = {
  experiment: {publication: 'experiment', block: 'P', captureDate: '2026-07-24',
               label: 'Trial', file: `data/experiments/trial-${sha('1')}.ply`},
  older: {publication: 'published', block: 'P', captureDate: '2026-06-01', label: 'June',
          file: `data/published/P/2026-06-01/drone/${sha('2')}/splat.ply`},
  newer: {publication: 'published', block: 'P', captureDate: '2026-07-24', label: 'July',
          file: `data/published/P/2026-07-24/drone/${sha('3')}/splat.ply`},
  north: {publication: 'published', block: 'B North', captureDate: '2026-07-13',
          label: 'North',
          file: `data/published/B North/2026-07-13/i360/${sha('4')}/splat.ply`},
  'odd key': {publication: 'published', block: 'B North', captureDate: '2026-07-01',
              label: 'Odd',
              file: `data/published/B North/2026-07-01/i360/${sha('5')}/splat.ply`},
  mutable: {publication: 'published', block: 'P', captureDate: '2026-08-01', label: 'Mutable',
            file: 'data/published/P/2026-08-01/drone/latest/splat.ply'},
  unplaced: {publication: 'published', captureDate: '2026-08-02', label: 'No block',
             file: `data/published/P/2026-08-02/drone/${sha('6')}/splat.ply`},
};
const splats = catalog.publishedSplats(trials);
assert.deepEqual(splats.map((splat) => splat.key), ['north', 'odd key', 'newer', 'older']);
assert.deepEqual(splats[2], {
  key: 'newer', label: 'July', block: 'P', captureDate: '2026-07-24', sha256: sha('3'),
  viewerUrl: '/splats/?model=newer',
});
assert.equal(splats[1].viewerUrl, '/splats/?model=odd%20key');
assert.deepEqual(catalog.publishedSplats(null), []);
assert.deepEqual(
  catalog.groupSplatsByBlock(splats).map(([block, items]) => [block, items.length]),
  [['B North', 2], ['P', 2]],
);

const real = await import(pathToFileURL(cwd + '/splat/review/public/direction-trials.js'));
const published = catalog.publishedSplats(real.directionTrials);
const accepted = published.find((splat) => splat.key === 'stitchedfull100holefillcap1m4k');
assert.equal(accepted.block, 'P');
assert.equal(accepted.captureDate, '2026-07-24');
assert.match(accepted.sha256, /^089c8c1f750c/);
assert.ok(!published.some((splat) => splat.key === 'stitchedcoveragepairfull4k'));
assert.ok(published.every((splat) => trials[splat.key]?.publication !== 'experiment'));

const requested = [];
const loaded = await catalog.loadPublishedSplats(async (url) => {
  requested.push(url);
  return {directionTrials: trials};
});
assert.deepEqual(requested, ['/splats/direction-trials.js']);
assert.equal(loaded.length, 4);
await assert.rejects(
  catalog.loadPublishedSplats(async () => { throw new Error('offline'); }),
  /offline/,
);
console.log('ok');
"""


def test_published_splats_keep_immutable_references_and_open_the_viewer() -> None:
    """List published records only, ordered by block and newest capture, with viewer links."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"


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

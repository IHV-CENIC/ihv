"""Check the geometry extents used by the map's empty-catalog viewport fallback."""

import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).parents[3]


@pytest.mark.parametrize(
    ("geometry", "expected"),
    [
        (
            {
                "type": "Polygon",
                "coordinates": [[[-123, 38], [-122, 38], [-122, 39], [-123, 38]]],
            },
            [-123, 38, -122, 39],
        ),
        (
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[-123, 38, 50], [-122, 38, 60], [-122, 39, 55], [-123, 38, 50]]],
                    [[[-121, 37], [-120, 37], [-120, 36], [-121, 37]]],
                ],
            },
            [-123, 36, -120, 39],
        ),
    ],
)
def test_initial_boundary_extent_preserves_coordinate_pairs(geometry, expected) -> None:
    """Retain longitude/latitude pairs through polygon nesting and optional elevation."""
    script = """
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {boundaryBounds}=await import(pathToFileURL(
 process.cwd()+'/map/frontend/src/mapBoundaryGeometry.ts'));
const result=boundaryBounds({geometry:GEOMETRY});
assert.deepEqual(result,EXPECTED);
assert.ok(result.every(Number.isFinite));
assert.ok(!boundaryBounds({geometry:{type:'Polygon',coordinates:[]}}).every(Number.isFinite));
""".replace("GEOMETRY", json.dumps(geometry)).replace("EXPECTED", json.dumps(expected))
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr

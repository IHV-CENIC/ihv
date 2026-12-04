"""Share the measurement, time window, and statistic between the sensor chart and the map."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).parents[2]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {
  DEFAULT_WINDOW_HOURS, defaultSensorWindow, chartSettingsFromOverlay, overlayFromChart,
  sensorWindowLabel,
} = await import(pathToFileURL(process.cwd() + '/map/frontend/src/sensorView.ts'));
const HOUR = 3_600_000;
const now = Date.parse('2026-12-04T23:31:42.500Z');
const stop = Date.parse('2026-12-04T23:31:00Z');

// The default window ends at the current minute and covers the last 24 hours.
assert.equal(DEFAULT_WINDOW_HOURS, 24);
assert.deepEqual(defaultSensorWindow(now), {start: stop - 24 * HOUR, stop});
const rolling = {measurement: 'soil_water_1', statistic: 'max', window: null};
const week = {start: Date.parse('2026-11-27T00:00:00Z'), stop: Date.parse('2026-12-04T00:00:00Z')};

// A chart opens with the overlay settings. Latest has no interval statistic, so it uses mean.
assert.deepEqual(chartSettingsFromOverlay(rolling, now),
  {measurement: 'soil_water_1', statistic: 'max', window: defaultSensorWindow(now)});
assert.deepEqual(chartSettingsFromOverlay({...rolling, window: week}, now).window, week);
assert.equal(chartSettingsFromOverlay({...rolling, statistic: 'latest'}, now).statistic, 'mean');
// Without a map reading, the chart opens on the default window and the first measurement.
assert.deepEqual(chartSettingsFromOverlay(null, now),
  {measurement: '', statistic: 'mean', window: defaultSensorWindow(now)});

// The chart settings move the map only while the map shows a reading.
const chart = {measurement: 'matric_potential_kpa', statistic: 'min', window: week};
assert.equal(overlayFromChart(null, chart), null);
assert.deepEqual(overlayFromChart(rolling, chart),
  {measurement: 'matric_potential_kpa', statistic: 'min', window: week});
assert.deepEqual(overlayFromChart({...rolling, statistic: 'latest'}, chart),
  {measurement: 'matric_potential_kpa', statistic: 'latest', window: week});

// The overlay panel names a custom window, and the default as the last 24 hours.
assert.equal(sensorWindowLabel(null), 'the last 24 hours');
assert.equal(sensorWindowLabel(week), '2026-11-27 00:00 to 2026-12-04 00:00 UTC');
console.log('ok');
"""


def test_chart_and_overlay_share_measurement_window_and_statistic() -> None:
    """A chart starts from the overlay, the chart settings move the overlay, and Latest stays."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"

"""Share the measurement, time window, and statistic between the sensor chart and the map."""

from pathlib import Path
import subprocess

ROOT = Path(__file__).parents[3]
SCRIPT = r"""
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {
  DEFAULT_WINDOW_HOURS, defaultSensorWindow, chartSettingsFromOverlay, overlayFromChart,
  sensorWindowLabel, chartedDeviceColors, chartedDeviceFeatures, overlayForChart,
} = await import(pathToFileURL(process.cwd() + '/map/frontend/src/sensorView.ts'));
const HOUR = 3_600_000;
const now = Date.parse('2026-12-04T23:31:42.500Z');
const stop = Date.parse('2026-12-04T23:31:00Z');

// The default window ends at the current minute and covers the last 24 hours.
assert.equal(DEFAULT_WINDOW_HOURS, 24);
assert.deepEqual(defaultSensorWindow(now), {start: stop - 24 * HOUR, stop});
const rolling = {measurement: 'soil_water_1', statistic: 'max', window: null};
const week = {start: Date.parse('2026-11-27T00:00:00Z'),
  stop: Date.parse('2026-12-04T00:00:00Z')};

// A chart opens with the overlay settings. Latest has no interval statistic, so it uses mean.
assert.deepEqual(chartSettingsFromOverlay(rolling, null, now),
  {measurement: 'soil_water_1', statistic: 'max', window: defaultSensorWindow(now)});
assert.deepEqual(chartSettingsFromOverlay({...rolling, window: week}, null, now).window, week);
assert.equal(
  chartSettingsFromOverlay({...rolling, statistic: 'latest'}, null, now).statistic, 'mean');
// Without a map reading, the chart opens on the default window and the first measurement.
assert.deepEqual(chartSettingsFromOverlay(null, null, now),
  {measurement: '', statistic: 'mean', window: defaultSensorWindow(now)});

// The chart settings move the map only while the map shows a reading.
const chart = {measurement: 'matric_potential_kpa', statistic: 'min', window: week};
assert.equal(overlayFromChart(null, chart, null), null);
assert.deepEqual(overlayFromChart(rolling, chart, null),
  {measurement: 'matric_potential_kpa', statistic: 'min', window: week});
assert.deepEqual(overlayFromChart({...rolling, statistic: 'latest'}, chart, null),
  {measurement: 'matric_potential_kpa', statistic: 'latest', window: week});

// A rolling map opens the chart on the window that the map shows for the same measurement.
const shownWindow = {start: Date.parse('2026-12-04T22:00:00Z'),
  stop: Date.parse('2026-12-04T23:00:00Z')};
const shown = {selection: {measurement: 'soil_water_1', start: '2026-12-04T22:00:00.000Z',
  stop: '2026-12-04T23:00:00.000Z'}, devices: new Map()};
const elsewhere = {...shown,
  selection: {...shown.selection, measurement: 'matric_temperature_c'}};
assert.deepEqual(chartSettingsFromOverlay(rolling, shown, now).window, shownWindow);
assert.deepEqual(
  chartSettingsFromOverlay({...rolling, window: week}, shown, now).window, week);
assert.deepEqual(
  chartSettingsFromOverlay(rolling, elsewhere, now).window, defaultSensorWindow(now));

// A chart load of the measurement and window that a rolling map shows keeps the map rolling.
const same = {measurement: 'soil_water_1', statistic: 'min', window: shownWindow};
assert.deepEqual(overlayFromChart(rolling, same, shown),
  {measurement: 'soil_water_1', statistic: 'min', window: null});
// Another window or measurement fixes the map window. A fixed map window stays fixed.
assert.deepEqual(overlayFromChart(rolling, {...same, window: week}, shown).window, week);
const otherMeasurement = {...same, measurement: 'matric_temperature_c'};
assert.deepEqual(overlayFromChart(rolling, otherMeasurement, shown).window, shownWindow);
assert.deepEqual(overlayFromChart(rolling, same, elsewhere).window, shownWindow);
assert.deepEqual(overlayFromChart({...rolling, window: shownWindow}, same, shown).window,
  shownWindow);

// The overlay panel names a custom window, and the default as the last 24 hours.
assert.equal(sensorWindowLabel(null), 'the last 24 hours');
assert.equal(sensorWindowLabel(week), '2026-11-27 00:00 to 2026-12-04 00:00 UTC');

// Each charted device keeps the color of its first charted alias. Aliases without a device
// skip.
const device = (name) => ({name, block: null, label: null});
const charted = chartedDeviceColors([
  {device: device('D1'), color: '#4e79a7'}, {device: device('D1'), color: '#f28e2b'},
  {device: null, color: '#e15759'}, {device: device('D2'), color: '#76b7b2'},
]);
assert.deepEqual([...charted], [['D1', '#4e79a7'], ['D2', '#76b7b2']]);

// Markers of a charted device get its chart color. Other markers stay unchanged.
const marker = (name) =>
  ({type: 'Feature', geometry: null, properties: {influx_device_id: name}});
const [node, probe, other] =
  chartedDeviceFeatures([marker('D1'), marker('D1'), marker('D3')], charted);
assert.equal(node.properties.chart_color, '#4e79a7');
assert.equal(probe.properties.chart_color, '#4e79a7');
assert.equal('chart_color' in other.properties, false);
const plain = [marker('D1')];
assert.equal(chartedDeviceFeatures(plain, new Map()), plain);

// Map colors apply to chart rows only when the map shows the same measurement and window.
const history = {measurement: 'matric_potential_kpa', start: '2026-12-03T23:31:00.000Z',
  stop: '2026-12-04T23:31:00.000Z'};
const overlay = {selection: {...history}, devices: new Map()};
assert.equal(overlayForChart(overlay, history), overlay);
assert.equal(
  overlayForChart(overlay, {...history, measurement: 'matric_temperature_c'}), null);
assert.equal(overlayForChart(overlay, {...history, start: '2026-12-02T23:31:00.000Z'}), null);
assert.equal(overlayForChart(null, history), null);
console.log('ok');
"""


def test_chart_and_overlay_share_measurement_window_and_statistic() -> None:
    """A chart starts from the overlay, the chart settings move the overlay, Latest stays."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", SCRIPT],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"

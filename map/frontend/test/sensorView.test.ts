/** Check that the sensor chart and the map share the measurement, time window, and statistic. */

import { describe, expect, it } from "vitest";

import { VERIFIED_MEASUREMENTS } from "@/sensorChart";
import type { SensorHistorySelection } from "@/sensorHistoryContract";
import type { SensorOverlay } from "@/sensorOverlay";
import {
  DEFAULT_WINDOW_HOURS,
  chartSettingsFromOverlay,
  chartedDeviceColors,
  chartedDeviceFeatures,
  defaultSensorWindow,
  overlayForChart,
  overlayFromChart,
  sensorWindowLabel,
  type SensorChartSettings,
  type SensorOverlaySelection,
  type SensorWindow,
} from "@/sensorView";
import type { MapFeature } from "@/types";

const HOUR = 3_600_000;

/**
 * An overlay of one selection that colors no device.
 *
 * The functions under test read only the selection, so the other fields hold empty values.
 */
function overlayOf(selection: SensorHistorySelection): SensorOverlay {
  return {
    measurement: VERIFIED_MEASUREMENTS[2],
    statistic: "latest",
    selection,
    domain: null,
    legend: [],
    devices: new Map(),
    missing: [],
    ambiguous: [],
  };
}

describe("sensorView", () => {
  it("chart_and_overlay_share_measurement_window_and_statistic", () => {
    const now = Date.parse("2026-12-04T23:31:42.500Z");
    const stop = Date.parse("2026-12-04T23:31:00Z");

    // The default window ends at the current minute and covers the last 24 hours.
    expect(DEFAULT_WINDOW_HOURS).toBe(24);
    expect(defaultSensorWindow(now)).toStrictEqual({ start: stop - 24 * HOUR, stop });
    const rolling: SensorOverlaySelection = {
      measurement: "soil_water_1",
      statistic: "max",
      window: null,
    };
    const week: SensorWindow = {
      start: Date.parse("2026-11-27T00:00:00Z"),
      stop: Date.parse("2026-12-04T00:00:00Z"),
    };

    // A chart opens with the overlay settings. Latest has no interval statistic, so it uses mean.
    expect(chartSettingsFromOverlay(rolling, null, now)).toStrictEqual({
      measurement: "soil_water_1",
      statistic: "max",
      window: defaultSensorWindow(now),
    });
    expect(
      chartSettingsFromOverlay({ ...rolling, window: week }, null, now).window,
    ).toStrictEqual(week);
    expect(
      chartSettingsFromOverlay({ ...rolling, statistic: "latest" }, null, now).statistic,
    ).toBe("mean");
    // Without a map reading, the chart opens on the default window and the first measurement.
    expect(chartSettingsFromOverlay(null, null, now)).toStrictEqual({
      measurement: "",
      statistic: "mean",
      window: defaultSensorWindow(now),
    });

    // The chart settings move the map only while the map shows a reading.
    const chart: SensorChartSettings = {
      measurement: "matric_potential_kpa",
      statistic: "min",
      window: week,
    };
    expect(overlayFromChart(null, chart, null)).toBe(null);
    expect(overlayFromChart(rolling, chart, null)).toStrictEqual({
      measurement: "matric_potential_kpa",
      statistic: "min",
      window: week,
    });
    expect(overlayFromChart({ ...rolling, statistic: "latest" }, chart, null)).toStrictEqual({
      measurement: "matric_potential_kpa",
      statistic: "latest",
      window: week,
    });

    // A rolling map opens the chart on the window that the map shows for the same measurement.
    const shownWindow: SensorWindow = {
      start: Date.parse("2026-12-04T22:00:00Z"),
      stop: Date.parse("2026-12-04T23:00:00Z"),
    };
    const shown = overlayOf({
      measurement: "soil_water_1",
      start: "2026-12-04T22:00:00.000Z",
      stop: "2026-12-04T23:00:00.000Z",
    });
    const elsewhere = overlayOf({ ...shown.selection, measurement: "matric_temperature_c" });
    expect(chartSettingsFromOverlay(rolling, shown, now).window).toStrictEqual(shownWindow);
    expect(
      chartSettingsFromOverlay({ ...rolling, window: week }, shown, now).window,
    ).toStrictEqual(week);
    expect(chartSettingsFromOverlay(rolling, elsewhere, now).window).toStrictEqual(
      defaultSensorWindow(now),
    );

    // A chart load of the measurement and window that a rolling map shows keeps the map rolling.
    const same: SensorChartSettings = {
      measurement: "soil_water_1",
      statistic: "min",
      window: shownWindow,
    };
    expect(overlayFromChart(rolling, same, shown)).toStrictEqual({
      measurement: "soil_water_1",
      statistic: "min",
      window: null,
    });
    // Another window or measurement fixes the map window. A fixed map window stays fixed.
    expect(overlayFromChart(rolling, { ...same, window: week }, shown)?.window).toStrictEqual(
      week,
    );
    const otherMeasurement = { ...same, measurement: "matric_temperature_c" };
    expect(overlayFromChart(rolling, otherMeasurement, shown)?.window).toStrictEqual(
      shownWindow,
    );
    expect(overlayFromChart(rolling, same, elsewhere)?.window).toStrictEqual(shownWindow);
    expect(
      overlayFromChart({ ...rolling, window: shownWindow }, same, shown)?.window,
    ).toStrictEqual(shownWindow);

    // The overlay panel names a custom window, and the default as the last 24 hours.
    expect(sensorWindowLabel(null)).toBe("the last 24 hours");
    expect(sensorWindowLabel(week)).toBe("2026-11-27 00:00 to 2026-12-04 00:00 UTC");

    // Each charted device keeps the color of its first charted alias. Aliases without a device
    // skip.
    const device = (name: string) => ({ name, block: null, label: null });
    const charted = chartedDeviceColors([
      { device: device("D1"), color: "#4e79a7" },
      { device: device("D1"), color: "#f28e2b" },
      { device: null, color: "#e15759" },
      { device: device("D2"), color: "#76b7b2" },
    ]);
    expect([...charted]).toStrictEqual([
      ["D1", "#4e79a7"],
      ["D2", "#76b7b2"],
    ]);

    // Markers of a charted device get its chart color. Other markers stay unchanged.
    const marker = (name: string): MapFeature => ({
      type: "Feature",
      geometry: null,
      properties: { influx_device_id: name },
    });
    const [node, probe, other] = chartedDeviceFeatures(
      [marker("D1"), marker("D1"), marker("D3")],
      charted,
    );
    expect(node.properties.chart_color).toBe("#4e79a7");
    expect(probe.properties.chart_color).toBe("#4e79a7");
    expect("chart_color" in other.properties).toBe(false);
    const plain = [marker("D1")];
    expect(chartedDeviceFeatures(plain, new Map())).toBe(plain);

    // Map colors apply to chart rows only when the map shows the same measurement and window.
    const history: SensorHistorySelection = {
      measurement: "matric_potential_kpa",
      start: "2026-12-03T23:31:00.000Z",
      stop: "2026-12-04T23:31:00.000Z",
    };
    const overlay = overlayOf({ ...history });
    expect(overlayForChart(overlay, history)).toBe(overlay);
    expect(overlayForChart(overlay, { ...history, measurement: "matric_temperature_c" })).toBe(
      null,
    );
    expect(overlayForChart(overlay, { ...history, start: "2026-12-02T23:31:00.000Z" })).toBe(
      null,
    );
    expect(overlayForChart(null, history)).toBe(null);
  });
});

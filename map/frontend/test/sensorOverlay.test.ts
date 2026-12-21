/**
 * Check map sensor marker colors through the public overlay projection and the layer specs.
 *
 * Each case uses literal examples at the same interface that the map controls and layers use.
 */

import {
  expression,
  validateStyleMin,
  type Feature,
  type StyleExpression,
} from "@maplibre/maplibre-gl-style-spec";
import { describe, expect, it } from "vitest";

import { BASEMAP_LAYER_ID, basemapStyle } from "@/mapBasemap";
import { boundaryLayers, sensorLayers } from "@/mapReferenceLayers";
import type {
  SensorHistory,
  SensorIdentity,
  SensorSeries,
  SensorSummaryBucket,
} from "@/sensorHistoryContract";
import {
  NO_READING_COLOR,
  sensorOverlayBasemapSaturation,
  sensorOverlayBlocks,
  sensorOverlayBoundaries,
  sensorOverlayDeviceValue,
  sensorOverlayFeatures,
  sensorOverlayModel,
  type SensorOverlayStatistic,
} from "@/sensorOverlay";
import type { MapFeature } from "@/types";

const a = "sensor-0123456789abcdef01234567";
const b = "sensor-1123456789abcdef01234567";
const c = "sensor-2123456789abcdef01234567";
const d = "sensor-3123456789abcdef01234567";
const e = "sensor-4123456789abcdef01234567";

/** The inventory fields of one sensor list entry with a device name and no block or label. */
function identity(device_name: string | null): SensorIdentity {
  return { device_name, block: null, label: null };
}

// The public sensor list: two inventory devices share the name SDI-6.
const identities = new Map([
  [a, identity("D1")],
  [b, identity("D2")],
  [c, identity("D3")],
  [d, identity("SDI-6")],
  [e, identity("SDI-6")],
]);
const selection = {
  measurement: "matric_potential_kpa",
  start: "2026-12-03T20:00:00Z",
  stop: "2026-12-04T20:00:00Z",
};

/** One loaded hour with one reading at the given source time. */
function one(start: string, value: number, time = start): SensorSummaryBucket {
  return {
    start,
    count: 1,
    mean: value,
    min: value,
    max: value,
    firstTime: time,
    lastTime: time,
    lastValue: value,
  };
}

/** The loaded hours of an alias with the inventory fields of its sensor list entry. */
function series(sensor: string, buckets: SensorSummaryBucket[]): SensorSeries {
  return { sensor, ...(identities.get(sensor) ?? identity(null)), buckets };
}

function history(items: SensorSeries[]): SensorHistory {
  return {
    selection,
    intervalSeconds: 3600,
    series: items,
    fetchedAt: "2026-12-04T20:00:05Z",
  };
}

const loaded = [
  series(a, [
    one("2026-12-04T01:00:00Z", 10),
    one("2026-12-04T02:00:00Z", 20),
    one("2026-12-04T03:00:00Z", 30, "2026-12-04T03:00:00.5Z"),
  ]),
  series(b, [one("2026-12-04T01:00:00Z", 0)]),
  series(c, [one("2026-12-04T01:00:00Z", 3.75)]),
];

function model(items: SensorSeries[], statistic: SensorOverlayStatistic, devices: string[]) {
  return sensorOverlayModel(history(items), statistic, devices, identities);
}

/**
 * Return a compiled layer expression, or fail with its parse errors.
 *
 * The cases compile without a property specification, as the map checks did before this suite,
 * so an expression returns the raw property value instead of a parsed color.
 */
function compiled(result: ReturnType<typeof expression.createExpression>): StyleExpression {
  if (result.result !== "success")
    throw new Error(result.value.map((error) => error.message).join("; "));
  return result.value;
}

/** Evaluate an expression at zoom 16 for a feature of unknown geometry with these properties. */
function evaluate(
  layerExpression: StyleExpression,
  properties: Feature["properties"],
): unknown {
  return layerExpression.evaluate({ zoom: 16 }, { type: "Unknown", properties });
}

/** Return a sort key or size value, which must be a number to compare. */
function numeric(value: unknown): number {
  if (typeof value !== "number") throw new Error(`${String(value)} is not a number.`);
  return value;
}

describe("sensorOverlay contract", () => {
  it("statistics_follow_each_device", () => {
    const values = (statistic: SensorOverlayStatistic) =>
      Object.fromEntries(
        [...model(loaded, statistic, ["D1", "D2", "D3"]).devices].map(([name, item]) => [
          name,
          item.value,
        ]),
      );
    expect(values("latest")).toStrictEqual({ D1: 30, D2: 0, D3: 3.75 });
    expect(values("mean")).toStrictEqual({ D1: 20, D2: 0, D3: 3.75 });
    expect(values("min")).toStrictEqual({ D1: 10, D2: 0, D3: 3.75 });
    expect(values("max")).toStrictEqual({ D1: 30, D2: 0, D3: 3.75 });
    expect(model(loaded, "latest", ["D1"]).measurement.unit).toBe("kPa");
  });

  it("statistics_merge_the_loaded_intervals", () => {
    // Three readings in the first hour and one in the last. The mean weights each hour by its
    // count.
    const hours = [
      series(a, [
        {
          ...one("2026-12-04T01:00:00Z", 10),
          count: 3,
          min: 5,
          max: 15,
          lastValue: 12,
          lastTime: "2026-12-04T01:59:00Z",
        },
        one("2026-12-04T05:00:00Z", 30, "2026-12-04T05:10:00Z"),
      ]),
    ];
    const value = (statistic: SensorOverlayStatistic) =>
      model(hours, statistic, ["D1"]).devices.get("D1")?.value;
    expect(value("mean")).toBe(15);
    expect(value("min")).toBe(5);
    expect(value("max")).toBe(30);
    expect(value("latest")).toBe(30);
  });

  it("colors_scale_between_the_shown_extremes", () => {
    const shown = model(loaded, "latest", ["D1", "D2", "D3"]);
    expect(shown.domain).toStrictEqual({ min: 0, max: 30 });
    expect(shown.devices.get("D2")?.color).toBe("#440154");
    expect(shown.devices.get("D1")?.color).toBe("#fde725");
    // 3.75 of 30 sits halfway between the first two of five evenly spaced stops.
    expect(shown.devices.get("D3")?.color).toBe("#402a70");
    expect(shown.legend).toStrictEqual([
      { value: 0, color: "#440154" },
      { value: 7.5, color: "#3b528b" },
      { value: 15, color: "#21918c" },
      { value: 22.5, color: "#5ec962" },
      { value: 30, color: "#fde725" },
    ]);
  });

  it("one_value_uses_the_middle_color", () => {
    const shown = model([series(b, [one("2026-12-04T01:00:00Z", -12)])], "mean", ["D2"]);
    expect(shown.domain).toStrictEqual({ min: -12, max: -12 });
    expect(shown.devices.get("D2")?.color).toBe("#21918c");
    expect(shown.legend).toStrictEqual([{ value: -12, color: "#21918c" }]);
  });

  it("names_without_one_device_stay_uncolored", () => {
    // Only one SDI-6 device reports, but its reading can belong to either marker device.
    // The last alias is not in the sensor list, so it has no device name.
    const shown = model(
      [
        ...loaded,
        series(d, [one("2026-12-04T01:00:00Z", 500)]),
        series("sensor-5123456789abcdef01234567", [one("2026-12-04T01:00:00Z", -500)]),
      ],
      "latest",
      ["D1", "D2", "D3", "D4", "SDI-6"],
    );
    expect([...shown.devices.keys()].sort()).toStrictEqual(["D1", "D2", "D3"]);
    expect(shown.missing).toStrictEqual(["D4"]);
    expect(shown.ambiguous).toStrictEqual(["SDI-6"]);
    expect(shown.domain).toStrictEqual({ min: 0, max: 30 });
    // A node and its probes are markers with one device name, so they share its color.
    const probes = model(loaded, "latest", ["D1", "D2", "D2"]);
    expect(probes.ambiguous).toStrictEqual([]);
    expect([...probes.devices.keys()].sort()).toStrictEqual(["D1", "D2"]);
    const empty = model([], "latest", ["D1"]);
    expect(empty.domain).toBe(null);
    expect(empty.legend).toStrictEqual([]);
    expect(empty.missing).toStrictEqual(["D1"]);
  });

  it("chart_rows_show_the_map_value_of_their_device", () => {
    // D3 reads but has no map marker, D4 is a map device without a reading, and SDI-6 is shared.
    const shown = model([...loaded, series(d, [one("2026-12-04T01:00:00Z", 500)])], "latest", [
      "D1",
      "D2",
      "D4",
      "SDI-6",
    ]);
    expect(sensorOverlayDeviceValue(shown, "D1")).toStrictEqual({
      text: "30 kPa",
      color: shown.devices.get("D1")?.color,
    });
    expect(sensorOverlayDeviceValue(shown, "D4")).toStrictEqual({
      text: "No reading",
      color: NO_READING_COLOR,
    });
    expect(sensorOverlayDeviceValue(shown, "SDI-6")).toStrictEqual({
      text: "Shared name",
      color: NO_READING_COLOR,
    });
    // A device without a map marker, or an alias without a device, has no map color.
    expect(sensorOverlayDeviceValue(shown, "D3")).toStrictEqual({
      text: "Not on the map",
      color: null,
    });
    expect(sensorOverlayDeviceValue(shown, null)).toStrictEqual({
      text: "Not on the map",
      color: null,
    });
  });

  it("invalid_selections_reject", () => {
    expect(() =>
      sensorOverlayModel(
        { ...history(loaded), selection: { ...selection, measurement: "temperature" } },
        "latest",
        ["D1"],
        identities,
      ),
    ).toThrow(/unit/i);
    // Deliberately invalid: median is not an overlay statistic.
    expect(() => model(loaded, "median" as unknown as SensorOverlayStatistic, ["D1"])).toThrow(
      /statistic/i,
    );
  });

  it("features_carry_marker_colors", () => {
    const feature = (id: string, extra: Record<string, unknown> = {}): MapFeature => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [0, 0] },
      properties: { influx_device_id: id, label: id, ...extra },
    });
    // Deliberately invalid: GeoJSON allows null properties, but the map feature type does not.
    const bare = { ...feature("D2"), properties: null } as unknown as MapFeature;
    const input = [feature("D1"), feature("D4"), feature(""), bare];
    expect(sensorOverlayFeatures(input, null)).toBe(input);
    const output = sensorOverlayFeatures(input, model(loaded, "latest", ["D1", "D2", "D4"]));
    expect(output.map((f) => f.properties?.overlay_color)).toStrictEqual([
      "#fde725",
      NO_READING_COLOR,
      NO_READING_COLOR,
      NO_READING_COLOR,
    ]);
    expect(output[0].properties.label).toBe("D1");
    expect(input[0].properties.overlay_color).toBeUndefined();
  });

  it("blocks_average_their_devices", () => {
    const sensor = (id: string, block_id: string): MapFeature => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: [0, 0] },
      properties: { influx_device_id: id, block_id },
    });
    // D1 has a node and a probe marker in block P. Each device counts once in its block mean.
    const sensors = [
      sensor("D1", "P"),
      sensor("D1", "P"),
      sensor("D2", "P"),
      sensor("D3", "F"),
      sensor("D4", "F"),
      sensor("D5", ""),
      sensor("D6", "Office"),
    ];
    const shown = model(loaded, "latest", ["D1", "D2", "D3", "D4", "D5"]);
    const blocks = sensorOverlayBlocks(shown, sensors);
    // F has a reporting device and a device without readings, so its summary covers 1 of 2.
    expect(Object.fromEntries(blocks)).toStrictEqual({
      P: { value: 15, color: "#21918c", devices: 2, total: 2 },
      F: { value: 3.75, color: "#402a70", devices: 1, total: 2 },
    });
    // Minimum and maximum keep the block extreme, so a cold device is not averaged away.
    const lowest = sensorOverlayBlocks(model(loaded, "min", ["D1", "D2", "D3"]), sensors);
    expect(
      Object.fromEntries([...lowest].map(([block, item]) => [block, item.value])),
    ).toStrictEqual({ P: 0, F: 3.75 });
    const highest = sensorOverlayBlocks(model(loaded, "max", ["D1", "D2", "D3"]), sensors);
    expect(
      Object.fromEntries([...highest].map(([block, item]) => [block, item.value])),
    ).toStrictEqual({ P: 30, F: 3.75 });
    expect(sensorOverlayBlocks(model([], "latest", ["D1"]), sensors).size).toBe(0);
  });

  it("blocks_shade_vineyard_boundaries", () => {
    const boundary = (
      boundary_name: string,
      boundary_type = "vineyard_block",
    ): MapFeature => ({
      type: "Feature",
      geometry: null,
      properties: {
        boundary_name,
        boundary_type,
        display_color: "#123456",
        display_fill_opacity: 0.5,
      },
    });
    const input = [
      boundary("P"),
      boundary("C1"),
      boundary("Big 1/Still boundary", "ugcs_route_boundary"),
    ];
    expect(sensorOverlayBoundaries(input, null)).toBe(input);
    const blocks = new Map([["P", { value: 15, color: "#21918c", devices: 2, total: 2 }]]);
    const output = sensorOverlayBoundaries(input, blocks);
    expect(output[0].properties.overlay_color).toBe("#21918c");
    expect(output[0].properties.display_fill_opacity).toBe(0.5);
    // A block without readings fades, so it does not read as a value on the scale.
    expect(output[1].properties.overlay_color).toBe(NO_READING_COLOR);
    expect(output[1].properties.display_fill_opacity).toBeLessThan(
      input[1].properties.display_fill_opacity,
    );
    expect(output[2]).toBe(input[2]);
    expect(input[0].properties.overlay_color).toBeUndefined();
    const fill = boundaryLayers().find((layer) => layer.id === "ihv-boundary-fill");
    if (fill?.type !== "fill") throw new Error("The boundary fill layer is missing.");
    const color = compiled(
      expression.createExpression(fill.paint?.["fill-color"], "fill-color"),
    );
    const paint = (properties: Feature["properties"]) => String(evaluate(color, properties));
    expect(paint({ display_color: "#123456", overlay_color: "#21918c" })).toBe("#21918c");
    expect(paint({ display_color: "#123456" })).toBe("#123456");
  });

  it("marker_layer_uses_overlay_colors", () => {
    const [points] = sensorLayers();
    const color = expression.createExpression(points.paint?.["circle-color"], "circle-color");
    expect(color.result).toBe("success");
    const paint = (properties: Feature["properties"]) =>
      String(evaluate(compiled(color), properties));
    expect(paint({ overlay_color: "#402a70" })).toBe("#402a70");
    // A marker without an overlay color keeps the normal marker color.
    expect(paint({ label: "D1" })).toBe("#f6c453");
  });

  it("colored_markers_draw_above_gray_markers", () => {
    // Live SDI-12 nodes share a position with a later SE01 marker, which hid their color.
    const [points] = sensorLayers();
    const key = expression.createExpression(
      points.layout?.["circle-sort-key"],
      "circle-sort-key",
    );
    expect(key.result).toBe("success");
    const rank = (properties: Feature["properties"]) =>
      numeric(evaluate(compiled(key), properties));
    expect(rank({ overlay_color: "#fde725" })).toBeGreaterThan(
      rank({ overlay_color: NO_READING_COLOR }),
    );
    // Without a reading or an overlay, markers keep their source order.
    expect(rank({ overlay_color: NO_READING_COLOR })).toBe(rank({ label: "D1" }));
  });

  it("charted_markers_have_a_ring_in_the_chart_color", () => {
    // The history chart marks its sensors on the map with a ring in each chart line color.
    const [points] = sensorLayers();
    const at = (
      property: "circle-stroke-color" | "circle-stroke-width" | "circle-radius",
      properties: Feature["properties"],
    ) => {
      const result = expression.createExpression(points.paint?.[property], property);
      expect(result.result).toBe("success");
      return evaluate(compiled(result), properties);
    };
    expect(String(at("circle-stroke-color", { chart_color: "#e15759" }))).toBe("#e15759");
    expect(String(at("circle-stroke-color", { label: "D1" }))).toBe("#10231f");
    expect(numeric(at("circle-stroke-width", { chart_color: "#e15759" }))).toBeGreaterThan(
      numeric(at("circle-stroke-width", { label: "D1" })),
    );
    expect(numeric(at("circle-radius", { chart_color: "#e15759" }))).toBeGreaterThan(
      numeric(at("circle-radius", { label: "D1" })),
    );
    // A charted marker draws above a colored marker at the same position.
    const key = compiled(
      expression.createExpression(points.layout?.["circle-sort-key"], "circle-sort-key"),
    );
    const rank = (properties: Feature["properties"]) => numeric(evaluate(key, properties));
    expect(rank({ chart_color: "#e15759", overlay_color: NO_READING_COLOR })).toBeGreaterThan(
      rank({ overlay_color: "#fde725" }),
    );
    expect(rank({ chart_color: "#e15759" })).toBeGreaterThan(rank({ label: "D1" }));
  });

  it("basemap_turns_gray_under_an_overlay", () => {
    // The raster basemap draws vineyard land use green, which can read as a scale color.
    const styled = (saturation: number) => {
      const style = basemapStyle("street");
      style.layers = style.layers.map((layer) => {
        if (layer.id !== BASEMAP_LAYER_ID) return layer;
        if (layer.type !== "raster")
          throw new Error("The basemap layer is not a raster layer.");
        return { ...layer, paint: { "raster-saturation": saturation } };
      });
      return style;
    };
    const shown = sensorOverlayBasemapSaturation(model(loaded, "latest", ["D1"]));
    expect(shown).toBe(-1);
    expect(validateStyleMin(styled(shown))).toStrictEqual([]);
    // Without an overlay, the basemap keeps its own colors.
    expect(sensorOverlayBasemapSaturation(null)).toBe(0);
  });
});

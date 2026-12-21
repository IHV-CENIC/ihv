/** Check that decodeUiState keeps only saved fields that fit the current schema. */

import { describe, expect, it } from "vitest";

import { decodeUiState, UI_STATE_VERSION } from "@/uiStateSchema";

const EMPTY = { version: UI_STATE_VERSION };

function decode(fields: Record<string, unknown>) {
  return decodeUiState({ version: UI_STATE_VERSION, ...fields });
}

describe("decodeUiState", () => {
  it.each([undefined, null, true, "state", [], {}])("gives an empty state for %j", (value) => {
    expect(decodeUiState(value)).toEqual(EMPTY);
  });

  it.each([undefined, 1, "2"])("drops valid fields saved under version %j", (version) => {
    const saved = { basemap: "topo", vegetationIndexByDatasetId: { a: "ndre" } };
    expect(decodeUiState({ ...saved, version })).toEqual(EMPTY);
    expect(decode(saved)).toEqual({ ...EMPTY, ...saved });
  });

  it("keeps a valid saved record as the same object", () => {
    const indices = { a: "ndre", b: "gndvi" };
    const renderings = { a: "vari", b: "rgb" };
    const disclosures = { sensors: true, imagery: false };
    const views = { a: "clip:block_b" };
    const state = decode({
      vegetationIndexByDatasetId: indices,
      rgbRenderingByDatasetId: renderings,
      disclosures,
      rasterViewByDatasetId: views,
    });
    expect(state.vegetationIndexByDatasetId).toBe(indices);
    expect(state.rgbRenderingByDatasetId).toBe(renderings);
    expect(state.disclosures).toBe(disclosures);
    expect(state.rasterViewByDatasetId).toBe(views);
  });

  it("keeps an empty record and a record without a prototype", () => {
    const empty = {};
    const bare = Object.assign(Object.create(null), { a: "vari" });
    const state = decode({ vegetationIndexByDatasetId: empty, rgbRenderingByDatasetId: bare });
    expect(state.vegetationIndexByDatasetId).toBe(empty);
    expect(state.rgbRenderingByDatasetId).toBe(bare);
  });

  it.each([
    ["vegetationIndexByDatasetId", { a: "ndvi", b: "invalid" }],
    ["vegetationIndexByDatasetId", { a: "vari" }],
    ["rgbRenderingByDatasetId", { a: "ndvi" }],
    ["rgbRenderingByDatasetId", { a: null }],
    ["rgbRenderingByDatasetId", { a: undefined }],
    ["disclosures", { a: true, b: "yes" }],
    ["rasterViewByDatasetId", { a: 1 }],
  ])("drops all of %s when one value is invalid: %j", (field, value) => {
    expect(decode({ [field]: value })).toEqual(EMPTY);
  });

  it.each([null, true, 0, "", [], [true]])(
    "drops per-dataset records saved as %j",
    (value) => {
      expect(
        decode({
          vegetationIndexByDatasetId: value,
          rgbRenderingByDatasetId: value,
          disclosures: value,
          rasterViewByDatasetId: value,
        }),
      ).toEqual(EMPTY);
    },
  );

  it("keeps valid scalar choices and drops invalid ones", () => {
    const valid = {
      basemap: "topo",
      imageryGrouping: "block",
      imagerySort: "date",
      imagerySortDirection: "descending",
      sensorGrouping: "type",
      selectedDate: null,
      sensorsVisible: false,
    };
    expect(decode(valid)).toEqual({ ...EMPTY, ...valid });
    expect(
      decode({
        basemap: "dark",
        imageryGrouping: "sensor",
        imagerySort: "none",
        imagerySortDirection: "up",
        sensorGrouping: "date",
        selectedDate: 20260724,
        sensorsVisible: "no",
      }),
    ).toEqual(EMPTY);
  });

  it("keeps ID lists only when every item is a string", () => {
    expect(decode({ enabledDatasetIds: ["a", "b"], knownSensorIds: [] })).toEqual({
      ...EMPTY,
      enabledDatasetIds: ["a", "b"],
      knownSensorIds: [],
    });
    expect(decode({ enabledDatasetIds: ["a", 7], orderedDatasetIds: "a" })).toEqual(EMPTY);
  });

  it("keeps a finite viewport and drops any other", () => {
    expect(decode({ viewport: { center: [-122.3, 38.2], zoom: 14, extra: 1 } })).toEqual({
      ...EMPTY,
      viewport: { center: [-122.3, 38.2], zoom: 14 },
    });
    for (const viewport of [
      { center: [-122.3], zoom: 14 },
      { center: [-122.3, Number.NaN], zoom: 14 },
      { center: [-122.3, 38.2], zoom: Number.POSITIVE_INFINITY },
      { center: "-122.3,38.2", zoom: 14 },
    ])
      expect(decode({ viewport })).toEqual(EMPTY);
  });

  it("keeps only finite positions of known overlay cards", () => {
    expect(
      decode({
        overlayCardPositions: { activeLayers: { x: 10, y: 20 }, other: { x: 1, y: 2 } },
      }),
    ).toEqual({ ...EMPTY, overlayCardPositions: { activeLayers: { x: 10, y: 20 } } });
    expect(decode({ overlayCardPositions: { activeLayers: { x: 10, y: "20" } } })).toEqual(
      EMPTY,
    );
  });
});

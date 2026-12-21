/** Check that applyCatalogRasterState styles only the catalog layers the current style holds. */

import { describe, expect, it } from "vitest";

import { applyCatalogRasterState } from "@/mapCatalogRaster";

type Call = [layerId: string, name: string, value: unknown];

describe("applyCatalogRasterState", () => {
  it("skips layers a style change removed and applies the date and toggle rules", () => {
    const calls: Call[] = [];
    // A basemap switch removed layer b. The new style has not added it again yet.
    const present = new Set(["a", "c"]);
    // A fake map with only the three methods that the function calls.
    const map = {
      getLayer: (id: string) => (present.has(id) ? { id } : undefined),
      setLayoutProperty: (id: string, name: string, value: unknown) => {
        calls.push([id, name, value]);
      },
      setPaintProperty: (id: string, name: string, value: unknown) => {
        calls.push([id, name, value]);
      },
    } as Parameters<typeof applyCatalogRasterState>[0];
    const datasets = [
      { layerId: "a", enabled: true, date: "2026-06-01" },
      { layerId: "b", enabled: true, date: "2026-06-01" },
      { layerId: "c", enabled: false, date: "2026-06-01" },
    ];
    const opacity = (id: string) => (id === "a" ? 40 : 100);

    applyCatalogRasterState(map, datasets, {
      isVisible: () => true,
      opacity,
      selectedDate: null,
    });
    expect(calls).toStrictEqual([
      ["a", "visibility", "visible"],
      ["a", "raster-opacity", 0.4],
      ["c", "visibility", "none"],
      ["c", "raster-opacity", 1],
    ]);

    calls.length = 0;
    const apply = (isVisible: (id: string) => boolean, selectedDate: string | null) =>
      applyCatalogRasterState(map, datasets, { isVisible, opacity, selectedDate });
    apply(() => true, "2026-07-01");
    expect(calls.filter(([, name]) => name === "visibility")).toStrictEqual([
      ["a", "visibility", "none"],
      ["c", "visibility", "none"],
    ]);

    calls.length = 0;
    apply((id) => id !== "a", null);
    expect(calls[0]).toStrictEqual(["a", "visibility", "none"]);
  });
});

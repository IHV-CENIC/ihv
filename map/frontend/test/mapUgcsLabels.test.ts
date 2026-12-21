/** Check that ugcsLabelFeatures keeps each UgCS label on its own boundary at every zoom. */

import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { displayBoundaryFeatures } from "@/mapBoundaryPresentation";
import { ugcsLabelFeatures } from "@/mapUgcsLabels";

type Position = number[];
type BoundaryFeature = {
  id: string | number;
  geometry:
    | { type: "Polygon"; coordinates: Position[][] }
    | { type: "MultiPolygon"; coordinates: Position[][][] };
  properties: { display_name: string };
};
type LabelFeature = {
  id: string;
  geometry: { coordinates: Position };
  properties: { display_name: string };
};

/** Return whether a point lies on an edge of the feature's exterior rings. */
function onBoundary(point: Position, feature: BoundaryFeature): boolean {
  const polygons =
    feature.geometry.type === "Polygon"
      ? [feature.geometry.coordinates]
      : feature.geometry.coordinates;
  return polygons.some(([ring]) =>
    ring.slice(1).some((current, index) => {
      const previous = ring[index];
      const cross =
        (point[0] - previous[0]) * (current[1] - previous[1]) -
        (point[1] - previous[1]) * (current[0] - previous[0]);
      const dot =
        (point[0] - previous[0]) * (point[0] - current[0]) +
        (point[1] - previous[1]) * (point[1] - current[1]);
      return Math.abs(cross) < 1e-10 && dot <= 1e-12;
    }),
  );
}

describe("ugcsLabelFeatures", () => {
  it("keeps generated UgCS labels on their own boundaries across zoom levels", () => {
    const boundaries = JSON.parse(
      readFileSync(new URL("../public/boundaries.geojson", import.meta.url), "utf8"),
    );
    const features: BoundaryFeature[] = displayBoundaryFeatures(boundaries.features);
    const labelSets: LabelFeature[][] = [
      { bounds: [-122.92, 38.44, -122.88, 38.47] },
      { bounds: [-122.903, 38.452, -122.893, 38.46] },
    ].map(() => ugcsLabelFeatures(features, features));
    const displayNames = features.map((feature) => feature.properties.display_name);
    const bigLabelsOnOwnBoundary = labelSets[0]
      .filter((label) => label.properties.display_name.startsWith("Big "))
      .every((label) => {
        const owner = features.find((feature) => `${feature.id}-label` === label.id);
        if (!owner) throw new Error(`no boundary owns ${label.id}`);
        return onBoundary(label.geometry.coordinates, owner);
      });

    expect(displayNames).toEqual(
      expect.arrayContaining(["Big 1", "Big 2", "Big 3", "Big 4", "Ca-Cc", "B North"]),
    );
    expect(displayNames).not.toContain("Big-1");
    expect(bigLabelsOnOwnBoundary).toBe(true);
    expect(labelSets[0]).toStrictEqual(labelSets[1]);
  });
});

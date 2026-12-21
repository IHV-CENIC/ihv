/** Check the boundary extents that the map fits when the catalog has no imagery. */

import { describe, expect, it } from "vitest";

import { boundaryBounds } from "@/mapBoundaryGeometry";

describe("boundaryBounds", () => {
  it.each([
    {
      geometry: {
        type: "Polygon",
        coordinates: [
          [
            [-123, 38],
            [-122, 38],
            [-122, 39],
            [-123, 38],
          ],
        ],
      },
      expected: [-123, 38, -122, 39],
    },
    {
      geometry: {
        type: "MultiPolygon",
        coordinates: [
          [
            [
              [-123, 38, 50],
              [-122, 38, 60],
              [-122, 39, 55],
              [-123, 38, 50],
            ],
          ],
          [
            [
              [-121, 37],
              [-120, 37],
              [-120, 36],
              [-121, 37],
            ],
          ],
        ],
      },
      expected: [-123, 36, -120, 39],
    },
  ])(
    "keeps longitude and latitude pairs through a $geometry.type and optional elevation",
    ({ geometry, expected }) => {
      const result = boundaryBounds({ geometry });
      expect(result).toStrictEqual(expected);
      expect(result.every(Number.isFinite)).toBe(true);
      expect(
        boundaryBounds({ geometry: { type: "Polygon", coordinates: [] } }).every(
          Number.isFinite,
        ),
      ).toBe(false);
    },
  );
});

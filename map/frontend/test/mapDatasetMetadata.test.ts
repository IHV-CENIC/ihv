/** Check the boundary labels and dataset names that catalog metadata gives each raster. */

import { describe, expect, it } from "vitest";

import { datasetBlock, datasetBoundaryLabel, formatDatasetName } from "@/mapDatasetMetadata";
import type { MapFeature } from "@/types";

/** Build a catalog feature that holds only the given properties. */
function feature(properties: MapFeature["properties"]): MapFeature {
  return { type: "Feature", geometry: null, properties };
}

/** Build one boundary association from published coverage evidence. */
function association(id: string, status = "approved") {
  return {
    boundary_id: id,
    boundary_type: "ugcs_route_boundary",
    association_status: status,
  };
}

/** Build a feature whose source metadata carries the given boundary associations. */
function associated(associations: ReturnType<typeof association>[]): MapFeature {
  return feature({ "ihv:source_metadata": { coverage_evidence: { associations } } });
}

describe("datasetBoundaryLabel", () => {
  it("collapses imagery boundary aliases to one display group and keeps route labels", () => {
    const block = (value: string) => feature({ "ihv:block_id": value });
    const labels = ["B North", "B-North", "b north"].map((value) =>
      datasetBoundaryLabel(block(value)),
    );
    expect(new Set(labels)).toStrictEqual(new Set(["B North"]));
    expect(datasetBoundaryLabel(block("Big-2"))).toBe("UgCS - Big 2");
    const route = feature({ "ihv:route_boundary_id": "C High PG boundary" });
    expect(datasetBoundaryLabel(route)).toBe("UgCS - Ca-Cc");

    const published = associated([
      association("Big 4/Still boundary"),
      association("Big 3/Still boundary"),
      association("Big-4"),
      association("Big 1/Still boundary", "proposed"),
    ]);
    expect(datasetBoundaryLabel(published)).toBe("UgCS - Big 3 + UgCS - Big 4");
    expect(datasetBlock(published)).toBe("Big 3 + Big 4");
    const oldLabel = formatDatasetName(published);
    const revised = structuredClone(published);
    revised.properties["ihv:processing_metadata"] = {
      survey_area: {
        processing_revision: "v1",
        version: "a".repeat(64),
        coverage: "partial",
      },
    };
    expect(formatDatasetName(revised)).toBe(oldLabel + " - Survey v1 aaaaaaaa (partial)");
    expect(formatDatasetName(published)).toBe(oldLabel);

    expect(datasetBoundaryLabel(associated([association("C High PG boundary")]))).toBe(
      "UgCS - Ca-Cc",
    );
    expect(datasetBoundaryLabel(associated([association("Big-1", "proposed")]))).toBe("All");
  });
});

describe("formatDatasetName", () => {
  it("shows the coverage of each partial boundary", () => {
    const covered = (boundaries?: unknown) =>
      feature({
        "ihv:block_id": "Cd",
        ...(boundaries ? { "ihv:boundary_coverage": { boundaries } } : {}),
      });
    const boundary = (name: string, percent: number | string) => ({
      boundary_name: name,
      valid_percent: percent,
    });
    const plain = formatDatasetName(covered());
    const named = (...boundaries: ReturnType<typeof boundary>[]) =>
      formatDatasetName(covered(boundaries));

    expect(named(boundary("Cd", 24.2))).toBe(plain + " (24% coverage)");
    expect(named(boundary("Cd", 98.96))).toBe(plain + " (98% coverage)");
    expect(named(boundary("Cb", 7.04), boundary("Cc", 95.5), boundary("Cd", 100))).toBe(
      plain + " (Cb 7%, Cc 95% coverage)",
    );
    expect(
      named(boundary("Big 3/Still boundary", 99.95), boundary("Big 4/Still boundary", 44.73)),
    ).toBe(plain + " (Big 4 44% coverage)");
    for (const complete of [[boundary("Cd", 99)], [], [boundary("Cd", "24")], [null], "x"]) {
      expect(formatDatasetName(covered(complete))).toBe(plain);
    }
  });
});

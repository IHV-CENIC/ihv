/** Check that the map lists published splats from the viewer catalog with viewer links. */

import { describe, expect, it } from "vitest";

import { groupSplatsByBlock, loadPublishedSplats, publishedSplats } from "@/mapSplatCatalog";

/** The splat review site's catalog module, which the viewer also imports. */
const VIEWER_CATALOG = new URL(
  "../../../splat/review/public/direction-trials.js",
  import.meta.url,
).href;

const sha = (digit: string) => digit.repeat(64);

const trials: Record<string, Record<string, string>> = {
  experiment: {
    publication: "experiment",
    block: "P",
    captureDate: "2026-07-24",
    label: "Trial",
    file: `data/experiments/trial-${sha("1")}.ply`,
  },
  older: {
    publication: "published",
    block: "P",
    captureDate: "2026-06-01",
    label: "June",
    file: `data/published/P/2026-06-01/drone/${sha("2")}/splat.ply`,
  },
  newer: {
    publication: "published",
    block: "P",
    captureDate: "2026-07-24",
    label: "July",
    file: `data/published/P/2026-07-24/drone/${sha("3")}/splat.ply`,
  },
  north: {
    publication: "published",
    block: "B North",
    captureDate: "2026-07-13",
    label: "North",
    file: `data/published/B North/2026-07-13/i360/${sha("4")}/splat.ply`,
  },
  "odd key": {
    publication: "published",
    block: "B North",
    captureDate: "2026-07-01",
    label: "Odd",
    file: `data/published/B North/2026-07-01/i360/${sha("5")}/splat.ply`,
  },
  mutable: {
    publication: "published",
    block: "P",
    captureDate: "2026-08-01",
    label: "Mutable",
    file: "data/published/P/2026-08-01/drone/latest/splat.ply",
  },
  unplaced: {
    publication: "published",
    captureDate: "2026-08-02",
    label: "No block",
    file: `data/published/P/2026-08-02/drone/${sha("6")}/splat.ply`,
  },
};

describe("publishedSplats", () => {
  it("keeps immutable published references and opens each in the viewer", async () => {
    const splats = publishedSplats(trials);
    expect(splats.map((splat) => splat.key)).toStrictEqual([
      "north",
      "odd key",
      "newer",
      "older",
    ]);
    expect(splats[2]).toStrictEqual({
      key: "newer",
      label: "July",
      block: "P",
      captureDate: "2026-07-24",
      sha256: sha("3"),
      viewerUrl: "/splats/?model=newer",
    });
    expect(splats[1].viewerUrl).toBe("/splats/?model=odd%20key");
    expect(publishedSplats(null)).toStrictEqual([]);
    expect(
      groupSplatsByBlock(splats).map(([block, items]) => [block, items.length]),
    ).toStrictEqual([
      ["B North", 2],
      ["P", 2],
    ]);

    const real: { directionTrials: unknown } = await import(/* @vite-ignore */ VIEWER_CATALOG);
    const published = publishedSplats(real.directionTrials);
    const accepted = published.find((splat) => splat.key === "stitchedfull100holefillcap1m4k");
    expect(accepted?.block).toBe("P");
    expect(accepted?.captureDate).toBe("2026-07-24");
    expect(accepted?.sha256).toMatch(/^089c8c1f750c/);
    expect(published.some((splat) => splat.key === "stitchedcoveragepairfull4k")).toBe(false);
    expect(published.every((splat) => trials[splat.key]?.publication !== "experiment")).toBe(
      true,
    );

    const requested: string[] = [];
    const loaded = await loadPublishedSplats(async (url) => {
      requested.push(url);
      return { directionTrials: trials };
    });
    expect(requested).toStrictEqual(["/splats/direction-trials.js"]);
    expect(loaded.length).toBe(4);
    await expect(
      loadPublishedSplats(async () => {
        throw new Error("offline");
      }),
    ).rejects.toThrow(/offline/);
  });
});

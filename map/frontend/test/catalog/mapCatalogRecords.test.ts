/** Check how buildMapDatasets restores saved choices onto the current catalog items. */

import { describe, expect, it } from "vitest";

import { buildMapDatasets } from "@/catalog/mapCatalogRecords";
import { tileUrl } from "@/mapRasterRendering";
import type { Dataset, MapFeature, PersistedUiState, RasterAsset } from "@/types";

const TIFF = "image/tiff; application=geotiff; profile=cloud-optimized";

function cog(name: string, extra: Partial<RasterAsset> = {}): RasterAsset {
  return { href: `https://example.org/${name}.tif`, type: TIFF, roles: ["data"], ...extra };
}

function clip(name: string, blockName: string): RasterAsset {
  return cog(name, {
    roles: ["data", "boundary-clip"],
    "ihv:boundary_id": name,
    "ihv:boundary_name": blockName,
    "ihv:boundary_type": "vineyard_block",
  });
}

function feature(
  id: string | number,
  properties: Record<string, string>,
  assets: Record<string, RasterAsset>,
): MapFeature {
  return {
    type: "Feature",
    id,
    geometry: null,
    bbox: [-122.3, 38.1, -122.2, 38.2],
    properties: { datetime: "2026-07-24T18:00:00Z", ...properties },
    assets,
  };
}

const FEATURES = [
  feature(
    "ms",
    { "ihv:modality": "multispectral" },
    { data: cog("ms"), block_b: clip("ms_block_b", "Block B") },
  ),
  feature(
    "rgb",
    { title: "RGB orthomosaic" },
    { data: cog("rgb_orthomosaic"), block_b: clip("rgb_block_b", "Block B") },
  ),
  feature("plain", { title: "RGB photo" }, { data: cog("plain") }),
  feature(7, { "ihv:modality": "multispectral" }, { data: cog("seven") }),
  feature("ndvi_map", { title: "NDVI vegetation index" }, { data: cog("ndvi_map") }),
  // IDs that name Object prototype members, which a plain record lookup can reach.
  feature(
    "constructor",
    { title: "RGB orthomosaic" },
    { data: cog("constructor_rgb_orthomosaic") },
  ),
  feature("toString", { "ihv:modality": "multispectral" }, { data: cog("to_string") }),
];

/** Build datasets with saved fields that may break the stored types, as old browsers can. */
function build(saved: Record<string, unknown> = {}): Dataset[] {
  return buildMapDatasets({ features: FEATURES }, {
    version: 2,
    ...saved,
  } as PersistedUiState);
}

function datasetById(datasets: Dataset[], id: string): Dataset {
  const dataset = datasets.find((item) => String(item.feature.id) === id);
  if (!dataset) throw new Error(`no dataset ${id}`);
  return dataset;
}

const ids = (datasets: Dataset[]) => datasets.map((dataset) => String(dataset.feature.id));

describe("buildMapDatasets", () => {
  it("starts from the default view of each dataset", () => {
    const datasets = build();
    expect(datasetById(datasets, "ms")).toMatchObject({
      kind: "multispectral",
      vegetationIndex: "ndvi",
      rasterViewId: "all",
    });
    expect(datasetById(datasets, "rgb")).toMatchObject({
      supportsRgbVari: true,
      rgbRendering: "rgb",
    });
    expect(datasetById(datasets, "plain")).toMatchObject({
      supportsRgbVari: false,
      rgbRendering: null,
    });
    expect(datasetById(datasets, "ndvi_map").kind).toBe("vegetation_index");
    expect(datasets.every((dataset) => dataset.enabled)).toBe(true);
  });

  it("restores a saved vegetation index on a multispectral dataset, with its tile URL", () => {
    const dataset = datasetById(build({ vegetationIndexByDatasetId: { ms: "ndre" } }), "ms");
    expect(dataset.vegetationIndex).toBe("ndre");
    expect(dataset.tileUrl).toBe(tileUrl(dataset.asset, "multispectral", "ndre"));
  });

  it("finds a saved value under the string form of a numeric feature ID", () => {
    const datasets = build({ vegetationIndexByDatasetId: { 7: "evi" } });
    expect(datasetById(datasets, "7").vegetationIndex).toBe("evi");
  });

  it("restores no vegetation index that is unknown or saved for another kind", () => {
    const datasets = build({
      vegetationIndexByDatasetId: { ms: "invalid", rgb: "ndre", ndvi_map: "gndvi" },
    });
    const defaults = build();
    expect(datasetById(datasets, "ms").vegetationIndex).toBe("ndvi");
    expect(datasetById(datasets, "rgb")).toEqual(datasetById(defaults, "rgb"));
    expect(datasetById(datasets, "ndvi_map")).toEqual(datasetById(defaults, "ndvi_map"));
  });

  it("restores VARI only on an orthomosaic that offers it", () => {
    const datasets = build({ rgbRenderingByDatasetId: { rgb: "vari", plain: "vari" } });
    const rgb = datasetById(datasets, "rgb");
    expect(rgb.rgbRendering).toBe("vari");
    expect(rgb.tileUrl).toBe(tileUrl(rgb.asset, "rgb", null, "vari"));
    expect(datasetById(datasets, "plain").rgbRendering).toBeNull();
  });

  it("restores no RGB rendering that is unknown", () => {
    const datasets = build({ rgbRenderingByDatasetId: { rgb: "ndvi" } });
    expect(datasetById(datasets, "rgb").rgbRendering).toBe("rgb");
  });

  it("restores a clip view that the item still publishes, with the saved index", () => {
    const dataset = datasetById(
      build({
        rasterViewByDatasetId: { ms: "clip:block_b" },
        vegetationIndexByDatasetId: { ms: "gndvi" },
      }),
      "ms",
    );
    expect(dataset.rasterViewId).toBe("clip:block_b");
    expect(dataset.asset.href).toBe("https://example.org/ms_block_b.tif");
    expect(dataset.tileUrl).toBe(tileUrl(dataset.asset, "multispectral", "gndvi"));
  });

  it("restores a clip view with the saved VARI rendering", () => {
    const dataset = datasetById(
      build({
        rasterViewByDatasetId: { rgb: "clip:block_b" },
        rgbRenderingByDatasetId: { rgb: "vari" },
      }),
      "rgb",
    );
    expect(dataset.asset.href).toBe("https://example.org/rgb_block_b.tif");
    expect(dataset.tileUrl).toBe(tileUrl(dataset.asset, "rgb", null, "vari"));
  });

  it("keeps the full view when the saved clip is gone", () => {
    const dataset = datasetById(
      build({ rasterViewByDatasetId: { ms: "clip:missing" } }),
      "ms",
    );
    expect(dataset.rasterViewId).toBe("all");
    expect(dataset.asset.href).toBe("https://example.org/ms.tif");
  });

  it.each([null, "ndre", ["ms"], 7])(
    "restores nothing from a saved field that is %j",
    (saved) => {
      expect(
        build({
          vegetationIndexByDatasetId: saved,
          rgbRenderingByDatasetId: saved,
          rasterViewByDatasetId: saved,
        }),
      ).toEqual(build());
    },
  );

  it("restores nothing from Object prototype members for IDs such as constructor", () => {
    expect(
      build({
        vegetationIndexByDatasetId: {},
        rgbRenderingByDatasetId: {},
        rasterViewByDatasetId: {},
      }),
    ).toEqual(build());
  });

  it("restores the saved order and puts datasets it does not name at the end", () => {
    expect(ids(build({ orderedDatasetIds: ["plain", "ms"] }))).toEqual([
      "plain",
      "ms",
      "rgb",
      "7",
      "ndvi_map",
      "constructor",
      "toString",
    ]);
    expect(ids(build({ orderedDatasetIds: ["plain", 7] }))).toEqual(ids(build()));
  });

  it("restores the saved selection when the saved catalog shares an ID with this one", () => {
    const datasets = build({ enabledDatasetIds: ["rgb"], knownDatasetIds: ["rgb", "gone"] });
    expect(
      datasets.filter((dataset) => dataset.enabled).map((dataset) => dataset.feature.id),
    ).toEqual(["rgb"]);
  });

  it("enables every dataset when the saved catalog shares no ID with this one", () => {
    const datasets = build({ enabledDatasetIds: ["gone"], knownDatasetIds: ["gone"] });
    expect(datasets.every((dataset) => dataset.enabled)).toBe(true);
  });
});

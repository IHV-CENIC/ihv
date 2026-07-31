/** Define public raster labels, selectable presentations, and TiTiler URL policy. */

import { assetIsRgbProduct } from "./mapDatasetMetadata";
import { TITILER_URL } from "./mapPublicSources";
import type { DatasetKind, RasterAsset, RgbRendering, VegetationIndex } from "./types";

/** Display labels for the dataset groups and static index products shown in map controls. */
export const DATASET_LABELS: Record<DatasetKind, string> = {
  rgb: "RGB",
  multispectral: "Multispectral",
  vegetation_index: "Vegetation index",
};
/** Display labels and selectable values for multispectral index rendering. */
export const VEGETATION_INDEX_LABELS: Record<VegetationIndex, string> = {
  ndvi: "NDVI",
  ndre: "NDRE",
  gndvi: "GNDVI",
  msavi: "MSAVI",
  evi: "EVI",
  ndwi: "NDWI",
};
/** Select-control options derived from the supported public-map index labels. */
export const VEGETATION_INDEX_OPTIONS = Object.entries(VEGETATION_INDEX_LABELS).map(
  ([value, label]) => ({ value: value as VegetationIndex, label }),
);
/** Select-control options for RGB imagery that supports visible-band index rendering. */
export const RGB_RENDERING_OPTIONS: ReadonlyArray<{ label: string; value: RgbRendering }> = [
  { value: "rgb", label: "RGB" },
  { value: "vari", label: "VARI" },
];
/** Explain every vegetation or visible-band index the public-map controls can select. */
export const VEGETATION_INDEX_HELP_ITEMS = [
  {
    label: "NDVI",
    description:
      "A broad canopy-vigor signal from near-infrared and red light. Compare it across like-for-like captures to find relative vegetation differences.",
  },
  {
    label: "NDRE",
    description:
      "A near-infrared and red-edge signal that can show chlorophyll variation in established or denser canopy where NDVI may level off.",
  },
  {
    label: "GNDVI",
    description:
      "A near-infrared and green-light signal useful for comparing chlorophyll-related canopy variation.",
  },
  {
    label: "MSAVI",
    description:
      "A soil-adjusted vegetation signal intended to reduce exposed-soil influence when canopy cover is sparse or early in the season.",
  },
  {
    label: "EVI",
    description:
      "An enhanced vegetation signal that can retain contrast in denser canopy. Interpret it with capture and processing context.",
  },
  {
    label: "NDWI",
    description:
      "A green and near-infrared water-contrast signal. It is not a direct vine-water measurement and needs field context.",
  },
  {
    label: "VARI",
    description:
      "A visible-band vegetation signal for RGB imagery. It helps compare visible vegetation variation but has no near-infrared or red-edge information.",
  },
] as const;

const VEGETATION_INDEX_EXPRESSIONS: Record<VegetationIndex, string> = {
  ndvi: "(b3-b1)/(b3+b1)",
  ndre: "(b3-b4)/(b3+b4)",
  gndvi: "(b3-b2)/(b3+b2)",
  msavi: "(2*b3+1-sqrt((2*b3+1)*(2*b3+1)-8*(b3-b1)))/2",
  evi: "2.5*(b3-b1)/(b3+6*b1-7.5*b2+1)",
  ndwi: "(b2-b3)/(b2+b3)",
};
const VARI_EXPRESSION = "(b2-b1)/(b2+b1-b3)";

/** Return whether a persisted value names an RGB orthomosaic presentation. */
export function isRgbRendering(value: unknown): value is RgbRendering {
  return value === "rgb" || value === "vari";
}

/** Return whether a raster should use the standard vegetation color scale. */
export function usesVegetationScale(
  asset: RasterAsset,
  kind: DatasetKind,
  rgbRendering: RgbRendering | null = null,
): boolean {
  return rgbRendering === "vari" || (kind !== "rgb" && !assetIsRgbProduct(asset));
}

/** Build the TiTiler URL for one catalog asset and selected index or RGB presentation. */
export function tileUrl(
  asset: RasterAsset,
  kind: DatasetKind,
  vegetationIndex: VegetationIndex | null = null,
  rgbRendering: RgbRendering | null = null,
): string {
  const params = new URLSearchParams({ url: asset.href });
  if (kind === "multispectral") {
    params.set("expression", VEGETATION_INDEX_EXPRESSIONS[vegetationIndex || "ndvi"]);
  } else if (rgbRendering === "vari") {
    params.set("expression", VARI_EXPRESSION);
  }
  if (usesVegetationScale(asset, kind, rgbRendering)) {
    params.set("nodata", "0");
    params.set("rescale", "-1,1");
    params.set("colormap_name", "rdylgn");
  }
  return `${TITILER_URL}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?${params}`;
}

/** Interpret STAC raster records as display-ready, TiTiler-backed public-map datasets. */

import { TITILER_URL } from "./mapPublicSources";
import type {
  DatasetKind,
  MapFeature,
  RasterAsset,
  RgbRendering,
  VegetationIndex,
} from "./types";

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
/** Smallest orthomosaic side that remains useful in the public map. */
export const MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS = 50;

const VEGETATION_INDEX_EXPRESSIONS: Record<VegetationIndex, string> = {
  ndvi: "(b3-b1)/(b3+b1)",
  ndre: "(b3-b4)/(b3+b4)",
  gndvi: "(b3-b2)/(b3+b2)",
  msavi: "(2*b3+1-sqrt((2*b3+1)*(2*b3+1)-8*(b3-b1)))/2",
  evi: "2.5*(b3-b1)/(b3+6*b1-7.5*b2+1)",
  ndwi: "(b2-b3)/(b2+b3)",
};
const VARI_EXPRESSION = "(b2-b1)/(b2+b1-b3)";
const DATASET_SOURCE_DISPLAY_NAMES: Record<string, string> = {
  dji: "DJI",
  gis: "GIS",
  i360: "I360",
  m3m: "M3M",
};
const EARTH_RADIUS_METERS = 6_371_008.8;

/** Derive the public-map group from the catalog record's ID and metadata. */
export function datasetKind(feature: MapFeature): DatasetKind {
  const values = [
    feature.id,
    feature.properties?.["ihv:modality"],
    feature.properties?.modality,
    feature.properties?.title,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  if (vegetationIndexFromFeature(feature) || values.includes("vegetation")) {
    return "vegetation_index";
  }
  if (values.includes("multispectral")) return "multispectral";
  return "rgb";
}

/** Return whether a persisted value names a supported multispectral index. */
export function isVegetationIndex(value: unknown): value is VegetationIndex {
  return (
    typeof value === "string" &&
    Object.prototype.hasOwnProperty.call(VEGETATION_INDEX_LABELS, value)
  );
}

/** Return whether a persisted value names an RGB orthomosaic presentation. */
export function isRgbRendering(value: unknown): value is RgbRendering {
  return value === "rgb" || value === "vari";
}

/** Infer a static vegetation-index product type from catalog metadata. */
export function vegetationIndexFromFeature(feature: MapFeature): VegetationIndex | null {
  const values = [
    feature.id,
    feature.properties?.["ihv:modality"],
    feature.properties?.modality,
    feature.properties?.title,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return (
    (Object.keys(VEGETATION_INDEX_LABELS) as VegetationIndex[]).find((index) =>
      values.includes(index),
    ) || null
  );
}

/** Return whether one catalog asset is a publicly reachable GeoTIFF raster. */
export function assetIsRaster(asset: RasterAsset): boolean {
  const href = typeof asset?.href === "string" ? asset.href : "";
  const mediaType = typeof asset?.type === "string" ? asset.type : "";
  return (
    /^https?:\/\//i.test(href) &&
    (mediaType.includes("tiff") || /\.tif{1,2}(?:$|\?)/i.test(href))
  );
}

/** Find the first public GeoTIFF asset supplied by a catalog feature. */
export function findRasterAsset(feature: MapFeature): RasterAsset | null {
  return Object.values(feature.assets || {}).find(assetIsRaster) || null;
}

/** Parse the catalog capture timestamp shared by map filter and display helpers. */
function captureDate(feature: MapFeature): Date | null {
  const datetime = feature.properties?.datetime || feature.properties?.start_datetime;
  if (!datetime) return null;
  const date = new Date(datetime);
  return Number.isNaN(date.valueOf()) ? null : date;
}

/** Normalize a catalog capture timestamp into the map's stable day-level filter value. */
export function datasetDate(feature: MapFeature): string | null {
  return captureDate(feature)?.toISOString().slice(0, 10) || null;
}

/** Format a catalog capture timestamp in the UTC minute precision shown by imagery controls. */
export function formatCaptureTimestamp(feature: MapFeature): string {
  return captureDate(feature)?.toISOString().slice(0, 16).replace("T", " ") || "Date unknown";
}

/** Collapse relevant catalog metadata into a case-normalized product-classification string. */
function datasetMetadataText(feature: MapFeature): string {
  const properties = feature.properties || {};
  return [
    feature.id,
    properties["ihv:source"],
    properties["ihv:modality"],
    properties["ihv:processing_metadata"],
    properties["ihv:public_asset_uri"],
    properties["ihv:source_set_id"],
  ]
    .filter(Boolean)
    .map((value) => (typeof value === "string" ? value : JSON.stringify(value)))
    .join(" ")
    .toLowerCase();
}

/** Return whether a published orthomosaic COG is too small for the public map. */
export function isTinyOrthomosaicCog(feature: MapFeature, asset: RasterAsset): boolean {
  const metadata = datasetMetadataText(feature);
  const isOrthomosaic = metadata.includes("orthomosaic") || metadata.includes("orthophoto");
  const isCog =
    String(asset.type || "")
      .toLowerCase()
      .includes("cloud-optimized") || /\.cog\.tiff?(?:$|\?)/i.test(asset.href);
  if (!isOrthomosaic || !isCog || !Array.isArray(feature.bbox) || feature.bbox.length !== 4) {
    return false;
  }
  const [minLongitude, minLatitude, maxLongitude, maxLatitude] = feature.bbox;
  if (
    ![minLongitude, minLatitude, maxLongitude, maxLatitude].every(Number.isFinite) ||
    minLongitude >= maxLongitude ||
    minLatitude >= maxLatitude
  ) {
    return false;
  }
  const toRadians = (degrees: number) => (degrees * Math.PI) / 180;
  const widthMeters =
    EARTH_RADIUS_METERS *
    Math.abs(toRadians(maxLongitude - minLongitude)) *
    Math.cos(toRadians((minLatitude + maxLatitude) / 2));
  const heightMeters = EARTH_RADIUS_METERS * Math.abs(toRadians(maxLatitude - minLatitude));
  return (
    widthMeters < MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS &&
    heightMeters < MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS
  );
}

/** Return the provenance label used at the start of a visible raster name. */
function datasetGenerationSource(feature: MapFeature): string {
  const metadata = datasetMetadataText(feature);
  if (metadata.includes("pix4d")) return "Pix4D";
  if (
    metadata.includes("opendronemap") ||
    metadata.includes("scaleodm") ||
    metadata.includes("odm")
  ) {
    return "ODM";
  }
  const source = String(feature.properties?.["ihv:source"] || "").trim();
  return source ? DATASET_SOURCE_DISPLAY_NAMES[source.toLowerCase()] || source : "Unknown";
}

/** Return the product-format portion of the public raster label. */
function datasetFormat(feature: MapFeature): string {
  const metadata = datasetMetadataText(feature);
  const vegetationIndex = vegetationIndexFromFeature(feature);
  if (vegetationIndex) return VEGETATION_INDEX_LABELS[vegetationIndex];
  if (metadata.includes("vegetation")) return "Vegetation index";
  if (metadata.includes("orthomosaic") || metadata.includes("orthophoto")) {
    return "Orthomosaic";
  }
  if (metadata.includes("multispectral")) return "Multispectral";
  if (metadata.includes("rgb")) return "RGB";
  return "Raster";
}

/** Return the normalized vineyard block label used by public raster controls. */
export function datasetBlock(feature: MapFeature): string {
  const block = String(feature.properties?.["ihv:block_id"] || "").trim();
  return block || "All";
}

/** Build the stable `source - format - block` label used by dataset controls. */
export function formatDatasetName(feature: MapFeature): string {
  return [
    datasetGenerationSource(feature),
    datasetFormat(feature),
    datasetBlock(feature),
  ].join(" - ");
}

/** Return whether an asset explicitly represents an RGB-only product. */
function assetLooksRgbProduct(asset: RasterAsset): boolean {
  return /(?:\.rgb\.|rgb)/i.test(asset.href);
}

/** Return whether a catalog item is an RGB orthomosaic whose bands support VARI rendering. */
export function supportsRgbVari(feature: MapFeature, asset: RasterAsset): boolean {
  const metadata = datasetMetadataText(feature);
  const isOrthomosaic =
    metadata.includes("orthomosaic") ||
    metadata.includes("orthophoto") ||
    /orthomosaic|orthophoto/i.test(asset.href);
  return (
    datasetKind(feature) === "rgb" &&
    isOrthomosaic &&
    (metadata.includes("rgb") || assetLooksRgbProduct(asset))
  );
}

/** Return whether a raster should use the standard vegetation color scale. */
export function usesVegetationScale(
  asset: RasterAsset,
  kind: DatasetKind,
  rgbRendering: RgbRendering | null = null,
): boolean {
  return rgbRendering === "vari" || (kind !== "rgb" && !assetLooksRgbProduct(asset));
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

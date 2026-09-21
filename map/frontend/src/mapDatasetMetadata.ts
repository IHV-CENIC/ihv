/** Interpret public STAC metadata as validated raster datasets and display identities. */

import boundaryAliases from "../../../ingestion/boundary_aliases.json";

import type { DatasetKind, MapFeature, RasterAsset, VegetationIndex } from "./types";

const SUPPORTED_VEGETATION_INDICES: ReadonlyArray<VegetationIndex> = [
  "ndvi",
  "ndre",
  "gndvi",
  "msavi",
  "evi",
  "ndwi",
];
const DATASET_SOURCE_DISPLAY_NAMES: Record<string, string> = {
  dji: "DJI",
  gis: "GIS",
  i360: "I360",
  m3m: "M3M",
};
const MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS = 50;
const EARTH_RADIUS_METERS = 6_371_008.8;

/** Return whether a persisted value names a supported multispectral index. */
export function isVegetationIndex(value: unknown): value is VegetationIndex {
  return (
    typeof value === "string" &&
    SUPPORTED_VEGETATION_INDICES.includes(value as VegetationIndex)
  );
}

/** Infer a static vegetation-index product type from catalog metadata. */
export function vegetationIndexFromFeature(feature: MapFeature): VegetationIndex | null {
  const metadata = datasetIdentityText(feature);
  return SUPPORTED_VEGETATION_INDICES.find((index) => metadata.includes(index)) || null;
}

/** Derive the public-map group from the catalog record's ID and metadata. */
export function datasetKind(feature: MapFeature): DatasetKind {
  const metadata = datasetIdentityText(feature);
  if (vegetationIndexFromFeature(feature) || metadata.includes("vegetation")) {
    return "vegetation_index";
  }
  if (metadata.includes("multispectral")) return "multispectral";
  return "rgb";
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

/** Normalize a catalog capture timestamp into the map's stable day-level filter value. */
export function datasetDate(feature: MapFeature): string | null {
  return captureDate(feature)?.toISOString().slice(0, 10) || null;
}

/** Format a catalog capture timestamp in the UTC minute precision shown by imagery controls. */
export function formatCaptureTimestamp(feature: MapFeature): string {
  return captureDate(feature)?.toISOString().slice(0, 16).replace("T", " ") || "Date unknown";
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

/** Return the normalized vineyard block label used by public raster controls. */
export function datasetBlock(feature: MapFeature): string {
  const block = String(feature.properties?.["ihv:block_id"] || "").trim();
  for (const [canonical, alias] of Object.entries(boundaryAliases.blocks)) {
    if (
      [canonical, alias.path, alias.display].some(
        (name) => name.toLowerCase() === block.toLowerCase(),
      )
    ) {
      return alias.display;
    }
  }
  return block || "All";
}

/** Name an imagery boundary, including the provenance of known UgCS routes. */
export function datasetBoundaryLabel(feature: MapFeature): string {
  const boundary = datasetBlock(feature);
  const normalized = boundary.toLowerCase();
  for (const [canonical, alias] of Object.entries(boundaryAliases.routes)) {
    if (
      [canonical, alias.path, alias.display].some((name) => name.toLowerCase() === normalized)
    ) {
      return `UgCS - ${alias.display}`;
    }
  }
  return boundary;
}

/** Build the stable `source - format - block` label used by dataset controls. */
export function formatDatasetName(feature: MapFeature): string {
  return [
    datasetGenerationSource(feature),
    datasetFormat(feature),
    datasetBlock(feature),
  ].join(" - ");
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
    (metadata.includes("rgb") || assetIsRgbProduct(asset))
  );
}

/** Return whether an asset explicitly represents an RGB-only product. */
export function assetIsRgbProduct(asset: RasterAsset): boolean {
  return /(?:\.rgb\.|rgb)/i.test(asset.href);
}

/** Parse the catalog capture timestamp shared by map filter and display helpers. */
function captureDate(feature: MapFeature): Date | null {
  const datetime = feature.properties?.datetime || feature.properties?.start_datetime;
  if (!datetime) return null;
  const date = new Date(datetime);
  return Number.isNaN(date.valueOf()) ? null : date;
}

/** Collapse identity fields into the normalized text used for broad dataset grouping. */
function datasetIdentityText(feature: MapFeature): string {
  return [
    feature.id,
    feature.properties?.["ihv:modality"],
    feature.properties?.modality,
    feature.properties?.title,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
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
  if (vegetationIndex) return vegetationIndex.toUpperCase();
  if (metadata.includes("vegetation")) return "Vegetation index";
  if (metadata.includes("orthomosaic") || metadata.includes("orthophoto")) {
    return "Orthomosaic";
  }
  if (metadata.includes("multispectral")) return "Multispectral";
  if (metadata.includes("rgb")) return "RGB";
  return "Raster";
}

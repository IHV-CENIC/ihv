import type { Dataset, DatasetKind, MapFeature, RasterAsset, VegetationIndex } from "./types";

export const STAC_SEARCH_URL = "/stac/search";
export const TITILER_URL = "/titiler";
export const BOUNDARY_GEOJSON_URL = "/boundaries.geojson";
export const SENSOR_GEOJSON_URL = "/sensors.geojson";
export const DATASET_LABELS: Record<DatasetKind, string> = {
  rgb: "RGB",
  multispectral: "Multispectral",
  vegetation_index: "Vegetation index",
};
export const VEGETATION_INDEX_LABELS: Record<VegetationIndex, string> = {
  ndvi: "NDVI",
  ndre: "NDRE",
  gndvi: "GNDVI",
};
export const VEGETATION_INDEX_OPTIONS = Object.entries(VEGETATION_INDEX_LABELS).map(
  ([value, label]) => ({ value: value as VegetationIndex, label }),
);
const VEGETATION_INDEX_EXPRESSIONS: Record<VegetationIndex, string> = {
  ndvi: "(b3-b1)/(b3+b1)",
  ndre: "(b3-b4)/(b3+b4)",
  gndvi: "(b3-b2)/(b3+b2)",
};
const DATASET_SOURCE_DISPLAY_NAMES: Record<string, string> = {
  dji: "DJI",
  gis: "GIS",
  i360: "I360",
  m3m: "M3M",
};
export const SENSOR_LABEL_MAX_SCALE_METERS = 100;
const SENSOR_LABEL_REFERENCE_PIXELS = 100;
const EARTH_CIRCUMFERENCE_METERS = 40075016.68557849;
export const MINIMUM_VISIBLE_ORTHOMOSAIC_DIMENSION_METERS = 50;
const EARTH_RADIUS_METERS = 6_371_008.8;

export function featureStateId(feature: MapFeature): string | null {
  return feature.id == null ? null : String(feature.id);
}

export function safeLayerId(datasetId: string | number | undefined): string {
  return `ihv-raster-${String(datasetId || "dataset").replace(/[^a-zA-Z0-9_-]/g, "-")}`;
}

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
  if (values.includes("ndvi") || values.includes("vegetation")) return "vegetation_index";
  if (values.includes("multispectral")) return "multispectral";
  return "rgb";
}

export function isVegetationIndex(value: unknown): value is VegetationIndex {
  return (
    typeof value === "string" &&
    Object.prototype.hasOwnProperty.call(VEGETATION_INDEX_LABELS, value)
  );
}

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

export function assetIsRaster(asset: RasterAsset): boolean {
  const href = typeof asset?.href === "string" ? asset.href : "";
  const mediaType = typeof asset?.type === "string" ? asset.type : "";
  return (
    /^https?:\/\//i.test(href) &&
    (mediaType.includes("tiff") || /\.tif{1,2}(?:$|\?)/i.test(href))
  );
}

export function findRasterAsset(feature: MapFeature): RasterAsset | null {
  return Object.values(feature.assets || {}).find(assetIsRaster) || null;
}

export function datasetDate(feature: MapFeature): string | null {
  const datetime = feature.properties?.datetime || feature.properties?.start_datetime;
  if (!datetime) return null;
  const date = new Date(datetime);
  return Number.isNaN(date.valueOf()) ? null : date.toISOString().slice(0, 10);
}

export function formatDate(feature: MapFeature): string {
  return datasetDate(feature) || "Date unknown";
}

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

/** Return whether a published raster is too small to be useful in the public map. */
export function isTinyOrthomosaicCog(feature: MapFeature, asset: RasterAsset): boolean {
  const metadata = datasetMetadataText(feature);
  const isOrthomosaic = metadata.includes("orthomosaic") || metadata.includes("orthophoto");
  const isCog =
    String(asset.type || "").toLowerCase().includes("cloud-optimized") ||
    /\.cog\.tiff?(?:$|\?)/i.test(asset.href);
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

function datasetFormat(feature: MapFeature): string {
  const metadata = datasetMetadataText(feature);
  const vegetationIndex = vegetationIndexFromFeature(feature);
  if (vegetationIndex) return VEGETATION_INDEX_LABELS[vegetationIndex];
  if (metadata.includes("vegetation")) return "Vegetation index";
  if (metadata.includes("orthomosaic") || metadata.includes("orthophoto"))
    return "Orthomosaic";
  if (metadata.includes("multispectral")) return "Multispectral";
  if (metadata.includes("rgb")) return "RGB";
  return "Raster";
}

function datasetBlock(feature: MapFeature): string {
  const block = String(feature.properties?.["ihv:block_id"] || "").trim();
  return block || "All";
}

export function formatDatasetName(feature: MapFeature): string {
  return [
    datasetGenerationSource(feature),
    datasetFormat(feature),
    datasetBlock(feature),
  ].join(" - ");
}

function assetLooksRgbProduct(asset: RasterAsset): boolean {
  return /(?:\.rgb\.|rgb)/i.test(asset.href);
}

export function usesVegetationScale(asset: RasterAsset, kind: DatasetKind): boolean {
  return kind !== "rgb" && !assetLooksRgbProduct(asset);
}

export function tileUrl(
  asset: RasterAsset,
  kind: DatasetKind,
  vegetationIndex: VegetationIndex | null = null,
): string {
  const params = new URLSearchParams({ url: asset.href });
  if (usesVegetationScale(asset, kind)) {
    if (kind === "multispectral") {
      params.set("expression", VEGETATION_INDEX_EXPRESSIONS[vegetationIndex || "ndvi"]);
    }
    params.set("nodata", "0");
    params.set("rescale", "-1,1");
    params.set("colormap_name", "rdylgn");
  }
  return `${TITILER_URL}/cog/tiles/WebMercatorQuad/{z}/{x}/{y}.png?${params}`;
}

export function featureBounds(
  feature: MapFeature,
): [[number, number], [number, number]] | null {
  if (!Array.isArray(feature.bbox) || feature.bbox.length !== 4) return null;
  const [minX, minY, maxX, maxY] = feature.bbox;
  return [
    [minX, minY],
    [maxX, maxY],
  ];
}

export function sensorBlock(feature: MapFeature): string {
  return String(feature.properties?.block_id || "").trim() || "Unassigned";
}

export function sensorName(feature: MapFeature): string {
  return (
    feature.properties?.sensor_name ||
    feature.properties?.influx_device_id ||
    feature.properties?.sensor_id ||
    "Unnamed sensor"
  );
}

export function sensorLabelsVisibleAtScale(latitude: number, zoom: number): boolean {
  const metersPerPixel =
    (EARTH_CIRCUMFERENCE_METERS * Math.cos((latitude * Math.PI) / 180)) / 2 ** (zoom + 8);
  return metersPerPixel * SENSOR_LABEL_REFERENCE_PIXELS <= SENSOR_LABEL_MAX_SCALE_METERS;
}

export function reorderedDatasetItems(
  datasets: Dataset[],
  draggedLayerId: string,
  targetLayerId: string,
  placeAfter: boolean,
): Dataset[] | null {
  const ordered = [...datasets];
  const draggedIndex = ordered.findIndex(({ layerId }) => layerId === draggedLayerId);
  const targetIndex = ordered.findIndex(({ layerId }) => layerId === targetLayerId);
  if (draggedIndex < 0 || targetIndex < 0 || draggedIndex === targetIndex) return null;
  const [draggedDataset] = ordered.splice(draggedIndex, 1);
  const currentTargetIndex = ordered.findIndex(({ layerId }) => layerId === targetLayerId);
  ordered.splice(currentTargetIndex + (placeAfter ? 1 : 0), 0, draggedDataset);
  return ordered;
}

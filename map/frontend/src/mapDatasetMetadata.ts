/** Interpret public STAC metadata as validated raster datasets and display identities. */

import boundaryAliases from "../../../ingestion/config/boundary_aliases.json";

import type {
  DatasetKind,
  MapFeature,
  RasterAsset,
  RasterView,
  VegetationIndex,
} from "./types";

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
  const primary = feature.assets?.data;
  if (primary && assetIsRaster(primary)) return primary;
  return (
    Object.values(feature.assets || {}).find(
      (asset) => assetIsRaster(asset) && !asset.roles?.includes("boundary-clip"),
    ) || null
  );
}

/** Keep one full raster and its published boundary clips under one catalog item. */
export function datasetRasterViews(feature: MapFeature): RasterView[] {
  const full = findRasterAsset(feature);
  if (!full) return [];
  const views: RasterView[] = [{ asset: full, id: "all", label: "All" }];
  for (const [key, asset] of Object.entries(feature.assets || {})) {
    if (!assetIsRaster(asset) || !asset.roles?.includes("boundary-clip")) continue;
    const boundaryId = String(asset["ihv:boundary_id"] || "").trim();
    const boundaryName = String(asset["ihv:boundary_name"] || "").trim();
    const boundaryType = asset["ihv:boundary_type"];
    if (
      !boundaryId ||
      !boundaryName ||
      !["vineyard_block", "ugcs_route_boundary"].includes(boundaryType || "")
    )
      continue;
    const route = boundaryType === "ugcs_route_boundary";
    const display = displayBoundary(boundaryName, route);
    views.push({
      asset,
      id: `clip:${key}`,
      label: route ? `UgCS - ${display.display}` : display.display,
    });
  }
  return [views[0], ...views.slice(1).sort((a, b) => a.label.localeCompare(b.label))];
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

/** Resolve approved boundary identities once for both dataset names and menu groups. */
function displayBoundary(id: string, route: boolean): { display: string; route: boolean } {
  for (const [kind, aliases] of Object.entries(boundaryAliases)) {
    for (const [canonical, alias] of Object.entries(aliases)) {
      if (
        [canonical, alias.path, alias.display].some(
          (name) => name.toLowerCase() === id.toLowerCase(),
        )
      ) {
        return { display: alias.display, route: kind === "routes" };
      }
    }
  }
  return { display: id, route };
}

function datasetBoundaries(feature: MapFeature): Array<{ display: string; route: boolean }> {
  const properties = feature.properties || {};
  const associations = properties["ihv:source_metadata"]?.coverage_evidence?.associations;
  const identities: Array<{ id: string; route: boolean }> = [];
  for (const [field, route] of [
    ["ihv:block_id", false],
    ["ihv:route_boundary_id", true],
  ] as const) {
    const id = String(properties[field] || "").trim();
    if (id) identities.push({ id, route });
  }
  if (Array.isArray(associations)) {
    for (const association of associations) {
      if (
        association?.association_status !== "approved" ||
        !["vineyard_block", "ugcs_route_boundary"].includes(association.boundary_type)
      )
        continue;
      const id = String(association.boundary_id || "").trim();
      if (id)
        identities.push({ id, route: association.boundary_type === "ugcs_route_boundary" });
    }
  }
  const boundaries = new Map<string, { display: string; route: boolean }>();
  for (const identity of identities) {
    const { display, route } = displayBoundary(identity.id, identity.route);
    boundaries.set(`${route}:${display.toLowerCase()}`, { display, route });
  }
  return [...boundaries.values()].sort((a, b) => a.display.localeCompare(b.display));
}

/** Return normalized boundary names used by public raster controls. */
export function datasetBlock(feature: MapFeature): string {
  return (
    datasetBoundaries(feature)
      .map(({ display }) => display)
      .join(" + ") || "All"
  );
}

/** Name imagery boundaries, including the provenance of UgCS routes. */
export function datasetBoundaryLabel(feature: MapFeature): string {
  return (
    datasetBoundaries(feature)
      .map(({ display, route }) => (route ? `UgCS - ${display}` : display))
      .join(" + ") || "All"
  );
}

/** Build the stable `source - format - block` label used by dataset controls. */
export function formatDatasetName(feature: MapFeature): string {
  const parts = [
    datasetGenerationSource(feature),
    datasetFormat(feature),
    datasetBlock(feature),
  ];
  const label = parts.join(" - ") + boundaryCoverageSuffix(feature);
  const processing = feature.properties?.["ihv:processing_metadata"];
  if (!processing || typeof processing !== "object" || !("survey_area" in processing)) {
    return label;
  }
  const survey = processing.survey_area;
  if (
    !survey ||
    typeof survey !== "object" ||
    !("version" in survey) ||
    !("processing_revision" in survey) ||
    typeof survey.version !== "string" ||
    !/^[a-f0-9]{64}$/.test(survey.version) ||
    typeof survey.processing_revision !== "string" ||
    !/^v[1-9]\d*$/.test(survey.processing_revision)
  ) {
    return label;
  }
  const partial = "coverage" in survey && survey.coverage === "partial" ? " (partial)" : "";
  return `${label} - Survey ${survey.processing_revision} ${survey.version.slice(0, 8)}${partial}`;
}

/**
 * Return the measured share of each boundary that the raster covers less than 99%, such as
 * ` (24% coverage)`. A raster with more than one boundary names each one, such as
 * ` (Big 4 44% coverage)`. The share rounds down, so a label never claims more than was measured.
 */
function boundaryCoverageSuffix(feature: MapFeature): string {
  const coverage = feature.properties?.["ihv:boundary_coverage"];
  const boundaries: Array<{ boundary_name?: unknown; valid_percent?: unknown } | null> =
    Array.isArray(coverage?.boundaries) ? coverage.boundaries : [];
  const partial = boundaries.flatMap((boundary) => {
    const percent = boundary?.valid_percent;
    if (typeof percent !== "number" || !Number.isFinite(percent) || percent >= 99) return [];
    const name = String(boundary?.boundary_name ?? "").trim();
    return [{ name: displayBoundary(name, false).display, percent: Math.floor(percent) }];
  });
  if (partial.length === 0) return "";
  if (boundaries.length === 1) return ` (${partial[0].percent}% coverage)`;
  return ` (${partial.map(({ name, percent }) => `${name} ${percent}%`).join(", ")} coverage)`;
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

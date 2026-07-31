/** Build typed GeoJSON payloads and MapLibre sources for public-map feature owners. */

import type { FeatureCollection } from "geojson";
import type { GeoJSONSourceSpecification } from "maplibre-gl";

import type { MapFeature } from "./types";

/** Convert map feature arrays into the collection shape MapLibre sources require. */
export function featureCollection(features: MapFeature[]): FeatureCollection {
  return { type: "FeatureCollection" as const, features };
}

/** Build a typed GeoJSON source for a public-map feature collection. */
export function mapFeatureSource(features: MapFeature[]): GeoJSONSourceSpecification {
  return { type: "geojson", data: featureCollection(features) };
}

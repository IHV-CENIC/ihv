/** Request the public catalog, boundary, and sensor payloads without browser credentials. */

import {
  BOUNDARY_GEOJSON_URL,
  SENSOR_GEOJSON_URL,
  STAC_SEARCH_URL,
} from "../mapPublicSources";

/** JSON payload shape shared by the public map sources. */
export type MapSourcePayload = {
  features?: unknown;
};

/** Settled responses from the three independent public map sources. */
export type MapCatalogSourceResults = {
  boundaries: PromiseSettledResult<MapSourcePayload>;
  datasets: PromiseSettledResult<MapSourcePayload>;
  sensors: PromiseSettledResult<MapSourcePayload>;
};

/** Request one same-origin JSON payload and provide its source in HTTP failures. */
async function fetchMapSource(
  url: string,
  sourceName: string,
  options?: RequestInit,
): Promise<MapSourcePayload> {
  const response = await fetch(url, { ...options, credentials: "omit" });
  if (!response.ok) throw new Error(`${sourceName} returned HTTP ${response.status}`);
  return response.json() as Promise<MapSourcePayload>;
}

/**
 * Fetch all public map sources independently so an unavailable source does not hide others.
 *
 * Returns:
 *     Settled source results in their named map-domain slots.
 */
export async function fetchMapCatalogSources(): Promise<MapCatalogSourceResults> {
  const [datasets, boundaries, sensors] = await Promise.allSettled([
    fetchMapSource(STAC_SEARCH_URL, "STAC search", {
      body: JSON.stringify({ limit: 100 }),
      headers: { "content-type": "application/json" },
      method: "POST",
    }),
    fetchMapSource(BOUNDARY_GEOJSON_URL, "Boundary layer"),
    fetchMapSource(SENSOR_GEOJSON_URL, "Sensor layer"),
  ]);
  return { boundaries, datasets, sensors };
}

/** Request the public catalog, boundary, and sensor payloads without browser credentials. */

import {
  BOUNDARY_GEOJSON_URL,
  SENSOR_GEOJSON_URL,
  STAC_SEARCH_URL,
} from "../mapPublicSources";

/** JSON payload shape shared by the public map sources. */
export type MapSourcePayload = {
  features?: unknown;
  links?: { rel?: string; body?: { token?: string } }[];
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

/** Return whether a STAC feature is the archive copy of a map that a promoted rerun replaced. */
function isSuperseded(feature: unknown): boolean {
  const properties = (feature as { properties?: unknown } | null)?.properties;
  return (
    typeof properties === "object" && properties !== null && "superseded_by" in properties
  );
}

/**
 * Read every STAC page through the public proxy, including catalogs larger than 100 items.
 * The archive copies of replaced maps share the search, so they are left out.
 */
async function fetchCatalog(): Promise<MapSourcePayload> {
  const features: unknown[] = [];
  const tokens = new Set<string>();
  let token: string | undefined;
  do {
    const page = await fetchMapSource(STAC_SEARCH_URL, "STAC search", {
      body: JSON.stringify({ limit: 100, ...(token ? { token } : {}) }),
      headers: { "content-type": "application/json" },
      method: "POST",
    });
    if (!Array.isArray(page.features))
      throw new Error("STAC search returned invalid features");
    features.push(...page.features.filter((feature) => !isSuperseded(feature)));
    const next = page.links?.find(({ rel }) => rel === "next");
    token = next?.body?.token;
    if (next && (!token || tokens.has(token))) {
      throw new Error("STAC search returned an invalid pagination token");
    }
    if (token) tokens.add(token);
  } while (token);
  return { features };
}

/**
 * Fetch all public map sources independently so an unavailable source does not hide others.
 *
 * Returns:
 *     Settled source results in their named map-domain slots.
 */
export async function fetchMapCatalogSources(): Promise<MapCatalogSourceResults> {
  const [datasets, boundaries, sensors] = await Promise.allSettled([
    fetchCatalog(),
    fetchMapSource(BOUNDARY_GEOJSON_URL, "Boundary layer"),
    fetchMapSource(SENSOR_GEOJSON_URL, "Sensor layer"),
  ]);
  return { boundaries, datasets, sensors };
}

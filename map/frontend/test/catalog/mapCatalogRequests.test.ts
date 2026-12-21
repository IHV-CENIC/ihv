/** Check that fetchMapCatalogSources follows STAC POST tokens and rejects pagination cycles. */

import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchMapCatalogSources, type MapSourcePayload } from "@/catalog/mapCatalogRequests";

type FakeRequest = { url: string; options: RequestInit & { body?: string } };

/** Return the feature IDs of one catalog result, which must be fulfilled. */
function featureIds(result: PromiseSettledResult<MapSourcePayload>): unknown[] {
  if (result.status !== "fulfilled") throw result.reason;
  const features: unknown = result.value.features;
  if (!Array.isArray(features)) throw new Error("the catalog features are not an array");
  return features.map((feature: { id?: unknown }) => feature.id);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("fetchMapCatalogSources", () => {
  it("shows later raster pages without following unproxied STAC links", async () => {
    let cycle = false;
    const requests: FakeRequest[] = [];
    vi.stubGlobal("fetch", async (url: string, options: FakeRequest["options"]) => {
      requests.push({ url, options });
      if (url !== "/stac/search") return { ok: true, json: async () => ({ features: [] }) };
      const body: { token?: string } = JSON.parse(String(options.body));
      return {
        ok: true,
        json: async () => ({
          features: [{ id: body.token ? "later-raster" : "first-raster" }],
          links:
            body.token && !cycle
              ? []
              : [
                  {
                    rel: "next",
                    href: "http://wrong-host/search",
                    method: "POST",
                    body: { token: "page-two" },
                  },
                ],
        }),
      };
    });

    const result = await fetchMapCatalogSources();
    expect(featureIds(result.datasets)).toStrictEqual(["first-raster", "later-raster"]);
    expect(requests.every((request) => request.options.credentials === "omit")).toBe(true);
    expect(requests.every((request) => request.url.startsWith("/"))).toBe(true);

    cycle = true;
    const failed = await fetchMapCatalogSources();
    expect(failed.datasets.status).toBe("rejected");
    expect(failed.boundaries.status).toBe("fulfilled");
    expect(failed.sensors.status).toBe("fulfilled");
  });
});

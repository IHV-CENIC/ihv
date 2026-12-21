/**
 * Check that each DatasetSelectionList control sends one update that applies to the newest
 * datasets by layer ID, changes only the named datasets, and leaves its input unchanged.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { buildMapDatasets } from "@/catalog/mapCatalogRecords";
import { DatasetSelectionList } from "@/components/DatasetSelectionList";
import { tileUrl, usesVegetationScale } from "@/mapRasterRendering";
import type { Dataset, DatasetGrouping, MapFeature, RasterAsset } from "@/types";

afterEach(cleanup);

const TIFF = "image/tiff; application=geotiff; profile=cloud-optimized";

function cog(name: string, extra: Partial<RasterAsset> = {}): RasterAsset {
  return { href: `https://example.org/${name}.tif`, type: TIFF, roles: ["data"], ...extra };
}

function feature(
  id: string,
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

const BLOCK_B = cog("ms_block_b", {
  roles: ["data", "boundary-clip"],
  "ihv:boundary_id": "b",
  "ihv:boundary_name": "Block B",
  "ihv:boundary_type": "vineyard_block",
});

/** One multispectral dataset with a clip view, and two RGB datasets: one offers VARI. */
const DATASETS = buildMapDatasets(
  {
    features: [
      feature(
        "ms",
        { "ihv:modality": "multispectral", title: "Multispectral" },
        { data: cog("ms"), block_b: BLOCK_B },
      ),
      feature("rgb", { title: "RGB orthomosaic" }, { data: cog("rgb_orthomosaic") }),
      feature("plain", { title: "RGB photo" }, { data: cog("plain") }),
    ],
  },
  { version: 2, enabledDatasetIds: ["rgb"], knownDatasetIds: ["ms", "rgb", "plain"] },
);

function byId(datasets: Dataset[], id: string): Dataset {
  const dataset = datasets.find((item) => item.feature.id === id);
  if (!dataset) throw new Error(`no dataset ${id}`);
  return dataset;
}

const MS = byId(DATASETS, "ms");
const RGB = byId(DATASETS, "rgb");
const PLAIN = byId(DATASETS, "plain");

/** Render the list, and return the one update that the next user action sends. */
function renderList(grouping: DatasetGrouping = "none", datasets: Dataset[] = DATASETS) {
  const setDatasets = vi.fn<(update: SetStateAction<Dataset[]>) => void>();
  render(
    <DatasetSelectionList
      datasets={datasets}
      disclosures={{}}
      grouping={grouping}
      setDatasets={setDatasets}
      setDisclosures={() => {}}
      sort="date"
      sortDirection="ascending"
    />,
  );
  return {
    user: userEvent.setup(),
    update(): (current: Dataset[]) => Dataset[] {
      expect(setDatasets).toHaveBeenCalledTimes(1);
      const update = setDatasets.mock.calls[0][0];
      if (typeof update !== "function") throw new Error("expected an update function");
      return update;
    },
  };
}

/** Apply an update, and check that it made a new array and left its input unchanged. */
function apply(update: (current: Dataset[]) => Dataset[], current: Dataset[]): Dataset[] {
  const before = JSON.stringify(current);
  const next = update(current);
  expect(JSON.stringify(current)).toBe(before);
  expect(next).not.toBe(current);
  return next;
}

function checkbox(dataset: Dataset): HTMLElement {
  const element = document.getElementById(`dataset-${dataset.layerId}`);
  if (!element) throw new Error(`no checkbox for ${dataset.layerId}`);
  return element;
}

describe("DatasetSelectionList", () => {
  it("enables one dataset and keeps the other datasets as they are", async () => {
    const { user, update } = renderList();
    await user.click(checkbox(MS));
    const next = apply(update(), DATASETS);
    expect(byId(next, "ms")).toStrictEqual({ ...MS, enabled: true });
    expect(byId(next, "rgb")).toBe(RGB);
    expect(byId(next, "plain")).toBe(PLAIN);
  });

  it("disables an enabled dataset", async () => {
    const { user, update } = renderList();
    await user.click(checkbox(RGB));
    expect(byId(apply(update(), DATASETS), "rgb").enabled).toBe(false);
  });

  it("applies the update to the newest state by layer ID", async () => {
    const { user, update } = renderList();
    await user.click(checkbox(MS));
    const change = update();
    const fresh = DATASETS.map((dataset) => ({ ...dataset, date: "2026-12-21" }));
    expect(apply(change, fresh)).toStrictEqual(
      fresh.map((dataset) =>
        dataset.layerId === MS.layerId ? { ...dataset, enabled: true } : dataset,
      ),
    );
    const twice = [...DATASETS, { ...MS, date: "2026-12-21" }];
    expect(apply(change, twice).filter((dataset) => dataset.enabled)).toHaveLength(3);
    const without = [RGB, PLAIN];
    const kept = apply(change, without);
    expect(kept).toHaveLength(2);
    kept.forEach((dataset, index) => expect(dataset).toBe(without[index]));
  });

  it("shows a mixed group and enables every dataset of the group", async () => {
    const { user, update } = renderList("type");
    const group = screen.getByRole("checkbox", { name: /Toggle RGB imagery/ });
    expect(group.getAttribute("aria-checked")).toBe("mixed");
    expect(screen.getByText("1/2")).toBeTruthy();
    await user.click(group);
    const next = apply(update(), DATASETS);
    expect([byId(next, "rgb").enabled, byId(next, "plain").enabled]).toEqual([true, true]);
    expect(byId(next, "ms")).toBe(MS);
  });

  it("enables every dataset of an unchecked group", async () => {
    const { user, update } = renderList("type");
    const group = screen.getByRole("checkbox", { name: /Toggle Multispectral imagery/ });
    expect(group.getAttribute("aria-checked")).toBe("false");
    await user.click(group);
    expect(byId(apply(update(), DATASETS), "ms").enabled).toBe(true);
  });

  it("disables every dataset of a fully enabled group", async () => {
    const enabled = DATASETS.map((dataset) => ({ ...dataset, enabled: true }));
    const { user, update } = renderList("type", enabled);
    const group = screen.getByRole("checkbox", { name: /Toggle RGB imagery/ });
    expect(group.getAttribute("aria-checked")).toBe("true");
    await user.click(group);
    const next = apply(update(), enabled);
    expect([byId(next, "rgb").enabled, byId(next, "plain").enabled]).toEqual([false, false]);
    expect(byId(next, "ms").enabled).toBe(true);
  });

  it("sets the vegetation index and its tile URL", async () => {
    const { user, update } = renderList();
    await user.selectOptions(
      screen.getByRole("combobox", { name: /^Vegetation index for/ }),
      "ndre",
    );
    const ms = byId(apply(update(), DATASETS), "ms");
    expect(ms.vegetationIndex).toBe("ndre");
    expect(ms.tileUrl).toBe(tileUrl(MS.asset, "multispectral", "ndre"));
    expect(ms.enabled).toBe(MS.enabled);
  });

  it("sets the RGB rendering, its tile URL, and its color scale", async () => {
    const { user, update } = renderList();
    await user.selectOptions(
      screen.getByRole("combobox", { name: /^RGB rendering for/ }),
      "vari",
    );
    const rgb = byId(apply(update(), DATASETS), "rgb");
    expect(rgb.rgbRendering).toBe("vari");
    expect(rgb.tileUrl).toBe(tileUrl(RGB.asset, "rgb", RGB.vegetationIndex, "vari"));
    expect(rgb.usesVegetationScale).toBe(usesVegetationScale(RGB.asset, "rgb", "vari"));
    expect(rgb.usesVegetationScale).toBe(true);
  });

  it("switches to a clip view with its asset and tile URL", async () => {
    const { user, update } = renderList();
    await user.selectOptions(
      screen.getByRole("combobox", { name: /^Boundary view for/ }),
      "clip:block_b",
    );
    const ms = byId(apply(update(), DATASETS), "ms");
    expect(ms.rasterViewId).toBe("clip:block_b");
    expect(ms.asset).toBe(BLOCK_B);
    expect(ms.tileUrl).toBe(
      tileUrl(BLOCK_B, "multispectral", MS.vegetationIndex, MS.rgbRendering),
    );
  });

  it("offers a vegetation index only for multispectral data and VARI only where it applies", () => {
    renderList();
    expect(screen.getAllByRole("combobox", { name: /^Vegetation index for/ })).toHaveLength(1);
    expect(screen.getAllByRole("combobox", { name: /^RGB rendering for/ })).toHaveLength(1);
    expect(screen.getAllByRole("combobox", { name: /^Boundary view for/ })).toHaveLength(1);
  });
});

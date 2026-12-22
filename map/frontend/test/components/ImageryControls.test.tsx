/**
 * Check the imagery menu: its count and status, the source and active-layer links, the bulk
 * selection updates, and the group, sort, and sort direction controls.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { buildMapDatasets } from "@/catalog/mapCatalogRecords";
import { ImageryControls } from "@/components/ImageryControls";
import type { Dataset, DatasetGrouping, DatasetSort, DatasetSortDirection } from "@/types";

import { cog, stacItem } from "../support/stacFixtures";

afterEach(cleanup);

const DATASETS = buildMapDatasets(
  {
    features: [
      stacItem("a", { title: "RGB A" }, { data: cog("a") }),
      stacItem("b", { title: "RGB B" }, { data: cog("b") }),
      stacItem("c", { title: "RGB C" }, { data: cog("c") }),
    ],
  },
  { version: 2, enabledDatasetIds: ["b"], knownDatasetIds: ["a", "b", "c"] },
);

type Setter<T> = (update: SetStateAction<T>) => void;

function renderControls(
  datasets: Dataset[] = DATASETS,
  sortDirection: DatasetSortDirection = "ascending",
) {
  const props = {
    onShowActiveLayers: vi.fn(),
    setDatasets: vi.fn<Setter<Dataset[]>>(),
    setGrouping: vi.fn<Setter<DatasetGrouping>>(),
    setSort: vi.fn<Setter<DatasetSort>>(),
    setSortDirection: vi.fn<Setter<DatasetSortDirection>>(),
  };
  render(
    <ImageryControls
      datasets={datasets}
      disclosures={{ "panel:imagery": true }}
      grouping="type"
      setDisclosures={() => {}}
      sort="date"
      sortDirection={sortDirection}
      status={{ message: "3 imagery layers loaded", state: "ready" }}
      {...props}
    />,
  );
  return { props, user: userEvent.setup() };
}

/** Return the one update function that a setter received. */
function onlyUpdate<T>(setter: { mock: { calls: [SetStateAction<T>][] } }): (current: T) => T {
  expect(setter.mock.calls).toHaveLength(1);
  const update = setter.mock.calls[0][0];
  if (typeof update !== "function") throw new Error("expected an update function");
  return update as (current: T) => T;
}

function enabledIds(datasets: Dataset[]): (string | number | undefined)[] {
  return datasets.filter(({ enabled }) => enabled).map(({ feature }) => feature.id);
}

describe("ImageryControls", () => {
  it("names the menu Imagery and lists each layer, with no layer stack", () => {
    renderControls();
    const trigger = screen.getByRole("button", { name: /^Imagery/ });
    expect(trigger.querySelector(".accordion-title")?.textContent).toBe("Imagery");
    for (const dataset of DATASETS) {
      expect(document.getElementById(`dataset-${dataset.layerId}`)).toBeTruthy();
    }
    expect(document.querySelector(".dataset-draw-order")).toBeNull();
  });

  it("uses the shared selection actions as its only button group", () => {
    renderControls();
    expect(
      screen.getAllByRole("group").map((group) => group.getAttribute("aria-label")),
    ).toEqual(["Imagery selection actions"]);
  });

  it("counts the selected layers and shows the catalog status", () => {
    renderControls();
    const count = screen.getByTitle("1 selected of 3 available imagery layers");
    expect(count.textContent).toBe("1/3");
    const status = screen.getByRole("status");
    expect(status.textContent).toBe("3 imagery layers loaded");
    expect(status.dataset.state).toBe("ready");
  });

  it("opens the source list in a new tab without an opener", () => {
    renderControls();
    const link = screen.getByRole("link", { name: "Sources" });
    expect(link.getAttribute("href")).toBe("/sources/");
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  });

  it("asks to show the active layers", async () => {
    const { props, user } = renderControls();
    await user.click(screen.getByRole("button", { name: "Show active layers" }));
    expect(props.onShowActiveLayers).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["All", ["a", "b", "c"]],
    ["None", []],
    ["Invert", ["a", "c"]],
  ])("selects %s of the newest layers", async (label, expected) => {
    const { props, user } = renderControls();
    const group = screen.getByRole("group", { name: "Imagery selection actions" });
    await user.click(within(group).getByRole("button", { name: label }));
    const update = onlyUpdate(props.setDatasets);
    const before = JSON.stringify(DATASETS);
    expect(enabledIds(update(DATASETS))).toEqual(expected);
    expect(JSON.stringify(DATASETS)).toBe(before);
  });

  it("offers each grouping and sends the chosen one", async () => {
    const { props, user } = renderControls();
    const select = screen.getByRole("combobox", { name: "Group imagery layers" });
    expect([...select.querySelectorAll("option")].map((option) => option.value)).toEqual([
      "none",
      "type",
      "block",
      "date",
    ]);
    expect((select as HTMLSelectElement).value).toBe("type");
    await user.selectOptions(select, "block");
    expect(props.setGrouping.mock.calls).toEqual([["block"]]);
  });

  it("offers each sort key and sends the chosen one", async () => {
    const { props, user } = renderControls();
    const select = screen.getByRole("combobox", { name: "Sort imagery layers" });
    expect([...select.querySelectorAll("option")].map((option) => option.value)).toEqual([
      "type",
      "block",
      "date",
    ]);
    expect((select as HTMLSelectElement).value).toBe("date");
    await user.selectOptions(select, "type");
    expect(props.setSort.mock.calls).toEqual([["type"]]);
  });

  it.each([
    ["ascending", "descending", "false", "↑"],
    ["descending", "ascending", "true", "↓"],
  ] as const)("reverses the %s sort order", async (current, next, pressed, arrow) => {
    const { props, user } = renderControls(DATASETS, current);
    const button = screen.getByRole("button", { name: `Use ${next} imagery sort order` });
    expect(button.getAttribute("aria-pressed")).toBe(pressed);
    expect(button.dataset.sortDirection).toBe(current);
    expect(button.querySelector('[aria-hidden="true"]')?.textContent).toBe(arrow);
    await user.click(button);
    expect(onlyUpdate(props.setSortDirection)(current)).toBe(next);
  });

  it("explains an empty catalog", () => {
    renderControls([]);
    expect(
      screen.getByText("No browser-loadable raster assets are registered yet."),
    ).toBeTruthy();
    expect(screen.getByTitle("0 selected of 0 available imagery layers").textContent).toBe(
      "0/0",
    );
  });
});

/**
 * Check the active layer stack: the reference rows, the enabled layers in draw order with their
 * rendering labels, the visibility and opacity controls, and the drag-and-drop reorder.
 *
 * @vitest-environment jsdom
 */

import {
  cleanup,
  createEvent,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { buildMapDatasets } from "@/catalog/mapCatalogRecords";
import { ActiveLayerStack } from "@/components/ActiveLayerStack";
import { TooltipProvider } from "@/components/ui/tooltip";
import { formatCaptureTimestamp, formatDatasetName } from "@/mapDatasetMetadata";
import { reorderedDatasetItems } from "@/mapDatasetOrdering";
import type { Dataset } from "@/types";

import { blockClip, cog, stacItem } from "../support/stacFixtures";

afterEach(cleanup);

/** Four datasets in a saved draw order: three enabled, one disabled between them. */
const DATASETS = buildMapDatasets(
  {
    features: [
      stacItem(
        "ms",
        { "ihv:modality": "multispectral", title: "Multispectral" },
        { data: cog("ms"), block_b: blockClip("ms_block_b", "Block B", "b") },
      ),
      stacItem("rgb", { title: "RGB orthomosaic" }, { data: cog("rgb_orthomosaic") }),
      stacItem("plain", { title: "RGB photo" }, { data: cog("plain") }),
      stacItem("off", { title: "RGB off" }, { data: cog("off") }),
    ],
  },
  {
    version: 2,
    enabledDatasetIds: ["ms", "rgb", "plain"],
    knownDatasetIds: ["ms", "rgb", "plain", "off"],
    orderedDatasetIds: ["plain", "off", "ms", "rgb"],
    rasterViewByDatasetId: { ms: "clip:block_b" },
    rgbRenderingByDatasetId: { rgb: "vari" },
    vegetationIndexByDatasetId: { ms: "ndre" },
  },
);

function byId(id: string): Dataset {
  const dataset = DATASETS.find((item) => item.feature.id === id);
  if (!dataset) throw new Error(`no dataset ${id}`);
  return dataset;
}

const HIDDEN = new Set(["boundaries", byId("rgb").layerId]);

function renderStack() {
  const props = {
    onBulkVisibility: vi.fn<(operation: "all" | "none" | "invert") => void>(),
    onOpacityChange: vi.fn<(id: string, value: number) => void>(),
    onVisibilityChange: vi.fn<(id: string, visible: boolean) => void>(),
    setDatasets: vi.fn<(update: SetStateAction<Dataset[]>) => void>(),
  };
  render(
    <TooltipProvider>
      <ActiveLayerStack
        datasets={DATASETS}
        isVisible={(id) => !HIDDEN.has(id)}
        opacity={(id) => (id === "sensors" ? 40 : 100)}
        {...props}
      />
    </TooltipProvider>,
  );
  return { props, user: userEvent.setup() };
}

function cards(): HTMLElement[] {
  return [...document.querySelectorAll<HTMLElement>(".dataset-order-card")];
}

function card(dataset: Dataset): HTMLElement {
  const found = cards().find((item) =>
    item.textContent?.includes(formatDatasetName(dataset.feature)),
  );
  if (!found) throw new Error(`no card for ${dataset.layerId}`);
  return found;
}

/** Send one drop at a height in a 40-pixel card, with or without a drag start before it. */
function drop(target: HTMLElement, clientY: number, draggedLayerId: string) {
  vi.spyOn(target, "getBoundingClientRect").mockReturnValue({ top: 0, height: 40 } as DOMRect);
  const event = createEvent.drop(target, {
    dataTransfer: { getData: () => draggedLayerId, setData: () => {} },
  });
  Object.defineProperty(event, "clientY", { value: clientY });
  fireEvent(target, event);
}

describe("ActiveLayerStack", () => {
  it("lists the reference layers, then the enabled datasets in draw order", () => {
    renderStack();
    expect(cards().map((item) => item.querySelector(".dataset-name")?.textContent)).toEqual([
      "Scout",
      "Boundaries",
      "Sensors",
      ...["plain", "ms", "rgb"].map((id) => formatDatasetName(byId(id).feature)),
    ]);
    expect(cards().map((item) => item.draggable)).toEqual([
      false,
      false,
      false,
      true,
      true,
      true,
    ]);
  });

  it("labels each dataset with its index, VARI, or kind, and its capture time", () => {
    renderStack();
    const meta = (id: string) =>
      [...card(byId(id)).querySelectorAll(".dataset-meta")].map((item) => item.textContent);
    const time = formatCaptureTimestamp(byId("ms").feature);
    const view = byId("ms").rasterViews.find(({ id }) => id === "clip:block_b")?.label;
    expect(view).toBeTruthy();
    expect(meta("ms")).toEqual([view, `NDRE · ${time}`]);
    expect(meta("rgb")).toEqual([`VARI · ${time}`]);
    expect(meta("plain")).toEqual([`RGB · ${time}`]);
  });

  it.each([
    ["All", "all"],
    ["None", "none"],
    ["Invert", "invert"],
  ] as const)("sends the %s visibility action", async (label, operation) => {
    const { props, user } = renderStack();
    const bulk = document.querySelector<HTMLElement>(
      '[aria-label="Layer visibility actions"]',
    );
    if (!bulk) throw new Error("no bulk actions");
    await user.click(within(bulk).getByRole("button", { name: label }));
    expect(props.onBulkVisibility.mock.calls).toEqual([[operation]]);
  });

  it("shows each layer's visibility and sends the opposite", async () => {
    const { props, user } = renderStack();
    const show = screen.getByRole("button", { name: "Show boundaries layer" });
    const hide = screen.getByRole("button", { name: "Hide scout layer" });
    expect(show.getAttribute("aria-pressed")).toBe("false");
    expect(hide.getAttribute("aria-pressed")).toBe("true");
    expect(
      screen.getByRole("button", { name: `Show ${byId("rgb").layerId} layer` }),
    ).toBeTruthy();
    await user.click(show);
    await user.click(hide);
    expect(props.onVisibilityChange.mock.calls).toEqual([
      ["boundaries", true],
      ["scout", false],
    ]);
  });

  it("offers opacity in steps of 10 percent and sends the number", async () => {
    const { props, user } = renderStack();
    const select = screen.getByRole<HTMLSelectElement>("combobox", {
      name: "sensors opacity",
    });
    expect([...select.options].map((option) => option.value)).toEqual([
      "100",
      "90",
      "80",
      "70",
      "60",
      "50",
      "40",
      "30",
      "20",
      "10",
    ]);
    expect(select.value).toBe("40");
    await user.selectOptions(select, "70");
    expect(props.onOpacityChange.mock.calls).toEqual([["sensors", 70]]);
  });

  it.each([
    ["below the middle of", 30, true],
    ["above the middle of", 10, false],
  ])("moves a dragged layer %s a target to that side", (_, clientY, placeAfter) => {
    const { props } = renderStack();
    const [plain, rgb] = [byId("plain"), byId("rgb")];
    fireEvent.dragStart(card(plain), { dataTransfer: { setData: () => {} } });
    drop(card(rgb), clientY, "");
    expect(props.setDatasets.mock.calls).toEqual([
      [reorderedDatasetItems(DATASETS, plain.layerId, rgb.layerId, placeAfter)],
    ]);
  });

  it("reads the dragged layer from the drop data when the drag began elsewhere", () => {
    const { props } = renderStack();
    drop(card(byId("ms")), 30, byId("rgb").layerId);
    expect(props.setDatasets.mock.calls).toEqual([
      [reorderedDatasetItems(DATASETS, byId("rgb").layerId, byId("ms").layerId, true)],
    ]);
  });

  it("sends no update when a layer drops on itself", () => {
    const { props } = renderStack();
    fireEvent.dragStart(card(byId("ms")), { dataTransfer: { setData: () => {} } });
    drop(card(byId("ms")), 30, "");
    expect(props.setDatasets).not.toHaveBeenCalled();
  });

  it("marks the drop target while a layer is over it", () => {
    renderStack();
    const target = card(byId("rgb"));
    fireEvent.dragOver(target);
    expect(target.classList.contains("is-drop-target")).toBe(true);
    fireEvent.dragLeave(target);
    expect(target.classList.contains("is-drop-target")).toBe(false);
  });
});

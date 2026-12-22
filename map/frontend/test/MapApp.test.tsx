/**
 * Check how MapApp connects its state and map hooks to its controls, with each hook and child
 * replaced by a recording fake: the menus and their props, the map hook arguments, the active
 * layer card and layer visibility, the basemap menu, the timeline, the sensor history dialog
 * and its shared settings, and the vegetation guide.
 *
 * @vitest-environment jsdom
 */

import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode, SetStateAction } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import MapApp from "@/MapApp";
import type { Dataset, Sensor } from "@/types";

type Props = Record<string, any>;

const fake = vi.hoisted(() => {
  const props: Record<string, Props> = {};
  const hooks: Record<string, unknown[]> = {};
  /** A child that records its props and shows the content that MapApp passes into it. */
  const child = (name: string) => (p: Props) => {
    props[name] = p;
    return (
      <div data-testid={name}>
        {p.title as ReactNode}
        {p.action as ReactNode}
        {p.overlayControls as ReactNode}
        {p.children as ReactNode}
      </div>
    );
  };
  /** A hook that records its arguments and returns the given value. */
  const hook =
    (name: string, value: () => unknown = () => undefined) =>
    (...args: unknown[]) => {
      hooks[name] = args;
      return value();
    };
  return {
    appState: undefined as unknown as Props,
    child,
    hook,
    hooks,
    layerDisplay: undefined as unknown as Props,
    mapRef: { current: null },
    overlayState: undefined as unknown as Props,
    props,
  };
});

vi.mock("@/hooks/useMapAppState", () => ({
  useMapAppState: fake.hook("appState", () => fake.appState),
}));
vi.mock("@/hooks/useActiveLayerDisplay", () => ({
  useActiveLayerDisplay: fake.hook("layerDisplay", () => fake.layerDisplay),
}));
vi.mock("@/hooks/useMapRuntime", () => ({
  useMapRuntime: fake.hook("runtime", () => ({
    mapReady: true,
    mapRef: fake.mapRef,
    styleRevision: 4,
  })),
}));
vi.mock("@/hooks/useMapCatalogLayerSync", () => ({
  useMapCatalogLayerSync: fake.hook("catalogSync"),
}));
vi.mock("@/hooks/useMapReferenceLayerSync", () => ({
  useMapReferenceLayerSync: fake.hook("referenceSync"),
}));
vi.mock("@/hooks/useInitialMapFit", () => ({ useInitialMapFit: fake.hook("initialFit") }));
vi.mock("@/hooks/useSensorHistoryMapClicks", () => ({
  useSensorHistoryMapClicks: fake.hook("mapClicks"),
}));
vi.mock("@/hooks/useMapVegetationScaleControl", () => ({
  useMapVegetationScaleControl: fake.hook("vegetationScale"),
}));
vi.mock("@/hooks/useSensorOverlay", () => ({
  useSensorOverlay: fake.hook("sensorOverlay", () => fake.overlayState),
}));
vi.mock("@/components/ActiveLayerStack", () => ({
  ActiveLayerStack: fake.child("ActiveLayerStack"),
}));
vi.mock("@/components/BoundaryControls", () => ({
  BoundaryControls: fake.child("BoundaryControls"),
}));
vi.mock("@/components/ImageryControls", () => ({
  ImageryControls: fake.child("ImageryControls"),
}));
vi.mock("@/components/MapOverlayCard", () => ({
  MapOverlayCard: fake.child("MapOverlayCard"),
}));
vi.mock("@/components/ScoutPublicMapControls", () => ({
  ScoutPublicMapControls: fake.child("ScoutPublicMapControls"),
}));
vi.mock("@/components/SensorControls", () => ({
  SensorControls: fake.child("SensorControls"),
}));
vi.mock("@/components/SensorOverlayControls", () => ({
  SensorOverlayControls: fake.child("SensorOverlayControls"),
}));
vi.mock("@/components/SplatControls", () => ({ SplatControls: fake.child("SplatControls") }));
vi.mock("@/components/TimelineControl", () => ({
  TimelineControl: fake.child("TimelineControl"),
}));
vi.mock("@/components/VegetationIndexHelpDialog", () => ({
  VegetationIndexHelpDialog: fake.child("VegetationIndexHelpDialog"),
}));
vi.mock("@/components/SensorHistoryDialog", () => ({
  default: fake.child("SensorHistoryDialog"),
}));

const DATASETS = [
  { enabled: true, layerId: "layer-a" },
  { enabled: false, layerId: "layer-b" },
  { enabled: true, layerId: "layer-c" },
] as Dataset[];
const SENSORS = [
  { enabled: true, feature: { type: "Feature", id: "s1", geometry: null, properties: {} } },
] as Sensor[];
const WINDOW = {
  start: Date.parse("2026-12-01T00:00:00Z"),
  stop: Date.parse("2026-12-02T00:00:00Z"),
};

beforeEach(() => {
  for (const key of Object.keys(fake.props)) delete fake.props[key];
  for (const key of Object.keys(fake.hooks)) delete fake.hooks[key];
  const expanded: Record<string, boolean> = {};
  fake.appState = {
    catalog: {
      boundaries: ["boundary"],
      datasets: DATASETS,
      datasetsLoaded: true,
      sensors: SENSORS,
      setBoundaries: vi.fn(),
      setDatasets: vi.fn(),
      setSensors: vi.fn(),
      status: "3 imagery layers",
    },
    controls: {
      basemap: "street",
      disclosures: { "panel:imagery": true },
      imageryGrouping: "block",
      imagerySort: "date",
      imagerySortDirection: "descending",
      overlayCardPositions: { activeLayers: { x: 40, y: 50 } },
      overlayExpanded: (key: string, fallback = false) => expanded[key] ?? fallback,
      sensorGrouping: "type",
      sensorsVisible: true,
      setBasemap: vi.fn(),
      setDisclosures: vi.fn(),
      setImageryGrouping: vi.fn(),
      setImagerySort: vi.fn(),
      setImagerySortDirection: vi.fn(),
      setOverlayCardPosition: vi.fn(),
      setOverlayExpanded: vi.fn(),
      setSensorGrouping: vi.fn(),
      setSensorsVisible: vi.fn(),
    },
    expanded,
    initialViewport: { center: [-122.75, 38.5], zoom: 15 },
    setViewport: vi.fn(),
    showVegetationLegend: true,
    timeline: { dates: [], selectedDate: null, setSelectedDate: vi.fn() },
    viewport: { center: [-122.7, 38.4], zoom: 16 },
  };
  fake.layerDisplay = {
    isVisible: vi.fn((id: string) => id !== "boundaries"),
    opacity: vi.fn((id: string) => (id === "scout" ? 80 : 100)),
    setManyVisible: vi.fn(),
    setOpacity: vi.fn(),
    setVisibility: vi.fn(),
  };
  fake.overlayState = {
    blocks: null,
    error: "",
    loading: false,
    overlay: null,
    reload: vi.fn(),
  };
});

afterEach(cleanup);

function renderApp() {
  const view = render(<MapApp />);
  return { user: userEvent.setup(), view };
}

const controls = () => fake.appState.controls;
const catalog = () => fake.appState.catalog;

describe("MapApp", () => {
  it("shows the brand, the Scout workspace link, and the layer menus in order", () => {
    renderApp();
    expect(screen.getByRole("img", { name: "CENIC and Iron Horse Vineyards" })).toBeTruthy();
    const nav = screen.getByRole("navigation", { name: "Map layer controls" });
    expect(
      within(nav).getByRole("link", { name: "Open Scout workspace" }).getAttribute("href"),
    ).toBe("/field-capture");
    expect(
      [...nav.querySelectorAll("[data-testid]")].map((item) =>
        item.getAttribute("data-testid"),
      ),
    ).toEqual([
      "ScoutPublicMapControls",
      "ImageryControls",
      "BoundaryControls",
      "SplatControls",
      "SensorControls",
      "SensorOverlayControls",
    ]);
  });

  it("starts the map with the saved basemap and viewport, and stores each new viewport", () => {
    renderApp();
    const [options] = fake.hooks.runtime as [Props];
    expect(options.basemap).toBe("street");
    expect(options.initialViewport).toBe(fake.appState.initialViewport);
    expect(options.onViewportChange).toBe(fake.appState.setViewport);
    expect(options.mapElement.current).toBe(document.querySelector(".map"));
  });

  it("gives each map hook the catalog, map, and layer display state", () => {
    renderApp();
    const [catalogSync] = fake.hooks.catalogSync as [Props];
    expect(catalogSync).toMatchObject({
      datasets: DATASETS,
      isVisible: fake.layerDisplay.isVisible,
      mapReady: true,
      mapRef: fake.mapRef,
      opacity: fake.layerDisplay.opacity,
      selectedDate: null,
      styleRevision: 4,
    });
    const [reference] = fake.hooks.referenceSync as [Props];
    expect(reference).toMatchObject({
      boundaries: ["boundary"],
      boundariesVisible: false,
      boundaryOpacity: 100,
      sensorOverlay: null,
      sensorOverlayBlocks: null,
      sensors: SENSORS,
      sensorsVisible: true,
      viewport: fake.appState.viewport,
    });
    expect(reference.chartedDevices.size).toBe(0);
    expect(fake.hooks.initialFit).toEqual([
      {
        boundaries: ["boundary"],
        datasets: DATASETS,
        datasetsLoaded: true,
        mapReady: true,
        mapRef: fake.mapRef,
      },
    ]);
    expect(fake.hooks.sensorOverlay).toEqual([null, SENSORS]);
    expect((fake.hooks.mapClicks as [Props])[0].blocksShaded).toBe(false);
  });

  it("shades sensor blocks for map clicks only while the overlay has blocks", () => {
    fake.overlayState.blocks = new Map();
    renderApp();
    expect((fake.hooks.mapClicks as [Props])[0].blocksShaded).toBe(true);
  });

  it("gives the menus the catalog and control state, and the Scout layer its display", () => {
    renderApp();
    expect(fake.props.ImageryControls).toMatchObject({
      datasets: DATASETS,
      grouping: "block",
      sort: "date",
      sortDirection: "descending",
      status: "3 imagery layers",
    });
    expect(fake.props.BoundaryControls).toMatchObject({
      boundaries: ["boundary"],
      setBoundaries: catalog().setBoundaries,
    });
    expect(fake.props.SensorControls).toMatchObject({
      grouping: "type",
      hasChartedDevices: false,
      sensors: SENSORS,
      sensorsVisible: true,
    });
    const scout = fake.props.ScoutPublicMapControls;
    expect(scout).toMatchObject({
      mapReady: true,
      opacity: 80,
      styleRevision: 4,
      visible: true,
    });
    scout.setVisible(false);
    expect(fake.layerDisplay.setVisibility).toHaveBeenCalledWith("scout", false);
  });

  it("opens the active layers card at its default place from the imagery menu", () => {
    renderApp();
    act(() => fake.props.ImageryControls.onShowActiveLayers());
    expect(controls().setOverlayExpanded.mock.calls).toEqual([
      ["overlay:active-layers-visible", true],
      ["overlay:active-layers", true],
    ]);
    expect(controls().setOverlayCardPosition.mock.calls).toEqual([
      ["activeLayers", { x: 12, y: 12 }],
    ]);
  });

  it("shows the active layers card unless it is hidden, and hides or folds it", async () => {
    const { user } = renderApp();
    const card = fake.props.MapOverlayCard;
    expect(card).toMatchObject({
      ariaLabel: "Active layers draw order",
      cardId: "activeLayers",
      expanded: false,
      position: { x: 40, y: 50 },
    });
    expect(screen.getByRole("heading", { name: "Active Layers" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Hide active layers" }));
    card.onExpandedChange(true);
    expect(controls().setOverlayExpanded.mock.calls).toEqual([
      ["overlay:active-layers-visible", false],
      ["overlay:active-layers", true],
    ]);
    cleanup();
    fake.appState.expanded["overlay:active-layers-visible"] = false;
    renderApp();
    expect(screen.queryByTestId("MapOverlayCard")).toBeNull();
  });

  it("routes the sensor layer to the sensor switch and other layers to the layer display", () => {
    fake.layerDisplay.isVisible.mockImplementation((id: string) => id === "layer-a");
    renderApp();
    const stack = fake.props.ActiveLayerStack;
    expect(stack.isVisible("sensors")).toBe(true);
    expect(stack.isVisible("layer-a")).toBe(true);
    expect(stack.isVisible("boundaries")).toBe(false);
    stack.onVisibilityChange("sensors", false);
    stack.onVisibilityChange("layer-a", false);
    expect(controls().setSensorsVisible.mock.calls).toEqual([[false]]);
    expect(fake.layerDisplay.setVisibility.mock.calls).toEqual([["layer-a", false]]);
    expect(stack.onOpacityChange).toBe(fake.layerDisplay.setOpacity);
  });

  it.each([
    ["all", false, true],
    ["none", true, false],
    ["invert", true, false],
    ["invert", false, true],
  ] as const)(
    "changes every active layer for %s, with the sensors from %s",
    (operation, before, after) => {
      renderApp();
      fake.props.ActiveLayerStack.onBulkVisibility(operation);
      expect(fake.layerDisplay.setManyVisible.mock.calls).toEqual([
        [["scout", "boundaries", "layer-a", "layer-c"], operation],
      ]);
      const [[update]] = controls().setSensorsVisible.mock.calls as [
        [SetStateAction<boolean>],
      ];
      if (typeof update !== "function") throw new Error("expected an update function");
      expect(update(before)).toBe(after);
    },
  );

  it("chooses a basemap from its menu, and closes the menu after a choice or a second toggle", async () => {
    const { user } = renderApp();
    const toggle = screen.getByRole("button", { name: "Choose basemap" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("group", { name: "Basemap options" })).toBeNull();
    await user.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const menu = screen.getByRole("group", { name: "Basemap options" });
    expect(
      within(menu)
        .getAllByRole("button")
        .map((button) => [button.textContent, button.getAttribute("aria-pressed")]),
    ).toEqual([
      ["Street", "true"],
      ["Topo", "false"],
      ["Satellite", "false"],
    ]);
    await user.click(within(menu).getByRole("button", { name: "Topo" }));
    expect(controls().setBasemap.mock.calls).toEqual([["topo"]]);
    expect(screen.queryByRole("group", { name: "Basemap options" })).toBeNull();
    await user.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    await user.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("group", { name: "Basemap options" })).toBeNull();
  });

  it("shows the timeline only when there are capture dates", () => {
    renderApp();
    expect(screen.queryByTestId("TimelineControl")).toBeNull();
    cleanup();
    fake.appState.timeline = {
      dates: ["2026-07-24"],
      selectedDate: "2026-07-24",
      setSelectedDate: vi.fn(),
    };
    renderApp();
    expect(fake.props.TimelineControl).toEqual({
      dates: ["2026-07-24"],
      selectedDate: "2026-07-24",
      setSelectedDate: fake.appState.timeline.setSelectedDate,
    });
  });

  it("opens the sensor history from the menu or a map click, and closes it", async () => {
    renderApp();
    expect(screen.queryByTestId("SensorHistoryDialog")).toBeNull();
    act(() => fake.props.SensorControls.onOpenHistory({ title: "Gate", devices: ["D3"] }));
    expect(screen.getByRole("status").textContent).toBe("Opening sensor history…");
    await screen.findByTestId("SensorHistoryDialog");
    expect(fake.props.SensorHistoryDialog.focus).toEqual({ title: "Gate", devices: ["D3"] });
    act(() => fake.props.SensorHistoryDialog.onClose());
    expect(screen.queryByTestId("SensorHistoryDialog")).toBeNull();

    act(() => (fake.hooks.mapClicks as [Props])[0].onOpen(null));
    await screen.findByTestId("SensorHistoryDialog");
    expect(fake.props.SensorHistoryDialog.focus).toBeNull();
  });

  it("colors the map by a chart load, and passes the overlay to the history dialog", async () => {
    renderApp();
    act(() =>
      fake.props.SensorOverlayControls.setSelection({
        measurement: "matric_potential_kpa",
        statistic: "latest",
        window: null,
      }),
    );
    act(() => fake.props.SensorControls.onOpenHistory(null));
    await screen.findByTestId("SensorHistoryDialog");
    act(() =>
      fake.props.SensorHistoryDialog.onShare({
        measurement: "atmos_air_temperature_c",
        statistic: "max",
        window: WINDOW,
      }),
    );
    const selection = {
      measurement: "atmos_air_temperature_c",
      statistic: "latest",
      window: WINDOW,
    };
    expect(fake.hooks.sensorOverlay).toEqual([selection, SENSORS]);
    expect(fake.props.SensorOverlayControls.selection).toEqual(selection);
    expect(fake.props.SensorHistoryDialog.overlaySelection).toEqual(selection);
    expect(fake.props.SensorHistoryDialog.overlay).toBeNull();
  });

  it("rings the charted devices on the map until the menu clears them", async () => {
    renderApp();
    act(() => fake.props.SensorControls.onOpenHistory(null));
    await screen.findByTestId("SensorHistoryDialog");
    act(() => fake.props.SensorHistoryDialog.onChartDevices(new Map([["D1", "#d62728"]])));
    expect(fake.props.SensorControls.hasChartedDevices).toBe(true);
    expect([...(fake.hooks.referenceSync as [Props])[0].chartedDevices]).toEqual([
      ["D1", "#d62728"],
    ]);
    act(() => fake.props.SensorControls.onClearChartedDevices());
    expect(fake.props.SensorControls.hasChartedDevices).toBe(false);
    expect((fake.hooks.referenceSync as [Props])[0].chartedDevices.size).toBe(0);
  });

  it("opens the vegetation guide from the map scale control, and closes it", () => {
    renderApp();
    const scale = () => (fake.hooks.vegetationScale as [Props])[0];
    expect(scale()).toMatchObject({
      helpOpen: false,
      mapReady: true,
      mapRef: fake.mapRef,
      visible: true,
    });
    expect(fake.props.VegetationIndexHelpDialog.open).toBe(false);
    act(() => scale().onOpenHelp());
    expect(fake.props.VegetationIndexHelpDialog.open).toBe(true);
    expect(scale().helpOpen).toBe(true);
    act(() => fake.props.VegetationIndexHelpDialog.onOpenChange(false));
    expect(fake.props.VegetationIndexHelpDialog.open).toBe(false);
  });
});

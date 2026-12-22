/**
 * Check the GPS coordinate picker with MapLibre replaced by recording fakes: where the map and
 * marker start, how a click or drag sets the position, how a lock stops both, how new form
 * values move the marker, and which reference layers load.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GpsCoordinatePicker } from "@/components/GpsCoordinatePicker";
import { basemapStyle, DEFAULT_CENTER, DEFAULT_ZOOM } from "@/mapBasemap";

type LngLat = { lat: number; lng: number };
type Handler = (event: { lngLat: LngLat }) => void;

const fake = vi.hoisted(() => {
  class FakeMap {
    calls: [string, ...unknown[]][] = [];
    handlers = new Map<string, Handler>();
    constructor(public options: Record<string, unknown>) {
      fake.maps.push(this);
    }
    on(name: string, handler: Handler) {
      this.handlers.set(name, handler);
      return this;
    }
    addControl(...args: unknown[]) {
      this.calls.push(["addControl", ...args]);
    }
    addSource(...args: unknown[]) {
      this.calls.push(["addSource", ...args]);
    }
    addLayer(...args: unknown[]) {
      this.calls.push(["addLayer", ...args]);
    }
    easeTo(...args: unknown[]) {
      this.calls.push(["easeTo", ...args]);
    }
    remove() {
      this.calls.push(["remove"]);
    }
  }
  class FakeMarker {
    draggable: boolean;
    handlers = new Map<string, () => void>();
    position: LngLat | [number, number] | null = null;
    constructor(options: { draggable: boolean }) {
      this.draggable = options.draggable;
      fake.markers.push(this);
    }
    setLngLat(position: LngLat | [number, number]) {
      this.position = position;
      return this;
    }
    getLngLat(): LngLat {
      const position = this.position;
      return Array.isArray(position) ? { lng: position[0], lat: position[1] } : position!;
    }
    addTo() {
      return this;
    }
    on(name: string, handler: () => void) {
      this.handlers.set(name, handler);
      return this;
    }
    setDraggable(value: boolean) {
      this.draggable = value;
    }
  }
  class FakeNavigationControl {}
  return {
    FakeMap,
    FakeMarker,
    FakeNavigationControl,
    maps: [] as FakeMap[],
    markers: [] as FakeMarker[],
  };
});

vi.mock("maplibre-gl", () => ({
  Map: fake.FakeMap,
  Marker: fake.FakeMarker,
  NavigationControl: fake.FakeNavigationControl,
}));

afterEach(() => {
  cleanup();
  fake.maps.length = 0;
  fake.markers.length = 0;
});

function renderPicker(latitude = "38.15", longitude = "-122.25", disabled = false) {
  const onPositionChange =
    vi.fn<(position: { latitude: number; longitude: number }) => void>();
  const view = render(
    <GpsCoordinatePicker
      disabled={disabled}
      latitude={latitude}
      longitude={longitude}
      onPositionChange={onPositionChange}
    />,
  );
  const [map] = fake.maps;
  const [marker] = fake.markers;
  return {
    map,
    marker,
    onPositionChange,
    rerender: (next: { latitude?: string; longitude?: string; disabled?: boolean }) =>
      view.rerender(
        <GpsCoordinatePicker
          disabled={next.disabled ?? disabled}
          latitude={next.latitude ?? latitude}
          longitude={next.longitude ?? longitude}
          onPositionChange={onPositionChange}
        />,
      ),
    unmount: view.unmount,
  };
}

function click(map: InstanceType<typeof fake.FakeMap>, lng: number, lat: number) {
  map.handlers.get("click")?.({ lngLat: { lat, lng } });
}

describe("GpsCoordinatePicker", () => {
  it("opens a street map and a draggable marker at the form coordinates", () => {
    const { map, marker } = renderPicker();
    expect(map.options).toMatchObject({
      attributionControl: false,
      center: [-122.25, 38.15],
      container: screen.getByLabelText("Draggable note location map"),
      style: basemapStyle("street"),
      zoom: Math.max(DEFAULT_ZOOM, 15),
    });
    expect(marker.position).toEqual([-122.25, 38.15]);
    expect(marker.draggable).toBe(true);
  });

  it.each([
    ["empty", "", ""],
    ["blank", " ", "-122.25"],
    ["not a number", "north", "-122.25"],
    ["out of range", "95", "-122.25"],
  ])("starts at the default center when the coordinates are %s", (_, latitude, longitude) => {
    const { map } = renderPicker(latitude, longitude);
    expect(map.options.center).toEqual(DEFAULT_CENTER);
  });

  it("moves the marker to a clicked point and sends that position", () => {
    const { map, marker, onPositionChange } = renderPicker();
    click(map, -122.3, 38.2);
    expect(marker.position).toEqual({ lat: 38.2, lng: -122.3 });
    expect(onPositionChange.mock.calls).toEqual([[{ latitude: 38.2, longitude: -122.3 }]]);
  });

  it("sends the position where the marker is dropped", () => {
    const { marker, onPositionChange } = renderPicker();
    marker.setLngLat({ lat: 38.4, lng: -122.4 });
    marker.handlers.get("dragend")?.();
    expect(onPositionChange.mock.calls).toEqual([[{ latitude: 38.4, longitude: -122.4 }]]);
  });

  it("ignores clicks and drops while Scout mode holds the location", () => {
    const { map, marker, onPositionChange } = renderPicker("38.15", "-122.25", true);
    expect(marker.draggable).toBe(false);
    click(map, -122.3, 38.2);
    marker.handlers.get("dragend")?.();
    expect(onPositionChange).not.toHaveBeenCalled();
    expect(marker.position).toEqual([-122.25, 38.15]);
  });

  it("follows the lock as it changes", () => {
    const { marker, rerender } = renderPicker();
    rerender({ disabled: true });
    expect(marker.draggable).toBe(false);
    rerender({ disabled: false });
    expect(marker.draggable).toBe(true);
  });

  it("keeps the marker in place when a field is cleared", () => {
    const { marker, rerender } = renderPicker();
    rerender({ latitude: "" });
    expect(marker.position).toEqual([-122.25, 38.15]);
  });

  it("moves the marker and map to new valid form values only", () => {
    const { map, marker, rerender } = renderPicker();
    const eased = () =>
      map.calls.filter(([name]) => name === "easeTo").map(([, args]) => args);
    expect(eased()).toEqual([{ center: [-122.25, 38.15], duration: 250 }]);
    rerender({ latitude: "38.3", longitude: "-122.1" });
    expect(marker.position).toEqual([-122.1, 38.3]);
    rerender({ latitude: "abc" });
    expect(marker.position).toEqual([-122.1, 38.3]);
    expect(eased()).toEqual([
      { center: [-122.25, 38.15], duration: 250 },
      { center: [-122.1, 38.3], duration: 250 },
    ]);
  });

  it("loads the boundary and sensor references and no catalog imagery", () => {
    const { map } = renderPicker();
    expect(map.calls.filter(([name]) => name.startsWith("add"))).toHaveLength(1);
    map.handlers.get("load")?.({ lngLat: { lat: 0, lng: 0 } });
    const sources = map.calls
      .filter(([name]) => name === "addSource")
      .map(([, , source]) => source);
    const layers = map.calls
      .filter(([name]) => name === "addLayer")
      .map(([, layer]) => (layer as { type: string }).type);
    expect(sources).toEqual([
      { data: "/boundaries.geojson", type: "geojson" },
      { data: "/sensors.geojson", type: "geojson" },
    ]);
    expect(layers).toEqual(["fill", "line", "symbol", "circle", "symbol"]);
  });

  it("removes the map when it unmounts", () => {
    const { map, unmount } = renderPicker();
    unmount();
    expect(map.calls.at(-1)).toEqual(["remove"]);
  });

  it("explains how to set the location, or why it is held", () => {
    renderPicker();
    expect(
      screen.getByRole("region", { name: "GPS coordinate picker" }).textContent,
    ).toContain("No catalog imagery is active here; click the map or drag the marker");
    cleanup();
    renderPicker("38.15", "-122.25", true);
    const text = screen.getByRole("region", { name: "GPS coordinate picker" }).textContent;
    expect(text).toContain("Scout mode supplies this record's latest GPS track point.");
    expect(text).toContain(
      "Switch this form to a standalone note to choose a different location.",
    );
  });
});

/** Open sensor history from a click on a sensor marker, or on a vineyard block the overlay shades. */

import { useEffect, useRef, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { SCOUT_PUBLIC_POINT_LAYER_ID } from "../mapScoutLayers";
import { mapClickSensorFocus } from "../mapSensorPresentation";
import type { Sensor, SensorHistoryFocus } from "../types";

type UseSensorHistoryMapClicksOptions = {
  blocksShaded: boolean;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  onOpen: (focus: SensorHistoryFocus) => void;
  sensors: Sensor[];
};

/**
 * Open sensor history on a map click. Show a pointer over each feature that opens it.
 *
 * Hidden layers render no features, so a hidden marker or block opens nothing. A public scout
 * record at the click point keeps its own click, so one click does not open two views.
 */
export function useSensorHistoryMapClicks({
  blocksShaded,
  mapReady,
  mapRef,
  onOpen,
  sensors,
}: UseSensorHistoryMapClicksOptions) {
  // The map listeners read the latest values, so they stay attached across renders.
  const latest = useRef({ blocksShaded, onOpen, sensors });
  useEffect(() => {
    latest.current = { blocksShaded, onOpen, sensors };
  }, [blocksShaded, onOpen, sensors]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const rendered = (point: MapLibre.PointLike, id: string) =>
      map.getLayer(id) ? map.queryRenderedFeatures(point, { layers: [id] }) : [];
    const focusAt = (point: MapLibre.PointLike) => {
      if (rendered(point, SCOUT_PUBLIC_POINT_LAYER_ID).length) return null;
      const { blocksShaded, sensors } = latest.current;
      return mapClickSensorFocus(
        rendered(point, "ihv-sensor-points"),
        rendered(point, "ihv-boundary-fill"),
        sensors,
        blocksShaded,
      );
    };
    const click = (event: MapLibre.MapMouseEvent) => {
      const focus = focusAt(event.point);
      if (focus) latest.current.onOpen(focus);
    };
    const move = (event: MapLibre.MapMouseEvent) => {
      const cursor = focusAt(event.point) ? "pointer" : "";
      const canvas = map.getCanvas();
      if (canvas.style.cursor !== cursor) canvas.style.cursor = cursor;
    };
    map.on("click", click);
    map.on("mousemove", move);
    return () => {
      map.off("click", click);
      map.off("mousemove", move);
      map.getCanvas().style.cursor = "";
    };
  }, [mapReady, mapRef]);
}

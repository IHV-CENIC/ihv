/** Own MapLibre construction, viewport tracking, and basemap style replacement. */

import {
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type RefObject,
  type SetStateAction,
} from "react";
import type * as MapLibre from "maplibre-gl";

import { basemapStyle } from "../mapBasemap";
import { MAX_CATALOG_RASTER_ZOOM } from "../mapCatalogRaster";
import type { Basemap, Viewport } from "../types";

declare global {
  interface Window {
    maplibregl: typeof MapLibre;
  }
}

const maplibregl = window.maplibregl;

type UseMapRuntimeOptions = {
  basemap: Basemap;
  initialViewport: Viewport;
  mapElement: RefObject<HTMLDivElement | null>;
  onViewportChange: Dispatch<SetStateAction<Viewport>>;
};

/** Create the one MapLibre instance and retain it while its base style changes. */
export function useMapRuntime({
  basemap,
  initialViewport,
  mapElement,
  onViewportChange,
}: UseMapRuntimeOptions) {
  const mapRef = useRef<MapLibre.Map | null>(null);
  const appliedBasemap = useRef(basemap);
  const [mapReady, setMapReady] = useState(false);
  const [styleRevision, setStyleRevision] = useState(0);

  useEffect(() => {
    if (!mapElement.current) return;
    const map = new maplibregl.Map({
      attributionControl: false,
      container: mapElement.current,
      center: initialViewport.center,
      maxZoom: MAX_CATALOG_RASTER_ZOOM,
      zoom: initialViewport.zoom,
      style: basemapStyle(basemap),
    });
    mapRef.current = map;
    const attributionControl = new maplibregl.AttributionControl();
    map.addControl(attributionControl, "bottom-right");
    // MapLibre initially expands its compact attribution control. Start it in the collapsed state.
    attributionControl._updateCompactMinimize();
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.addControl(
      new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }),
      "bottom-left",
    );
    let animationFrame: number | undefined;
    const saveViewport = () => {
      if (animationFrame) return;
      animationFrame = window.requestAnimationFrame(() => {
        animationFrame = undefined;
        const center = map.getCenter();
        onViewportChange({ center: [center.lng, center.lat], zoom: map.getZoom() });
      });
    };
    map.on("move", saveViewport);
    map.on("resize", saveViewport);
    map.on("load", () => setMapReady(true));
    return () => {
      if (animationFrame) window.cancelAnimationFrame(animationFrame);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || appliedBasemap.current === basemap) return;
    appliedBasemap.current = basemap;
    map.once("style.load", () => setStyleRevision((revision) => revision + 1));
    map.setStyle(basemapStyle(basemap));
  }, [basemap, mapReady]);

  return { mapReady, mapRef, styleRevision };
}

/** Synchronize deliberately public scout records and their selected route into MapLibre. */

import { useEffect, useRef, type RefObject } from "react";
import { Marker } from "maplibre-gl";
import type * as MapLibre from "maplibre-gl";

import { featureCollection, mapFeatureSource } from "../mapFeatureSources";
import {
  SCOUT_PUBLIC_POINT_LAYER_ID,
  SCOUT_PUBLIC_ROUTE_LAYER_ID,
  SCOUT_PUBLIC_ROUTE_SOURCE_ID,
  SCOUT_PUBLIC_SOURCE_ID,
  scoutPublicPointLayer,
  scoutPublicRouteLayer,
} from "../mapScoutLayers";
import type { ScoutRecord, ScoutTrackPoint } from "../fieldCaptureContracts";
import { scoutRecordLabel } from "../scoutRecordPresentation";
import type { MapFeature } from "../types";

type UseScoutPublicMapLayerOptions = {
  events: ScoutRecord[];
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  onSelect: (eventId: string) => void;
  route: ScoutTrackPoint[] | null;
  styleRevision: number;
  visible: boolean;
  opacity: number;
};

type GeoJsonSource = { setData: (data: ReturnType<typeof featureCollection>) => void };

function isGeoJsonSource(source: object): source is GeoJsonSource {
  return "setData" in source && typeof source.setData === "function";
}

function scoutEventFeatures(events: ScoutRecord[]): MapFeature[] {
  return events.map((event) => ({
    geometry: { coordinates: [event.longitude, event.latitude], type: "Point" },
    id: event.event_id,
    properties: {
      event_id: event.event_id,
      event_type: event.event_type,
      severity: event.severity,
      source: event.source || "",
    },
    type: "Feature",
  }));
}

function scoutRouteFeatures(points: ScoutTrackPoint[] | null): MapFeature[] {
  if (!points || points.length < 2) return [];
  return [
    {
      geometry: {
        coordinates: points.map((point) => [point.longitude, point.latitude]),
        type: "LineString",
      },
      properties: {},
      type: "Feature",
    },
  ];
}

/** Keep map clicks tied to public event IDs while the selected React callback changes. */
export function useScoutPublicMapLayer({
  events,
  mapReady,
  mapRef,
  onSelect,
  route,
  styleRevision,
  visible,
  opacity,
}: UseScoutPublicMapLayerOptions) {
  const onSelectRef = useRef(onSelect);
  const clickMapRef = useRef<MapLibre.Map | null>(null);
  const clickHandlerRef = useRef<((event: MapLibre.MapLayerMouseEvent) => void) | null>(null);
  const labelMarkersRef = useRef<Marker[]>([]);
  onSelectRef.current = onSelect;

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const eventFeatures = scoutEventFeatures(events);
    const routeFeatures = scoutRouteFeatures(route);
    const eventSource = map.getSource(SCOUT_PUBLIC_SOURCE_ID);
    const routeSource = map.getSource(SCOUT_PUBLIC_ROUTE_SOURCE_ID);
    if (eventSource && isGeoJsonSource(eventSource)) {
      eventSource.setData(featureCollection(eventFeatures));
    } else {
      map.addSource(SCOUT_PUBLIC_SOURCE_ID, mapFeatureSource(eventFeatures));
    }
    if (routeSource && isGeoJsonSource(routeSource)) {
      routeSource.setData(featureCollection(routeFeatures));
    } else {
      map.addSource(SCOUT_PUBLIC_ROUTE_SOURCE_ID, mapFeatureSource(routeFeatures));
    }
    if (!map.getLayer(SCOUT_PUBLIC_ROUTE_LAYER_ID)) map.addLayer(scoutPublicRouteLayer());
    if (!map.getLayer(SCOUT_PUBLIC_POINT_LAYER_ID)) map.addLayer(scoutPublicPointLayer());
    map.setLayoutProperty(
      SCOUT_PUBLIC_POINT_LAYER_ID,
      "visibility",
      visible ? "visible" : "none",
    );
    map.setPaintProperty(
      SCOUT_PUBLIC_POINT_LAYER_ID,
      "circle-opacity",
      (0.94 * opacity) / 100,
    );
    map.setPaintProperty(SCOUT_PUBLIC_ROUTE_LAYER_ID, "line-opacity", (0.9 * opacity) / 100);
    labelMarkersRef.current.forEach((marker) => marker.remove());
    labelMarkersRef.current = visible
      ? events.map((event) => {
          const label = document.createElement("button");
          label.className = "scout-map-label";
          label.type = "button";
          label.textContent = scoutRecordLabel(event);
          label.title = scoutRecordLabel(event);
          label.style.opacity = String(opacity / 100);
          label.addEventListener("click", () => onSelectRef.current(event.event_id));
          return new Marker({ element: label, anchor: "bottom", offset: [0, -12] })
            .setLngLat([event.longitude, event.latitude])
            .addTo(map);
        })
      : [];
    map.setLayoutProperty(
      SCOUT_PUBLIC_ROUTE_LAYER_ID,
      "visibility",
      visible && routeFeatures.length ? "visible" : "none",
    );
    if (!clickMapRef.current) {
      clickMapRef.current = map;
      const handleScoutClick = (event: MapLibre.MapLayerMouseEvent) => {
        const eventId = event.features?.[0]?.properties?.event_id;
        if (typeof eventId === "string") onSelectRef.current(eventId);
      };
      clickHandlerRef.current = handleScoutClick;
      map.on("click", SCOUT_PUBLIC_POINT_LAYER_ID, handleScoutClick);
    }
  }, [events, mapReady, mapRef, route, styleRevision, visible, opacity]);

  useEffect(
    () => () => {
      const map = clickMapRef.current;
      const handler = clickHandlerRef.current;
      if (map && handler) map.off("click", SCOUT_PUBLIC_POINT_LAYER_ID, handler);
      labelMarkersRef.current.forEach((marker) => marker.remove());
      labelMarkersRef.current = [];
      clickMapRef.current = null;
      clickHandlerRef.current = null;
    },
    [],
  );
}

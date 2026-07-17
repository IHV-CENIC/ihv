/** Synchronize catalog, boundary, and sensor state into the persistent MapLibre instance. */

import { useEffect, useRef, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { ugcsLabelFeatures } from "../mapGeometry";
import {
  BOUNDARY_SOURCE_ID,
  REFERENCE_LAYER_IDS,
  SENSOR_SOURCE_ID,
  UGCS_LABEL_SOURCE_ID,
  UGCS_STIPPLE_PATTERN_IMAGE_ID,
  addUgcsStipplePattern,
  featureCollection,
} from "../mapConfig";
import { featureBounds, sensorLabelsVisibleAtScale } from "../mapUtils";
import type { Boundary, Dataset, Sensor, Viewport } from "../types";

type UseMapLayerSyncOptions = {
  boundaries: Boundary[];
  datasets: Dataset[];
  datasetsLoaded: boolean;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  selectedDate: string | null;
  sensors: Sensor[];
  sensorsVisible: boolean;
  styleRevision: number;
  viewport: Viewport;
};

/** Keep visible source features, raster order, and first-load camera fit in sync with React. */
export function useMapLayerSync({
  boundaries,
  datasets,
  datasetsLoaded,
  mapReady,
  mapRef,
  selectedDate,
  sensors,
  sensorsVisible,
  styleRevision,
  viewport,
}: UseMapLayerSyncOptions) {
  const fittedToData = useRef(false);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    for (const dataset of datasets) {
      const source = map.getSource(dataset.layerId) as
        | { setTiles?: (tiles: string[]) => void }
        | undefined;
      if (!source) {
        map.addSource(dataset.layerId, {
          type: "raster",
          tiles: [dataset.tileUrl],
          tileSize: 256,
          attribution: "IHV imagery · TiTiler",
          ...(Array.isArray(dataset.feature.bbox) ? { bounds: dataset.feature.bbox } : {}),
        } as any);
      } else {
        source.setTiles?.([dataset.tileUrl]);
      }
      if (!map.getLayer(dataset.layerId)) {
        map.addLayer({
          id: dataset.layerId,
          type: "raster",
          source: dataset.layerId,
          paint: {
            "raster-opacity": dataset.kind === "vegetation_index" ? 0.8 : 0.72,
            "raster-fade-duration": 0,
          },
        } as any);
      }
    }
  }, [datasets, mapReady, mapRef, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    for (const dataset of datasets) {
      map.setLayoutProperty(
        dataset.layerId,
        "visibility",
        dataset.enabled && (!selectedDate || dataset.date === selectedDate)
          ? "visible"
          : "none",
      );
    }
  }, [datasets, mapReady, mapRef, selectedDate, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !boundaries.length) return;
    const visibleFeatures = boundaries
      .filter(({ enabled }) => enabled)
      .map(({ feature }) => feature);
    const allFeatures = boundaries.map(({ feature }) => feature);
    const source = map.getSource(BOUNDARY_SOURCE_ID) as MapLibre.GeoJSONSource | undefined;
    if (source) {
      source.setData(featureCollection(visibleFeatures) as any);
      (map.getSource(UGCS_LABEL_SOURCE_ID) as MapLibre.GeoJSONSource).setData(
        featureCollection(ugcsLabelFeatures(visibleFeatures, allFeatures)) as any,
      );
      return;
    }
    map.addSource(BOUNDARY_SOURCE_ID, {
      type: "geojson",
      data: featureCollection(visibleFeatures) as any,
    });
    map.addSource(UGCS_LABEL_SOURCE_ID, {
      type: "geojson",
      data: featureCollection(ugcsLabelFeatures(visibleFeatures, allFeatures)) as any,
    });
    addUgcsStipplePattern(map);
    map.addLayer({
      id: "ihv-ugcs-fill",
      type: "fill",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], true],
      paint: {
        "fill-color": ["get", "display_color"],
        "fill-opacity": ["get", "display_fill_opacity"],
      },
    } as any);
    map.addLayer({
      id: "ihv-ugcs-stipple",
      type: "fill",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], true],
      paint: { "fill-pattern": UGCS_STIPPLE_PATTERN_IMAGE_ID, "fill-opacity": 0.9 },
    } as any);
    map.addLayer({
      id: "ihv-ugcs-boundary-lines",
      type: "line",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], true],
      paint: {
        "line-color": ["get", "display_color"],
        "line-opacity": 0.9,
        "line-width": 1.5,
      },
    } as any);
    map.addLayer({
      id: "ihv-boundary-fill",
      type: "fill",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], false],
      paint: {
        "fill-color": ["get", "display_color"],
        "fill-opacity": ["get", "display_fill_opacity"],
      },
    } as any);
    map.addLayer({
      id: "ihv-boundary-lines",
      type: "line",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], false],
      paint: {
        "line-color": ["get", "display_color"],
        "line-opacity": 0.9,
        "line-width": 1.5,
      },
    } as any);
    map.addLayer({
      id: "ihv-boundary-labels",
      type: "symbol",
      source: BOUNDARY_SOURCE_ID,
      filter: ["==", ["get", "display_is_ugcs"], false],
      layout: {
        "text-field": ["get", "display_name"],
        "text-size": 11,
        "text-allow-overlap": false,
      },
      paint: { "text-color": "#eef6ef", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
    } as any);
    map.addLayer({
      id: "ihv-ugcs-boundary-labels",
      type: "symbol",
      source: UGCS_LABEL_SOURCE_ID,
      layout: {
        "text-field": ["get", "display_name"],
        "text-font": ["Open Sans Italic", "Arial Unicode MS Regular"],
        "text-size": 12,
        "text-anchor": ["get", "display_text_anchor"],
        "text-offset": ["get", "display_text_offset"],
        "text-allow-overlap": true,
      },
      paint: { "text-color": "#f7f0ff", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
    } as any);
  }, [boundaries, mapReady, mapRef, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || !sensors.length) return;
    const visibleFeatures = sensors
      .filter(({ enabled }) => enabled)
      .map(({ feature }) => feature);
    const source = map.getSource(SENSOR_SOURCE_ID) as MapLibre.GeoJSONSource | undefined;
    if (source) {
      source.setData(featureCollection(visibleFeatures) as any);
    } else {
      map.addSource(SENSOR_SOURCE_ID, {
        type: "geojson",
        data: featureCollection(visibleFeatures) as any,
      });
      map.addLayer({
        id: "ihv-sensor-points",
        type: "circle",
        source: SENSOR_SOURCE_ID,
        paint: {
          "circle-color": "#f6c453",
          "circle-opacity": 0.95,
          "circle-radius": 5,
          "circle-stroke-color": "#10231f",
          "circle-stroke-width": 1.5,
        },
      } as any);
      map.addLayer({
        id: "ihv-sensor-labels",
        type: "symbol",
        source: SENSOR_SOURCE_ID,
        layout: {
          "text-field": ["get", "label"],
          "text-size": 11,
          "text-offset": [0, 1.1],
          "text-anchor": "top",
          "text-allow-overlap": false,
        },
        paint: {
          "text-color": "#fff4c9",
          "text-halo-color": "#10231f",
          "text-halo-width": 1.5,
        },
      } as any);
    }
    const labelsVisible =
      sensorsVisible && sensorLabelsVisibleAtScale(map.getCenter().lat, map.getZoom());
    map.setLayoutProperty(
      "ihv-sensor-points",
      "visibility",
      sensorsVisible ? "visible" : "none",
    );
    map.setLayoutProperty(
      "ihv-sensor-labels",
      "visibility",
      labelsVisible ? "visible" : "none",
    );
  }, [mapReady, mapRef, sensors, sensorsVisible, styleRevision, viewport]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;
    const beforeLayerId = REFERENCE_LAYER_IDS.find((layerId) => map.getLayer(layerId));
    for (const dataset of [...datasets].reverse()) {
      if (!map.getLayer(dataset.layerId)) continue;
      map.moveLayer(dataset.layerId, beforeLayerId);
    }
  }, [boundaries, datasets, mapReady, mapRef, sensors, styleRevision]);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || fittedToData.current || !datasetsLoaded) return;
    const bounds = datasets.map(({ feature }) => featureBounds(feature)).filter(Boolean) as [
      [number, number],
      [number, number],
    ][];
    if (bounds.length) {
      map.fitBounds(
        [
          [
            Math.min(...bounds.map((item) => item[0][0])),
            Math.min(...bounds.map((item) => item[0][1])),
          ],
          [
            Math.max(...bounds.map((item) => item[1][0])),
            Math.max(...bounds.map((item) => item[1][1])),
          ],
        ],
        { padding: 48, maxZoom: 15, duration: 0 },
      );
      fittedToData.current = true;
    } else if (boundaries.length) {
      const all = boundaries.map(({ feature }) => feature.geometry.coordinates).flat(4) as [
        number,
        number,
      ][];
      if (all.length) {
        map.fitBounds(
          [
            [Math.min(...all.map(([x]) => x)), Math.min(...all.map(([, y]) => y))],
            [Math.max(...all.map(([x]) => x)), Math.max(...all.map(([, y]) => y))],
          ],
          { padding: 48, maxZoom: 15, duration: 0 },
        );
        fittedToData.current = true;
      }
    }
  }, [boundaries, datasets, datasetsLoaded, mapReady, mapRef]);
}

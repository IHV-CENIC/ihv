/** Pick a WGS84 field-record location directly on a small, draggable MapLibre map. */

import { useEffect, useRef, type RefObject } from "react";
import * as maplibregl from "maplibre-gl";

import { DEFAULT_CENTER, DEFAULT_ZOOM, basemapStyle } from "../mapBasemap";

type Coordinate = { latitude: number; longitude: number };

type GpsCoordinatePickerProps = {
  disabled?: boolean;
  latitude: string;
  longitude: string;
  onPositionChange: (position: Coordinate) => void;
};

const FALLBACK_POSITION: Coordinate = {
  latitude: DEFAULT_CENTER[1],
  longitude: DEFAULT_CENTER[0],
};
const GPS_BOUNDARY_SOURCE_ID = "ihv-gps-picker-boundaries";
const GPS_SENSOR_SOURCE_ID = "ihv-gps-picker-sensors";

/** Add the static reference layers without loading any catalog raster imagery. */
function addReferenceLayers(map: maplibregl.Map): void {
  map.addSource(GPS_BOUNDARY_SOURCE_ID, { data: "/boundaries.geojson", type: "geojson" });
  map.addLayer({
    id: "ihv-gps-picker-boundary-fill",
    paint: { "fill-color": "#3f8f59", "fill-opacity": 0.2 },
    source: GPS_BOUNDARY_SOURCE_ID,
    type: "fill",
  });
  map.addLayer({
    id: "ihv-gps-picker-boundary-lines",
    paint: { "line-color": "#b8e4c0", "line-opacity": 0.9, "line-width": 1.25 },
    source: GPS_BOUNDARY_SOURCE_ID,
    type: "line",
  });
  map.addLayer({
    id: "ihv-gps-picker-boundary-labels",
    layout: { "text-field": ["get", "boundary_name"], "text-size": 11 },
    paint: { "text-color": "#eef6ef", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
    source: GPS_BOUNDARY_SOURCE_ID,
    type: "symbol",
  });
  map.addSource(GPS_SENSOR_SOURCE_ID, { data: "/sensors.geojson", type: "geojson" });
  map.addLayer({
    id: "ihv-gps-picker-sensor-points",
    paint: {
      "circle-color": "#f6c453",
      "circle-radius": 4.5,
      "circle-stroke-color": "#10231f",
      "circle-stroke-width": 1.25,
    },
    source: GPS_SENSOR_SOURCE_ID,
    type: "circle",
  });
  map.addLayer({
    id: "ihv-gps-picker-sensor-labels",
    layout: {
      "text-field": ["get", "label"],
      "text-offset": [0, 1],
      "text-size": 10,
    },
    paint: { "text-color": "#fff4c9", "text-halo-color": "#10231f", "text-halo-width": 1.5 },
    source: GPS_SENSOR_SOURCE_ID,
    type: "symbol",
  });
}

function coordinateFromValues(latitude: string, longitude: string): Coordinate | null {
  // Number("") is 0, so a blank field would put the marker at 0° N, 0° E.
  if (!latitude.trim() || !longitude.trim()) return null;
  const nextLatitude = Number(latitude);
  const nextLongitude = Number(longitude);
  if (
    !Number.isFinite(nextLatitude) ||
    !Number.isFinite(nextLongitude) ||
    nextLatitude < -90 ||
    nextLatitude > 90 ||
    nextLongitude < -180 ||
    nextLongitude > 180
  ) {
    return null;
  }
  return { latitude: nextLatitude, longitude: nextLongitude };
}

function updateMarker(
  marker: maplibregl.Marker,
  position: Coordinate,
  map: maplibregl.Map,
): void {
  marker.setLngLat([position.longitude, position.latitude]);
  map.easeTo({ center: [position.longitude, position.latitude], duration: 250 });
}

/** Keep the form's numeric fields and a precise draggable map marker in sync. */
export function GpsCoordinatePicker({
  disabled = false,
  latitude,
  longitude,
  onPositionChange,
}: GpsCoordinatePickerProps) {
  const mapElement = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markerRef = useRef<maplibregl.Marker | null>(null);

  useEffect(() => {
    const element = mapElement.current;
    if (!element) return;
    const initialPosition = coordinateFromValues(latitude, longitude) || FALLBACK_POSITION;
    const map = new maplibregl.Map({
      attributionControl: false,
      center: [initialPosition.longitude, initialPosition.latitude],
      container: element,
      style: basemapStyle("street"),
      zoom: Math.max(DEFAULT_ZOOM, 15),
    });
    const marker = new maplibregl.Marker({ draggable: !disabled })
      .setLngLat([initialPosition.longitude, initialPosition.latitude])
      .addTo(map);
    const setPosition = (position: Coordinate) => onPositionChange(position);
    map.on("click", ({ lngLat }) => {
      if (disabled) return;
      marker.setLngLat(lngLat);
      setPosition({ latitude: lngLat.lat, longitude: lngLat.lng });
    });
    marker.on("dragend", () => {
      if (disabled) return;
      const position = marker.getLngLat();
      setPosition({ latitude: position.lat, longitude: position.lng });
    });
    map.addControl(new maplibregl.NavigationControl(), "top-right");
    map.on("load", () => addReferenceLayers(map));
    mapRef.current = map;
    markerRef.current = marker;
    return () => {
      markerRef.current = null;
      mapRef.current = null;
      map.remove();
    };
  }, []);

  useEffect(() => {
    const position = coordinateFromValues(latitude, longitude);
    const map = mapRef.current;
    const marker = markerRef.current;
    if (!position || !map || !marker) return;
    updateMarker(marker, position, map);
  }, [latitude, longitude]);

  useEffect(() => {
    const marker = markerRef.current;
    if (marker) marker.setDraggable(!disabled);
  }, [disabled]);

  return (
    <section aria-label="GPS coordinate picker" className="gps-coordinate-picker">
      <div className="gps-coordinate-picker-heading">
        <div>
          <h4>Choose note location</h4>
          <p>
            {disabled
              ? "Scout mode supplies this record's latest GPS track point."
              : "No catalog imagery is active here; click the map or drag the marker to set the latitude and longitude below."}
          </p>
        </div>
      </div>
      <div
        aria-describedby="gps-coordinate-picker-help"
        aria-label="Draggable note location map"
        className="gps-coordinate-picker-map"
        data-disabled={disabled || undefined}
        ref={mapElement}
      />
      <p className="gps-coordinate-picker-help" id="gps-coordinate-picker-help">
        {disabled
          ? "Switch this form to a standalone note to choose a different location."
          : "Vineyard blocks and sensors remain visible, and you can also enter coordinates manually."}
      </p>
    </section>
  );
}

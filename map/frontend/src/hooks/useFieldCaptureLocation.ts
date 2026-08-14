/** Own browser and Scout-track location state for Field Capture submissions. */

import { useEffect, useState } from "react";

import type { CapturePosition } from "../fieldCaptureContracts";

/** Coordinate manual, browser, picker, and active Scout-track coordinates. */
export function useFieldCaptureLocation(
  sessionId: string | null,
  trackedPosition: CapturePosition | null,
  onMessage: (message: string | null) => void,
) {
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const locationLockedToScoutTrack = Boolean(sessionId && trackedPosition);

  useEffect(() => {
    if (!trackedPosition || !sessionId) return;
    setLatitude(String(trackedPosition.latitude));
    setLongitude(String(trackedPosition.longitude));
  }, [sessionId, trackedPosition]);

  function useCurrentLocation() {
    onMessage(null);
    if (!navigator.geolocation) {
      onMessage("This browser cannot provide a GPS location; enter coordinates manually.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLatitude(String(coords.latitude));
        setLongitude(String(coords.longitude));
      },
      () => onMessage("Location access was unavailable; enter coordinates manually."),
      { enableHighAccuracy: true, maximumAge: 30_000, timeout: 15_000 },
    );
  }

  function setPickedLocation({
    latitude: nextLatitude,
    longitude: nextLongitude,
  }: Pick<CapturePosition, "latitude" | "longitude">) {
    setLatitude(String(nextLatitude));
    setLongitude(String(nextLongitude));
  }

  return {
    latitude,
    locationLockedToScoutTrack,
    longitude,
    setLatitude,
    setLongitude,
    setPickedLocation,
    useCurrentLocation,
  };
}

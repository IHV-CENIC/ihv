/** Own continuous browser GPS capture and compose optional Scout media recording. */

import { useCallback, useEffect, useRef, useState } from "react";

import { appendTrackPoint } from "../fieldCaptureCaptureApi";
import type { CapturePosition } from "../fieldCaptureContracts";
import { useScoutMediaRecording, type ScoutRecordingKind } from "./useScoutMediaRecording";

const TRACK_POINT_INTERVAL_MS = 5_000;

export type ScoutMode = {
  error: string | null;
  isActive: boolean;
  latestPosition: CapturePosition | null;
  recordingKind: ScoutRecordingKind | null;
  start: () => void;
  startRecording: (kind: ScoutRecordingKind) => Promise<void>;
  status: string | null;
  stop: () => void;
  stopRecording: () => void;
  trackPointCount: number;
};

function toCapturePosition(position: GeolocationPosition): CapturePosition {
  const { coords, timestamp } = position;
  return {
    accuracyMeters: Number.isFinite(coords.accuracy) ? coords.accuracy : null,
    altitudeMeters: Number.isFinite(coords.altitude) ? coords.altitude : null,
    headingDegrees: Number.isFinite(coords.heading) ? coords.heading : null,
    latitude: coords.latitude,
    longitude: coords.longitude,
    observedAt: new Date(timestamp).toISOString(),
    speedMps: Number.isFinite(coords.speed) ? coords.speed : null,
  };
}

/** Coordinate GPS tracking with the direct Scout media-recording owner. */
export function useScoutMode(captureSessionId: string | null): ScoutMode {
  const [error, setError] = useState<string | null>(null);
  const [isActive, setIsActive] = useState(false);
  const [latestPosition, setLatestPosition] = useState<CapturePosition | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [trackPointCount, setTrackPointCount] = useState(0);
  const lastRecordedAt = useRef(0);
  const watchId = useRef<number | null>(null);
  const { recordingKind, startRecording, stopRecording } = useScoutMediaRecording({
    captureSessionId,
    isActive,
    latestPosition,
    onError: setError,
    onStatus: setStatus,
  });

  const stop = useCallback(() => {
    if (watchId.current !== null) navigator.geolocation.clearWatch(watchId.current);
    watchId.current = null;
    stopRecording();
    setIsActive(false);
    setLatestPosition(null);
    setStatus("Scout mode stopped.");
  }, [stopRecording]);

  useEffect(
    () => () => {
      if (watchId.current !== null) navigator.geolocation.clearWatch(watchId.current);
    },
    [],
  );

  const start = useCallback(() => {
    setError(null);
    if (!captureSessionId) {
      setError("Start a field session before enabling scout mode.");
      return;
    }
    if (!navigator.geolocation) {
      setError("This browser cannot provide a GPS track.");
      return;
    }
    if (watchId.current !== null) return;

    setStatus("Waiting for the first high-accuracy GPS point…");
    watchId.current = navigator.geolocation.watchPosition(
      (browserPosition) => {
        const position = toCapturePosition(browserPosition);
        setLatestPosition(position);
        setIsActive(true);
        setStatus("Scout mode is recording your GPS track.");
        if (browserPosition.timestamp - lastRecordedAt.current < TRACK_POINT_INTERVAL_MS)
          return;
        lastRecordedAt.current = browserPosition.timestamp;
        void appendTrackPoint(captureSessionId, position)
          .then(() => setTrackPointCount((count) => count + 1))
          .catch((captureError: unknown) => {
            setError(
              captureError instanceof Error
                ? captureError.message
                : "Could not save this GPS track point.",
            );
          });
      },
      () => {
        watchId.current = null;
        setIsActive(false);
        setError("Location access was unavailable; scout mode could not start.");
      },
      { enableHighAccuracy: true, maximumAge: 5_000, timeout: 15_000 },
    );
  }, [captureSessionId]);

  return {
    error,
    isActive,
    latestPosition,
    recordingKind,
    start,
    startRecording,
    status,
    stop,
    stopRecording,
    trackPointCount,
  };
}

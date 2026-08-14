/** Own continuous browser GPS capture and optional session-bound MediaRecorder streams. */

import { useCallback, useEffect, useRef, useState } from "react";

import {
  appendTrackPoint,
  createCaptureEvent,
  uploadCaptureMedia,
} from "../fieldCaptureCaptureApi";
import type { CapturePosition } from "../fieldCaptureContracts";

const TRACK_POINT_INTERVAL_MS = 5_000;

export type ScoutRecordingKind = "audio" | "video";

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

function preferredMimeType(kind: ScoutRecordingKind): string | undefined {
  const candidate = `${kind}/webm;codecs=opus`;
  return typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(candidate)
    ? candidate
    : undefined;
}

/** Keep recording local until stop, then use the normal signed-upload and async-STT contract. */
export function useScoutMode(captureSessionId: string | null): ScoutMode {
  const [error, setError] = useState<string | null>(null);
  const [isActive, setIsActive] = useState(false);
  const [latestPosition, setLatestPosition] = useState<CapturePosition | null>(null);
  const [recordingKind, setRecordingKind] = useState<ScoutRecordingKind | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [trackPointCount, setTrackPointCount] = useState(0);
  const lastRecordedAt = useRef(0);
  const latestPositionRef = useRef<CapturePosition | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const recorderStream = useRef<MediaStream | null>(null);
  const watchId = useRef<number | null>(null);

  const stopRecording = useCallback(() => {
    const currentRecorder = recorder.current;
    if (currentRecorder?.state === "recording") {
      setStatus("Stopping recording and securely uploading it…");
      currentRecorder.stop();
    }
  }, []);

  const stop = useCallback(() => {
    if (watchId.current !== null) navigator.geolocation.clearWatch(watchId.current);
    watchId.current = null;
    latestPositionRef.current = null;
    stopRecording();
    setIsActive(false);
    setLatestPosition(null);
    setStatus("Scout mode stopped.");
  }, [stopRecording]);

  useEffect(
    () => () => {
      if (watchId.current !== null) navigator.geolocation.clearWatch(watchId.current);
      stopRecording();
      recorderStream.current?.getTracks().forEach((track) => track.stop());
    },
    [stopRecording],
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
        latestPositionRef.current = position;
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

  const startRecording = useCallback(
    async (kind: ScoutRecordingKind) => {
      setError(null);
      if (!captureSessionId || !isActive) {
        setError("Enable scout mode and wait for GPS before recording media.");
        return;
      }
      if (recorder.current?.state === "recording") {
        setError("Stop the current recording before starting another one.");
        return;
      }
      const position = latestPositionRef.current;
      if (!position) {
        setError("Waiting for the first GPS point before recording media.");
        return;
      }
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        setError("This browser cannot record audio or video media.");
        return;
      }

      let stream: MediaStream | null = null;
      try {
        stream = await navigator.mediaDevices.getUserMedia(
          kind === "audio" ? { audio: true } : { audio: true, video: true },
        );
        const event = await createCaptureEvent({
          eventType: "scout_observation",
          metadata: { capture_kind: kind, source: "scout-mode" },
          position,
          sessionId: captureSessionId,
          text: `Scout ${kind} recording`,
        });
        const mimeType = preferredMimeType(kind);
        const nextRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
        const chunks: BlobPart[] = [];
        nextRecorder.ondataavailable = ({ data }) => {
          if (data.size) chunks.push(data);
        };
        nextRecorder.onerror = () => setError(`The ${kind} recorder encountered an error.`);
        nextRecorder.onstop = () => {
          recorder.current = null;
          recorderStream.current?.getTracks().forEach((track) => track.stop());
          recorderStream.current = null;
          setRecordingKind(null);
          const blob = new Blob(chunks, { type: nextRecorder.mimeType || `${kind}/webm` });
          const filename = `scout-${kind}-${new Date().toISOString().replaceAll(":", "-")}.webm`;
          void uploadCaptureMedia({
            blob,
            eventId: event.event_id,
            filename,
            mediaKind: kind,
            sessionId: captureSessionId,
          })
            .then(() =>
              setStatus(`${kind === "audio" ? "Audio" : "Video"} queued for processing.`),
            )
            .catch((captureError: unknown) => {
              setError(
                captureError instanceof Error
                  ? captureError.message
                  : `Could not upload the ${kind} recording.`,
              );
            });
        };
        recorder.current = nextRecorder;
        recorderStream.current = stream;
        nextRecorder.start(1_000);
        setRecordingKind(kind);
        setStatus(`Recording scout ${kind}. Stop it when the observation is complete.`);
      } catch (captureError) {
        stream?.getTracks().forEach((track) => track.stop());
        recorderStream.current?.getTracks().forEach((track) => track.stop());
        recorderStream.current = null;
        setError(
          captureError instanceof Error
            ? captureError.message
            : `Could not start the ${kind} recording.`,
        );
      }
    },
    [captureSessionId, isActive],
  );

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

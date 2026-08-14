/** Own browser MediaRecorder capture and signed upload for Scout observations. */

import { useCallback, useEffect, useRef, useState } from "react";

import { createCaptureEvent, uploadCaptureMedia } from "../fieldCaptureCaptureApi";
import type { CapturePosition } from "../fieldCaptureContracts";

export type ScoutRecordingKind = "audio" | "video";

type ScoutMediaRecordingOptions = {
  captureSessionId: string | null;
  isActive: boolean;
  latestPosition: CapturePosition | null;
  onError: (message: string | null) => void;
  onStatus: (message: string | null) => void;
};

function preferredMimeType(kind: ScoutRecordingKind): string | undefined {
  const candidate = `${kind}/webm;codecs=opus`;
  return typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(candidate)
    ? candidate
    : undefined;
}

/** Keep recording local until stop, then use the normal signed-upload and async-STT contract. */
export function useScoutMediaRecording({
  captureSessionId,
  isActive,
  latestPosition,
  onError,
  onStatus,
}: ScoutMediaRecordingOptions) {
  const [recordingKind, setRecordingKind] = useState<ScoutRecordingKind | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const recorderStream = useRef<MediaStream | null>(null);

  const stopRecording = useCallback(() => {
    const currentRecorder = recorder.current;
    if (currentRecorder?.state === "recording") {
      onStatus("Stopping recording and securely uploading it…");
      currentRecorder.stop();
    }
  }, [onStatus]);

  useEffect(
    () => () => {
      stopRecording();
      recorderStream.current?.getTracks().forEach((track) => track.stop());
    },
    [stopRecording],
  );

  const startRecording = useCallback(
    async (kind: ScoutRecordingKind) => {
      onError(null);
      if (!captureSessionId || !isActive) {
        onError("Enable scout mode and wait for GPS before recording media.");
        return;
      }
      if (recorder.current?.state === "recording") {
        onError("Stop the current recording before starting another one.");
        return;
      }
      if (!latestPosition) {
        onError("Waiting for the first GPS point before recording media.");
        return;
      }
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
        onError("This browser cannot record audio or video media.");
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
          position: latestPosition,
          sessionId: captureSessionId,
          text: `Scout ${kind} recording`,
        });
        const mimeType = preferredMimeType(kind);
        const nextRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
        const chunks: BlobPart[] = [];
        nextRecorder.ondataavailable = ({ data }) => {
          if (data.size) chunks.push(data);
        };
        nextRecorder.onerror = () => onError(`The ${kind} recorder encountered an error.`);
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
              onStatus(`${kind === "audio" ? "Audio" : "Video"} queued for processing.`),
            )
            .catch((captureError: unknown) => {
              onError(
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
        onStatus(`Recording scout ${kind}. Stop it when the observation is complete.`);
      } catch (captureError) {
        stream?.getTracks().forEach((track) => track.stop());
        recorderStream.current?.getTracks().forEach((track) => track.stop());
        recorderStream.current = null;
        onError(
          captureError instanceof Error
            ? captureError.message
            : `Could not start the ${kind} recording.`,
        );
      }
    },
    [captureSessionId, isActive, latestPosition, onError, onStatus],
  );

  return { recordingKind, startRecording, stopRecording };
}

/** Own Field Capture record state and compose location and attachment lifecycles. */

import { useEffect, useState, type FormEvent } from "react";

import { createCaptureEvent } from "../fieldCaptureCaptureApi";
import type {
  CapturePosition,
  EventType,
  ScoutVisibility,
  Severity,
} from "../fieldCaptureContracts";
import { useFieldCaptureLocation } from "./useFieldCaptureLocation";
import { useFieldCaptureUploads } from "./useFieldCaptureUploads";

type RecordScope = "standalone" | "session";

/** Coordinate standalone/session records through direct location and attachment owners. */
export function useFieldCaptureSubmission(
  captureSessionId: string | null,
  trackedPosition: CapturePosition | null,
) {
  const [eventType, setEventType] = useState<EventType>("note");
  const [severity, setSeverity] = useState<Severity>("info");
  const [visibility, setVisibility] = useState<ScoutVisibility>("private");
  const [recordScope, setRecordScope] = useState<RecordScope>(
    captureSessionId ? "session" : "standalone",
  );
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [transcript, setTranscript] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const sessionId = recordScope === "session" ? captureSessionId : null;
  const {
    latitude,
    locationLockedToScoutTrack,
    longitude,
    setLatitude,
    setLongitude,
    setPickedLocation,
    useCurrentLocation,
  } = useFieldCaptureLocation(sessionId, trackedPosition, setMessage);
  const { files, selectFiles, uploadFiles } = useFieldCaptureUploads(sessionId);

  useEffect(() => {
    setRecordScope(captureSessionId ? "session" : "standalone");
  }, [captureSessionId]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage(null);
    const parsedLatitude = Number(latitude);
    const parsedLongitude = Number(longitude);
    if (!Number.isFinite(parsedLatitude) || !Number.isFinite(parsedLongitude)) {
      setMessage("Add a valid GPS location before submitting this field record.");
      return;
    }
    setIsSubmitting(true);
    try {
      const created = await createCaptureEvent({
        eventType,
        metadata: {
          source: sessionId && trackedPosition ? "scout-mode" : "ihv-map-web",
          title: title.trim() || null,
          transcript_draft: transcript.trim() || null,
        },
        position: {
          latitude: parsedLatitude,
          longitude: parsedLongitude,
          observedAt: new Date().toISOString(),
        },
        sessionId,
        severity,
        text: note.trim() || transcript.trim(),
        visibility,
      });
      await uploadFiles(created.event_id);
      setMessage(
        files.length
          ? "Field record saved; each attachment reports its upload status below."
          : "Field record saved.",
      );
      setTitle("");
      setNote("");
      setTranscript("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not save the field record.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return {
    eventType,
    files,
    isSubmitting,
    latitude,
    locationLockedToScoutTrack,
    longitude,
    message,
    note,
    recordScope,
    selectFiles,
    sessionId,
    setEventType,
    setLatitude,
    setLongitude,
    setNote,
    setPickedLocation,
    setRecordScope,
    setSeverity,
    setTitle,
    setTranscript,
    setVisibility,
    severity,
    submit,
    title,
    transcript,
    useCurrentLocation,
    visibility,
  };
}

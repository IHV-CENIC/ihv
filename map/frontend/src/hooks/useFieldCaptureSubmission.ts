/** Own Field Capture form state, browser geolocation, and record/media mutations. */

import { useEffect, useState, type FormEvent } from "react";

import { createCaptureEvent, uploadCaptureMedia } from "../fieldCaptureCaptureApi";
import type {
  CapturePosition,
  EventType,
  ScoutVisibility,
  Severity,
} from "../fieldCaptureContracts";

type RecordScope = "standalone" | "session";
type UploadStatus = "pending" | "uploading" | "queued" | "failed";
type UploadItem = { file: File; message: string; status: UploadStatus };

function mediaKind(file: File) {
  if (file.type.startsWith("image/")) return "photo";
  if (file.type.startsWith("audio/")) return "audio";
  if (file.type.startsWith("video/")) return "video";
  return null;
}

/** Coordinate standalone/session records, location selection, and attachment uploads. */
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
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [files, setFiles] = useState<UploadItem[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const sessionId = recordScope === "session" ? captureSessionId : null;
  const locationLockedToScoutTrack = Boolean(sessionId && trackedPosition);

  useEffect(() => {
    if (!trackedPosition || !sessionId) return;
    setLatitude(String(trackedPosition.latitude));
    setLongitude(String(trackedPosition.longitude));
  }, [sessionId, trackedPosition]);

  useEffect(() => {
    setRecordScope(captureSessionId ? "session" : "standalone");
  }, [captureSessionId]);

  function updateUpload(file: File, status: UploadStatus, uploadMessage: string) {
    setFiles((current) =>
      current.map((item) =>
        item.file === file ? { ...item, status, message: uploadMessage } : item,
      ),
    );
  }

  function selectFiles(fileList: FileList | null) {
    setFiles(
      Array.from(fileList || []).map((file) => ({
        file,
        message: "Ready to upload.",
        status: "pending",
      })),
    );
  }

  function useCurrentLocation() {
    setMessage(null);
    if (!navigator.geolocation) {
      setMessage("This browser cannot provide a GPS location; enter coordinates manually.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLatitude(String(coords.latitude));
        setLongitude(String(coords.longitude));
      },
      () => setMessage("Location access was unavailable; enter coordinates manually."),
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

  async function uploadFile(file: File, eventId: string) {
    const kind = mediaKind(file);
    if (!kind) {
      updateUpload(file, "failed", "Only photo, audio, and video files are supported.");
      return;
    }
    try {
      updateUpload(file, "uploading", "Requesting secure upload…");
      await uploadCaptureMedia({
        blob: file,
        eventId,
        filename: file.name,
        mediaKind: kind,
        sessionId,
      });
      updateUpload(file, "queued", "Uploaded and queued for processing.");
    } catch (error) {
      updateUpload(file, "failed", error instanceof Error ? error.message : "Upload failed.");
    }
  }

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
      await Promise.all(files.map(({ file }) => uploadFile(file, created.event_id)));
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

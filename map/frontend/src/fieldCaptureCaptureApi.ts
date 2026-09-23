/** Own browser session, event, track-point, and signed-media capture mutations. */

import type {
  CapturePosition,
  EventType,
  MediaKind,
  ScoutVisibility,
  Severity,
} from "./fieldCaptureContracts";
import { fieldCaptureJson } from "./fieldCaptureTransport";

type CaptureSessionResponse = { session_id: string };
type EventResponse = { event_id: string };
type PresignResponse = {
  media_id: string;
  upload_url: string;
  upload_headers: Record<string, string>;
};

/** Start an owned session before any browser sensor or media collection begins. */
export async function createCaptureSession(): Promise<CaptureSessionResponse> {
  return fieldCaptureJson<CaptureSessionResponse>("/sessions", {
    metadata: { client: "ihv-map-web" },
    started_at: new Date().toISOString(),
  });
}

/** Append one WGS84 browser location to the active private capture session. */
export async function appendTrackPoint(
  captureSessionId: string,
  position: CapturePosition,
): Promise<void> {
  await fieldCaptureJson(`/sessions/${captureSessionId}/track-points`, {
    accuracy_meters: position.accuracyMeters,
    altitude_meters: position.altitudeMeters,
    heading_degrees: position.headingDegrees,
    latitude: position.latitude,
    longitude: position.longitude,
    observed_at: position.observedAt,
    speed_mps: position.speedMps,
  });
}

/** Create one session-bound note or observation at an explicitly captured point. */
export async function createCaptureEvent({
  eventType,
  metadata,
  position,
  sessionId,
  severity = "info",
  text,
  visibility = "private",
}: {
  eventType: EventType;
  metadata: Record<string, object | string | null>;
  position: Pick<CapturePosition, "latitude" | "longitude" | "observedAt">;
  sessionId?: string | null;
  severity?: Severity;
  text: string;
  visibility?: ScoutVisibility;
}): Promise<EventResponse> {
  return fieldCaptureJson<EventResponse>("/events", {
    event_type: eventType,
    latitude: position.latitude,
    longitude: position.longitude,
    metadata,
    observed_at: position.observedAt,
    ...(sessionId ? { session_id: sessionId } : {}),
    severity,
    text,
    visibility,
  });
}

/** Upload one browser-captured object through the API's short-lived, server-owned S3 URL. */
export async function uploadCaptureMedia({
  blob,
  eventId,
  filename,
  mediaKind,
  sessionId,
}: {
  blob: Blob;
  eventId: string;
  filename: string;
  mediaKind: MediaKind;
  sessionId?: string | null;
}): Promise<void> {
  if (!blob.size) throw new Error("The recording did not contain any media.");
  const contentType = blob.type || `${mediaKind}/webm`;
  const upload = await fieldCaptureJson<PresignResponse>("/media/presign", {
    content_length: blob.size,
    content_type: contentType,
    event_id: eventId,
    filename,
    media_kind: mediaKind,
    ...(sessionId ? { session_id: sessionId } : {}),
  });
  const response = await fetch(upload.upload_url, {
    body: blob,
    headers: upload.upload_headers,
    method: "PUT",
  });
  if (!response.ok) throw new Error(`Upload failed (${response.status}).`);
  await fieldCaptureJson(`/media/${upload.media_id}/complete`, {});
}

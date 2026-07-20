/** Own browser calls to the protected field-capture API and its presigned media flow. */

import { fieldCaptureToken } from "./authClient";

export type CapturePosition = {
  accuracyMeters: number | null;
  altitudeMeters: number | null;
  headingDegrees: number | null;
  latitude: number;
  longitude: number;
  observedAt: string;
  speedMps: number | null;
};

export type EventType = "note" | "scout_observation";
type MediaKind = "photo" | "audio" | "video";
export type Severity = "info" | "low" | "medium" | "high" | "critical";
export type ScoutVisibility = "private" | "public";

type CaptureSessionResponse = { session_id: string };
type EventResponse = { event_id: string };
type PresignResponse = { media_id: string; upload_url: string };

export type ScoutMedia = {
  content_type: string;
  filename: string | null;
  media_id: string;
  media_kind: MediaKind;
  processing_status: string;
  transcript: string | null;
};

export type ScoutRecord = {
  event_id: string;
  event_type: EventType;
  latitude: number;
  longitude: number;
  media: ScoutMedia[];
  observed_at: string;
  owner_id: string;
  session_id: string | null;
  severity: Severity;
  source: string | null;
  text: string;
  visibility: ScoutVisibility;
};

export type ScoutTrackPoint = {
  accuracy_meters: number | null;
  latitude: number;
  longitude: number;
  observed_at: string;
};

export type ScoutRecordFilters = {
  dateFrom: string;
  dateTo: string;
  eventType: EventType | "";
  source: string;
  userId: string;
  severity: Severity | "";
};

export async function fieldCaptureJson<T>(
  path: string,
  body: object,
  method: "POST" | "GET" | "PATCH" = "POST",
): Promise<T> {
  const token = await fieldCaptureToken();
  const response = await fetch(`/field-capture-api/v1${path}`, {
    body: method === "GET" ? undefined : JSON.stringify(body),
    headers: {
      Authorization: `Bearer ${token}`,
      ...(method === "GET" ? {} : { "Content-Type": "application/json" }),
    },
    method,
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(typeof payload?.detail === "string" ? payload.detail : "Request failed.");
  }
  return (await response.json()) as T;
}

/** Read intentionally public scout data without sending browser credentials or an identity token. */
async function publicFieldCaptureJson<T>(path: string): Promise<T> {
  const response = await fetch(`/field-capture-api/v1/public${path}`, {
    credentials: "omit",
    method: "GET",
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(typeof payload?.detail === "string" ? payload.detail : "Request failed.");
  }
  return (await response.json()) as T;
}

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

function scoutRecordParameters(filters: ScoutRecordFilters) {
  const parameters = new URLSearchParams();
  if (filters.dateFrom) parameters.set("date_from", `${filters.dateFrom}T00:00:00Z`);
  if (filters.dateTo) parameters.set("date_to", `${filters.dateTo}T23:59:59.999Z`);
  if (filters.eventType) parameters.set("event_type", filters.eventType);
  if (filters.severity) parameters.set("severity", filters.severity);
  if (filters.source) parameters.set("source", filters.source);
  if (filters.userId) parameters.set("user", filters.userId);
  const query = parameters.toString();
  return query ? `?${query}` : "";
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
    headers: { "Content-Type": contentType },
    method: "PUT",
  });
  if (!response.ok) throw new Error(`Upload failed (${response.status}).`);
  await fieldCaptureJson(`/media/${upload.media_id}/complete`, {});
}

/** Read only the authenticated user's filtered scout records, never public map data. */
export async function listScoutRecords(
  filters: ScoutRecordFilters,
): Promise<{ events: ScoutRecord[] }> {
  return fieldCaptureJson<{ events: ScoutRecord[] }>(
    `/scout/events${scoutRecordParameters(filters)}`,
    {},
    "GET",
  );
}

/** Read only scout events their owners deliberately made visible on the public map. */
export async function listPublicScoutRecords(
  filters: ScoutRecordFilters,
): Promise<{ events: ScoutRecord[] }> {
  return publicFieldCaptureJson<{ events: ScoutRecord[] }>(
    `/scout/events${scoutRecordParameters(filters)}`,
  );
}

/** Change one signed-in user's event visibility without broadening private-record access. */
export async function updateScoutRecordVisibility(
  eventId: string,
  visibility: ScoutVisibility,
): Promise<ScoutVisibility> {
  const payload = await fieldCaptureJson<{ visibility: ScoutVisibility }>(
    `/events/${eventId}/visibility`,
    { visibility },
    "PATCH",
  );
  return payload.visibility;
}

/** Request a short-lived playback URL only for an owned private media record. */
export async function scoutMediaDownload(mediaId: string): Promise<string> {
  const payload = await fieldCaptureJson<{ download_url: string }>(
    `/media/${mediaId}/download`,
    {},
    "GET",
  );
  return payload.download_url;
}

/** Request a playback URL only after the API confirms the attached event is public. */
export async function publicScoutMediaDownload(mediaId: string): Promise<string> {
  const payload = await publicFieldCaptureJson<{ download_url: string }>(
    `/scout/media/${mediaId}/download`,
  );
  return payload.download_url;
}

/** Load the saved route points around one scout observation for private route context. */
export async function scoutRouteContext(
  sessionId: string,
  observedAt: string,
): Promise<ScoutTrackPoint[]> {
  const parameters = new URLSearchParams({ observed_at: observedAt });
  const payload = await fieldCaptureJson<{ track_points: ScoutTrackPoint[] }>(
    `/sessions/${sessionId}/track-points?${parameters}`,
    {},
    "GET",
  );
  return payload.track_points;
}

/** Read a bounded route window only after the API confirms the selected event is public. */
export async function publicScoutRouteContext(eventId: string): Promise<ScoutTrackPoint[]> {
  const payload = await publicFieldCaptureJson<{ track_points: ScoutTrackPoint[] }>(
    `/scout/events/${eventId}/route`,
  );
  return payload.track_points;
}

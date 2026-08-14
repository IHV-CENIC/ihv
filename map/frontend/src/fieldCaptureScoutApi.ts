/** Own private and public Scout record, playback, visibility, and route requests. */

import type {
  ScoutRecord,
  ScoutRecordFilters,
  ScoutTrackPoint,
  ScoutVisibility,
} from "./fieldCaptureContracts";
import { fieldCaptureJson, publicFieldCaptureJson } from "./fieldCaptureTransport";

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

/** Read only the authenticated user's filtered Scout records, never public map data. */
export async function listScoutRecords(
  filters: ScoutRecordFilters,
): Promise<{ events: ScoutRecord[] }> {
  return fieldCaptureJson<{ events: ScoutRecord[] }>(
    `/scout/events${scoutRecordParameters(filters)}`,
    {},
    "GET",
  );
}

/** Read only Scout events their owners deliberately made visible on the public map. */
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

/** Load saved route points around one Scout observation for private route context. */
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

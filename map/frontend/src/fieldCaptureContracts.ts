/** Define browser-side Field Capture and Scout API records without request side effects. */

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
export type MediaKind = "photo" | "audio" | "video";
export type Severity = "info" | "low" | "medium" | "high" | "critical";
export type ScoutVisibility = "private" | "public";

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

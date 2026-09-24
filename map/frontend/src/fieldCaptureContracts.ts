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
  title: string | null;
  transcript_draft?: string | null;
  text: string;
  visibility: ScoutVisibility;
  revision: number;
  deleted_at: string | null;
};

export type ScoutRecordEdit = Pick<
  ScoutRecord,
  "event_type" | "text" | "severity" | "visibility" | "longitude" | "latitude"
> & { expected_revision: number; title: string; transcript_draft: string };

export type ScoutRecordVersion = {
  revision: number;
  operation: "baseline" | "created" | "updated" | "deleted" | "restored";
  changed_at: string;
  snapshot: {
    session_id: string | null;
    event_type: EventType;
    severity: Severity;
    visibility: ScoutVisibility;
    observed_at: string;
    text: string;
    longitude: number;
    latitude: number;
    deleted_at: string | null;
    record: {
      metadata?: {
        title?: string | null;
        source?: string | null;
        transcript_draft?: string | null;
      };
      [key: string]: unknown;
    };
  };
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

/** Build Scout records and media for tests of the Scout and field capture components. */

import type { ScoutMedia, ScoutRecord } from "@/fieldCaptureContracts";

/** Return one private note in Block B, observed at 18:00 UTC on July 24, with no media. */
export function scoutRecord(overrides: Partial<ScoutRecord> = {}): ScoutRecord {
  return {
    deleted_at: null,
    event_id: "event-1",
    event_type: "note",
    latitude: 38.15,
    longitude: -122.25,
    media: [],
    observed_at: "2026-07-24T18:00:00Z",
    owner_id: "user-1",
    revision: 1,
    session_id: null,
    severity: "info",
    source: null,
    text: "Leaf spots on row 12",
    title: "Row 12",
    transcript_draft: null,
    visibility: "private",
    ...overrides,
  };
}

/** Return one processed media item of a kind, named after its ID. */
export function scoutMedia(id: string, overrides: Partial<ScoutMedia> = {}): ScoutMedia {
  return {
    content_type: "image/jpeg",
    filename: `${id}.jpg`,
    media_id: id,
    media_kind: "photo",
    processing_status: "ready",
    transcript: null,
    ...overrides,
  };
}

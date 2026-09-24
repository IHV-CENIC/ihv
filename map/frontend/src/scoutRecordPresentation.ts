/** Define shared Scout record presentation values without React or request side effects. */

import type { ScoutMedia, ScoutRecord } from "./fieldCaptureContracts";

export type ScoutPlayback = { media: ScoutMedia; url: string } | null;

/** Prefer the user-entered title while keeping older records identifiable. */
export function scoutRecordLabel(
  record: Pick<ScoutRecord, "title" | "source" | "event_type">,
): string {
  return (
    record.title?.trim() || record.source?.trim() || record.event_type.replaceAll("_", " ")
  );
}

/** Return the sorted, nonempty source names represented by Scout records. */
export function scoutRecordSources(records: ScoutRecord[]): string[] {
  return [
    ...new Set(
      records
        .map((record) => record.source)
        .filter((source): source is string => Boolean(source)),
    ),
  ].sort();
}

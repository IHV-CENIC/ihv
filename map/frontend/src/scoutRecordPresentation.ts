/** Define shared Scout record presentation values without React or request side effects. */

import type { ScoutMedia, ScoutRecord } from "./fieldCaptureContracts";

export type ScoutPlayback = { media: ScoutMedia; url: string } | null;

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

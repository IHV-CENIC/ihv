/** Build public sensor history summaries for the sensor model and component tests. */

import type {
  SensorHistory,
  SensorHistorySelection,
  SensorIdentity,
  SensorSeries,
  SensorSummaryBucket,
} from "@/sensorHistoryContract";

/** One loaded interval with one reading at the given source time. */
export function summaryBucket(
  start: string,
  value: number,
  time = start,
): SensorSummaryBucket {
  return {
    start,
    count: 1,
    mean: value,
    min: value,
    max: value,
    firstTime: time,
    lastTime: time,
    lastValue: value,
  };
}

/** The loaded intervals of one alias, with inventory fields only when given. */
export function sensorSeries(
  sensor: string,
  buckets: SensorSummaryBucket[],
  identity: Partial<SensorIdentity> = {},
): SensorSeries {
  return { sensor, device_name: null, block: null, label: null, ...identity, buckets };
}

/** A loaded history of one measurement window, fetched at its stop time. */
export function sensorHistory(
  selection: SensorHistorySelection,
  series: SensorSeries[],
  intervalSeconds = 3600,
): SensorHistory {
  return { selection, intervalSeconds, series, fetchedAt: selection.stop };
}

/** The public sensor list entries of the given aliases, keyed by alias. */
export function sensorIdentities(
  series: readonly SensorSeries[],
): Map<string, SensorIdentity> {
  return new Map(
    series.map(({ sensor, device_name, block, label }) => [
      sensor,
      { device_name, block, label },
    ]),
  );
}

/** Aggregate validated public readings into bounded buckets without owning transport. */

import {
  MAX_PAGES,
  PAGE_SIZE,
  normalizeSensorHistorySelection,
  sensorHistoryTimestamp,
  validateSensorReading,
  type SensorHistory,
  type SensorReading,
} from "./sensorHistoryContract.ts";

export type SensorHistoryBucket = {
  start: string;
  stop: string;
  count: number;
  mean: number | null;
  min: number | null;
  max: number | null;
  firstTime: string | null;
  lastTime: string | null;
};

/** One inventory device behind a public alias. */
export type SensorDevice = { name: string; block: string | null; label: string | null };

export type AggregatedSensorHistory = Omit<SensorHistory, "readings"> & {
  intervalMilliseconds: number;
  partial: boolean;
  /** The source time of the newest loaded reading, or null without readings. */
  newestTime: string | null;
  series: { sensor: string; device: SensorDevice | null; points: SensorHistoryBucket[] }[];
};

/** Name the alias's device only when every reading carries the same inventory record. */
function deviceFor(rows: SensorReading[]): SensorDevice | null {
  const [first] = rows;
  if (!first?.device_name) return null;
  const same = rows.every(
    (row) =>
      row.device_name === first.device_name &&
      row.block === first.block &&
      row.label === first.label,
  );
  return same ? { name: first.device_name, block: first.block, label: first.label } : null;
}

function nanoseconds(time: string): bigint {
  const fraction = /\.(\d{1,9})/.exec(time)?.[1] ?? "";
  return (
    BigInt(sensorHistoryTimestamp(time)) * 1_000_000n +
    BigInt(fraction.padEnd(9, "0").slice(3))
  );
}

/** Summarize each alias in fixed buckets; empty buckets stay null and history stays partial. */
export function aggregateSensorHistory(
  history: SensorHistory,
  intervalMilliseconds: number,
): AggregatedSensorHistory {
  const selection = normalizeSensorHistorySelection(history.selection);
  if (!Number.isSafeInteger(intervalMilliseconds) || intervalMilliseconds <= 0) {
    throw new Error("Select a positive whole-millisecond time interval.");
  }
  if (
    !Array.isArray(history.readings) ||
    history.readings.length > PAGE_SIZE * MAX_PAGES ||
    !Number.isInteger(history.pages) ||
    history.pages < 1 ||
    history.pages > MAX_PAGES ||
    (history.nextOffset !== null && history.nextOffset !== history.pages * PAGE_SIZE) ||
    !Number.isFinite(sensorHistoryTimestamp(history.fetchedAt))
  ) {
    throw new Error("The sensor history is invalid.");
  }
  const start = sensorHistoryTimestamp(selection.start);
  const stop = sensorHistoryTimestamp(selection.stop);
  const bucketCount = Math.ceil((stop - start) / intervalMilliseconds);
  const bySensor = new Map<string, SensorReading[]>();
  let newest: SensorReading | undefined;
  for (const value of history.readings) {
    const row = validateSensorReading(value, selection);
    if (!newest || nanoseconds(row.time) > nanoseconds(newest.time)) newest = row;
    const rows = bySensor.get(row.sensor) ?? [];
    rows.push(row);
    bySensor.set(row.sensor, rows);
  }
  // Bound the complete output before allocating buckets, including explicit gaps.
  if (bucketCount * Math.max(1, bySensor.size) > 20_000) {
    throw new Error("Select a larger time interval or fewer sensors.");
  }
  const series = [...bySensor]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([sensor, rows]) => {
      const buckets: SensorReading[][] = Array.from({ length: bucketCount }, () => []);
      for (const row of rows) {
        buckets[
          Math.floor((sensorHistoryTimestamp(row.time) - start) / intervalMilliseconds)
        ].push(row);
      }
      const points = buckets.map((readings, index): SensorHistoryBucket => {
        let min = Infinity;
        let max = -Infinity;
        let first: SensorReading | undefined;
        let last: SensorReading | undefined;
        for (const row of readings) {
          min = Math.min(min, row.value);
          max = Math.max(max, row.value);
          if (!first || nanoseconds(row.time) < nanoseconds(first.time)) first = row;
          if (!last || nanoseconds(row.time) > nanoseconds(last.time)) last = row;
        }
        // Scale before summing so a finite mean cannot overflow on large finite readings.
        const scale = Math.max(Math.abs(min), Math.abs(max));
        const mean = readings.length
          ? scale === 0
            ? 0
            : (readings.reduce((sum, row) => sum + row.value / scale, 0) / readings.length) *
              scale
          : null;
        const bucketStart = start + index * intervalMilliseconds;
        return {
          start: new Date(bucketStart).toISOString(),
          stop: new Date(Math.min(stop, bucketStart + intervalMilliseconds)).toISOString(),
          count: readings.length,
          mean,
          min: readings.length ? min : null,
          max: readings.length ? max : null,
          firstTime: first?.time ?? null,
          lastTime: last?.time ?? null,
        };
      });
      return { sensor, device: deviceFor(rows), points };
    });
  return {
    selection,
    fetchedAt: history.fetchedAt,
    pages: history.pages,
    nextOffset: history.nextOffset,
    intervalMilliseconds,
    partial: history.nextOffset !== null,
    newestTime: newest?.time ?? null,
    series,
  };
}

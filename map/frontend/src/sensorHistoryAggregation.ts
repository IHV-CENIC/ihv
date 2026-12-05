/** Merge loaded interval summaries into chart buckets without owning transport. */

import {
  normalizeSensorHistorySelection,
  sensorHistoryTimestamp,
  type SensorHistory,
  type SensorHistorySelection,
  type SensorIdentity,
  type SensorSummary,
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

export type AggregatedSensorHistory = {
  selection: SensorHistorySelection;
  fetchedAt: string;
  intervalMilliseconds: number;
  series: { sensor: string; device: SensorDevice | null; points: SensorHistoryBucket[] }[];
};

/** Most chart buckets of all aliases together, empty buckets included. */
const MAX_CHART_BUCKETS = 20_000;

/** Throw when a chart of every loaded alias at this interval passes the bucket bound. */
export function checkChartSize(
  selection: SensorHistorySelection,
  intervalMilliseconds: number,
  aliases: number,
): void {
  const span =
    sensorHistoryTimestamp(selection.stop) - sensorHistoryTimestamp(selection.start);
  if (Math.ceil(span / intervalMilliseconds) * Math.max(1, aliases) > MAX_CHART_BUCKETS) {
    throw new Error("Select a longer interval or a shorter window.");
  }
}

function deviceFor({ device_name, block, label }: SensorIdentity): SensorDevice | null {
  return device_name ? { name: device_name, block, label } : null;
}

/**
 * Return whether the loaded intervals merge into whole chart buckets of this length.
 *
 * Both start at the window start, so a whole multiple of the loaded interval merges exactly. A
 * finer chart interval needs a new read.
 */
export function mergesInto(history: SensorHistory, intervalMilliseconds: number): boolean {
  return (
    Number.isSafeInteger(intervalMilliseconds) &&
    intervalMilliseconds > 0 &&
    intervalMilliseconds % (history.intervalSeconds * 1000) === 0
  );
}

/**
 * Merge the summaries of consecutive intervals of one alias, or return null without one.
 *
 * The summaries must be in time order. Each loaded interval covers its own time range, so the
 * first summary holds the first reading and the last summary holds the last reading.
 */
export function mergeSensorSummaries(
  summaries: readonly SensorSummary[],
): SensorSummary | null {
  const [first] = summaries;
  const last = summaries.at(-1);
  if (!first || !last) return null;
  let count = 0;
  let mean = 0;
  let min = Infinity;
  let max = -Infinity;
  for (const summary of summaries) {
    count += summary.count;
    // Move toward the summary mean by its share of the count in two half steps. Each sum lies
    // between two finite means, so it cannot overflow, and equal means stay exact.
    const step = (summary.mean / 2 - mean / 2) * (summary.count / count);
    mean = mean + step + step;
    min = Math.min(min, summary.min);
    max = Math.max(max, summary.max);
  }
  return {
    count,
    mean,
    min,
    max,
    firstTime: first.firstTime,
    lastTime: last.lastTime,
    lastValue: last.lastValue,
  };
}

/** Merge each alias into fixed buckets of the window. Empty buckets stay null. */
export function aggregateSensorHistory(
  history: SensorHistory,
  intervalMilliseconds: number,
): AggregatedSensorHistory {
  const selection = normalizeSensorHistorySelection(history.selection);
  if (
    !Number.isSafeInteger(history.intervalSeconds) ||
    history.intervalSeconds <= 0 ||
    !Array.isArray(history.series) ||
    !Number.isFinite(sensorHistoryTimestamp(history.fetchedAt))
  ) {
    throw new Error("The sensor history is invalid.");
  }
  if (!mergesInto(history, intervalMilliseconds)) {
    throw new Error("Select a chart interval that is a multiple of the loaded interval.");
  }
  const start = sensorHistoryTimestamp(selection.start);
  const stop = sensorHistoryTimestamp(selection.stop);
  const bucketCount = Math.ceil((stop - start) / intervalMilliseconds);
  // Bound the complete output before allocating buckets, including explicit gaps.
  checkChartSize(selection, intervalMilliseconds, history.series.length);
  const loaded = history.intervalSeconds * 1000;
  const aliases = new Set(history.series.map(({ sensor }) => sensor));
  if (aliases.size !== history.series.length)
    throw new Error("The sensor history is invalid.");
  const series = [...history.series]
    .sort((a, b) => a.sensor.localeCompare(b.sensor))
    .map((item) => {
      const parts: SensorSummary[][] = Array.from({ length: bucketCount }, () => []);
      let previous = -1;
      for (const bucket of item.buckets) {
        const offset = sensorHistoryTimestamp(bucket.start) - start;
        // Loaded intervals lie in the window, start on its grid, and arrive in time order.
        if (
          !(offset >= 0 && offset < stop - start) ||
          offset % loaded !== 0 ||
          offset <= previous
        ) {
          throw new Error("The sensor history is invalid.");
        }
        previous = offset;
        parts[Math.floor(offset / intervalMilliseconds)].push(bucket);
      }
      const points = parts.map((summaries, index): SensorHistoryBucket => {
        const merged = mergeSensorSummaries(summaries);
        const bucketStart = start + index * intervalMilliseconds;
        return {
          start: new Date(bucketStart).toISOString(),
          stop: new Date(Math.min(stop, bucketStart + intervalMilliseconds)).toISOString(),
          count: merged?.count ?? 0,
          mean: merged?.mean ?? null,
          min: merged?.min ?? null,
          max: merged?.max ?? null,
          firstTime: merged?.firstTime ?? null,
          lastTime: merged?.lastTime ?? null,
        };
      });
      return { sensor: item.sensor, device: deviceFor(item), points };
    });
  return { selection, fetchedAt: history.fetchedAt, intervalMilliseconds, series };
}

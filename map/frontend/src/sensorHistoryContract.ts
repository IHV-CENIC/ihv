/** Validate the bounded public history contract shared by transport and aggregation. */

export type SensorHistorySelection = {
  measurement: string;
  start: string;
  stop: string;
};

/** Approved inventory fields of one alias from the sensor list, or null without them. */
export type SensorIdentity = {
  device_name: string | null;
  block: string | null;
  label: string | null;
};

/** Mergeable statistics of the readings of one alias in one or more whole intervals. */
export type SensorSummary = {
  count: number;
  mean: number;
  min: number;
  max: number;
  /** Source times of the first and last reading, with their full precision and offset. */
  firstTime: string;
  lastTime: string;
  /** The last reading. At an equal time the API puts the larger value last. */
  lastValue: number;
};

/** One interval with at least one reading. It starts a whole number of intervals after the
 * window start. */
export type SensorSummaryBucket = SensorSummary & { start: string };

/** The non-empty intervals of one alias in time order, with its inventory fields. */
export type SensorSeries = SensorIdentity & { sensor: string; buckets: SensorSummaryBucket[] };

/** Interval summaries of one measurement and window. */
export type SensorHistory = {
  selection: SensorHistorySelection;
  intervalSeconds: number;
  series: SensorSeries[];
  fetchedAt: string;
};

/** The longest interval of the public summaries endpoint. */
export const MAX_INTERVAL_SECONDS = 24 * 60 * 60;
const MIN_INTERVAL_SECONDS = 60;
// The endpoint returns at most this many intervals of one alias.
const MAX_INTERVALS = 10_000;
export const MEASUREMENT_NAME = /^[a-z][a-z0-9_]{0,79}$/;
const DAY = 24 * 60 * 60 * 1000;
const ALIAS = /^sensor-[0-9a-f]{24}$/;
// The inventory holds a few dozen devices, so a longer list is not a valid response.
const MAX_SENSORS = 1000;
// PurpleAir and unmatched devices have no list entry, as the public API documents.
const UNKNOWN_SENSOR: SensorIdentity = { device_name: null, block: null, label: null };
// Visible text only: no control or bidirectional-override characters and not only spaces.
const INVENTORY_TEXT =
  /^(?=.*\S)[^\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]{1,120}$/;

/** Keep one display-only inventory field, or null when it is absent or not plain text. */
function inventoryText(value: unknown): string | null {
  return typeof value === "string" && INVENTORY_TEXT.test(value) ? value : null;
}

/** Keep the display fields of one object. A bad field only loses its label, not the item. */
function inventoryFields(value: Record<string, unknown>): SensorIdentity {
  return {
    device_name: inventoryText(value.device_name),
    block: inventoryText(value.block),
    label: inventoryText(value.label),
  };
}

/** Return epoch milliseconds for a valid source timestamp, or NaN. */
export function sensorHistoryTimestamp(value: unknown): number {
  if (typeof value !== "string") return NaN;
  const parts =
    /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})$/.exec(
      value,
    );
  if (!parts) return NaN;
  const [year, month, day, hour, minute, second] = parts.slice(1).map(Number);
  const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  if (
    year < 1 ||
    month < 1 ||
    month > 12 ||
    day < 1 ||
    day > days[month - 1] ||
    hour > 23 ||
    minute > 59 ||
    second > 59
  )
    return NaN;
  return Date.parse(value);
}

/** Order source times at full precision. Date values stop at milliseconds. */
function nanoseconds(time: string): bigint {
  const fraction = /\.(\d{1,9})/.exec(time)?.[1] ?? "";
  return (
    BigInt(sensorHistoryTimestamp(time)) * 1_000_000n +
    BigInt(fraction.padEnd(9, "0").slice(3))
  );
}

/** Validate and normalize one bounded measurement window. */
export function normalizeSensorHistorySelection(
  input: SensorHistorySelection,
): SensorHistorySelection {
  const start = sensorHistoryTimestamp(input.start);
  const stop = sensorHistoryTimestamp(input.stop);
  if (
    typeof input.measurement !== "string" ||
    !MEASUREMENT_NAME.test(input.measurement) ||
    !Number.isFinite(start) ||
    !Number.isFinite(stop) ||
    stop <= start ||
    stop - start > 31 * DAY
  ) {
    throw new Error("Select a measurement and a time window of at most 31 days.");
  }
  // Browser controls use millisecond boundaries. Preserve source reading strings separately.
  return {
    measurement: input.measurement,
    start: new Date(start).toISOString(),
    stop: new Date(stop).toISOString(),
  };
}

/** Require an object-shaped public response value. */
export function sensorHistoryObject(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("The sensor response is invalid.");
  }
  return value as Record<string, unknown>;
}

/** Validate the public sensor list and key its display fields by alias. */
export function sensorIdentities(value: unknown): Map<string, SensorIdentity> {
  const sensors = sensorHistoryObject(value).sensors;
  if (!Array.isArray(sensors) || sensors.length > MAX_SENSORS) {
    throw new Error("The sensor list is invalid.");
  }
  const result = new Map<string, SensorIdentity>();
  for (const item of sensors) {
    const entry = sensorHistoryObject(item);
    if (
      typeof entry.sensor !== "string" ||
      !ALIAS.test(entry.sensor) ||
      result.has(entry.sensor)
    ) {
      throw new Error("The sensor list is invalid.");
    }
    result.set(entry.sensor, inventoryFields(entry));
  }
  return result;
}

/** Reject an interval that the API does not accept for this window. */
export function checkSummaryInterval(
  selection: SensorHistorySelection,
  intervalSeconds: number,
): void {
  const span =
    sensorHistoryTimestamp(selection.stop) - sensorHistoryTimestamp(selection.start);
  if (
    !Number.isSafeInteger(intervalSeconds) ||
    intervalSeconds < MIN_INTERVAL_SECONDS ||
    intervalSeconds > MAX_INTERVAL_SECONDS
  ) {
    throw new Error("Select an interval of 1 minute to 1 day.");
  }
  if (Math.ceil(span / (intervalSeconds * 1000)) > MAX_INTERVALS) {
    throw new Error("Select a longer interval or a shorter window.");
  }
}

const invalidSummary = () => new Error("The sensor response contains an invalid summary.");

/** Return a finite number, or throw for an invalid summary. */
function finite(value: unknown): number {
  if (typeof value !== "number" || !Number.isFinite(value)) throw invalidSummary();
  return value;
}

/** Validate one API interval of the window and copy only its public fields. */
function summaryBucket(
  value: unknown,
  windowStart: number,
  windowStop: number,
  intervalMilliseconds: number,
): SensorSummaryBucket {
  const item = sensorHistoryObject(value);
  const start = sensorHistoryTimestamp(item.start);
  const stop = Math.min(windowStop, start + intervalMilliseconds);
  const first = sensorHistoryTimestamp(item.first_time);
  const last = sensorHistoryTimestamp(item.last_time);
  const [mean, min, max, lastValue] = [item.mean, item.min, item.max, item.last_value].map(
    finite,
  );
  if (
    (start - windowStart) % intervalMilliseconds !== 0 ||
    start < windowStart ||
    start >= windowStop ||
    !Number.isSafeInteger(item.count) ||
    (item.count as number) < 1 ||
    min > max ||
    lastValue < min ||
    lastValue > max ||
    !(first >= start && last < stop) ||
    nanoseconds(item.first_time as string) > nanoseconds(item.last_time as string)
  ) {
    throw invalidSummary();
  }
  return {
    start: item.start as string,
    count: item.count as number,
    mean,
    min,
    max,
    firstTime: item.first_time as string,
    lastTime: item.last_time as string,
    lastValue,
  };
}

/**
 * Validate one summaries response of the requested window and interval.
 *
 * Each alias takes its display fields only from the sensor list, never from the response.
 */
export function sensorSummaryHistory(
  value: unknown,
  selection: SensorHistorySelection,
  intervalSeconds: number,
  identities: ReadonlyMap<string, SensorIdentity>,
  fetchedAt: string,
): SensorHistory {
  const body = sensorHistoryObject(value);
  const windowStart = sensorHistoryTimestamp(selection.start);
  const windowStop = sensorHistoryTimestamp(selection.stop);
  if (
    body.source !== "influxdb-standby" ||
    body.measurement !== selection.measurement ||
    sensorHistoryTimestamp(body.start) !== windowStart ||
    sensorHistoryTimestamp(body.stop) !== windowStop ||
    body.interval_seconds !== intervalSeconds ||
    !Array.isArray(body.series) ||
    body.series.length > MAX_SENSORS
  ) {
    throw new Error("The sensor response does not match the selected window.");
  }
  const seen = new Set<string>();
  const series = body.series.map((value: unknown): SensorSeries => {
    const item = sensorHistoryObject(value);
    const sensor = item.sensor;
    if (
      typeof sensor !== "string" ||
      !ALIAS.test(sensor) ||
      seen.has(sensor) ||
      !Array.isArray(item.buckets) ||
      !item.buckets.length
    ) {
      throw invalidSummary();
    }
    seen.add(sensor);
    const buckets = item.buckets.map((bucket: unknown) =>
      summaryBucket(bucket, windowStart, windowStop, intervalSeconds * 1000),
    );
    // Intervals arrive in time order, each at most once.
    const starts = buckets.map(({ start }) => sensorHistoryTimestamp(start));
    if (starts.some((start, i) => i && start <= starts[i - 1])) throw invalidSummary();
    return { sensor, ...(identities.get(sensor) ?? UNKNOWN_SENSOR), buckets };
  });
  return { selection, intervalSeconds, series, fetchedAt };
}

/** Validate the bounded public history contract shared by transport and aggregation. */

export type SensorHistorySelection = {
  measurement: string;
  start: string;
  stop: string;
};

export type SensorReading = {
  time: string;
  sensor: string;
  measurement: string;
  value: number;
};

export type SensorHistory = {
  selection: SensorHistorySelection;
  readings: SensorReading[];
  fetchedAt: string;
  pages: number;
  nextOffset: number | null;
};

/** Maximum readings in one anonymous API page. */
export const PAGE_SIZE = 5000;
/** Maximum serialized pages retained in one history result. */
export const MAX_PAGES = 4;
export const MEASUREMENT_NAME = /^[a-z][a-z0-9_]{0,79}$/;
const DAY = 24 * 60 * 60 * 1000;
const ALIAS = /^sensor-[0-9a-f]{24}$/;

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

/** Validate one source reading and retain only its public fields. */
export function validateSensorReading(
  value: unknown,
  selection: SensorHistorySelection,
): SensorReading {
  const row = sensorHistoryObject(value);
  const time = sensorHistoryTimestamp(row.time);
  if (
    typeof row.sensor !== "string" ||
    !ALIAS.test(row.sensor) ||
    row.measurement !== selection.measurement ||
    !Number.isFinite(time) ||
    time < sensorHistoryTimestamp(selection.start) ||
    time >= sensorHistoryTimestamp(selection.stop) ||
    typeof row.value !== "number" ||
    !Number.isFinite(row.value)
  ) {
    throw new Error("The sensor response contains an invalid reading.");
  }
  // Copy only the public contract, even if a future server adds other fields.
  return {
    time: row.time as string,
    sensor: row.sensor,
    measurement: selection.measurement,
    value: row.value,
  };
}

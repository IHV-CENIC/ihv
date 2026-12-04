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
  /** Approved inventory fields joined from the public sensor list; null when it has none. */
  device_name: string | null;
  block: string | null;
  label: string | null;
};

/** Display fields of one public sensor alias. */
export type SensorIdentity = Pick<SensorReading, "device_name" | "block" | "label">;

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
    ...inventoryFields(row),
  };
}

/** Validate one API reading and take its display fields only from the sensor list. */
export function validateApiReading(
  value: unknown,
  selection: SensorHistorySelection,
  identities: ReadonlyMap<string, SensorIdentity>,
): SensorReading {
  const row = sensorHistoryObject(value);
  const identity = identities.get(row.sensor as string) ?? UNKNOWN_SENSOR;
  return validateSensorReading({ ...row, ...identity }, selection);
}

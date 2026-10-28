/** Read bounded, anonymous sensor history without exposing Influx queries or credentials. */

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

export type AggregatedSensorHistory = Omit<SensorHistory, "readings"> & {
  intervalMilliseconds: number;
  partial: boolean;
  series: { sensor: string; points: SensorHistoryBucket[] }[];
};

const API = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1";
const PAGE_SIZE = 5000;
const MAX_PAGES = 4;
const MAX_BYTES = 2 * 1024 * 1024;
const CACHE_MILLISECONDS = 60_000;
const CACHE_ENTRIES = 8;
const DAY = 24 * 60 * 60 * 1000;
const NAME = /^[a-z][a-z0-9_]{0,79}$/;
const ALIAS = /^sensor-[0-9a-f]{24}$/;

function timestamp(value: unknown): number {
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

function selectionFor(input: SensorHistorySelection): SensorHistorySelection {
  const start = timestamp(input.start);
  const stop = timestamp(input.stop);
  if (
    typeof input.measurement !== "string" ||
    !NAME.test(input.measurement) ||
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

function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("The sensor response is invalid.");
  }
  return value as Record<string, unknown>;
}

async function boundedJson(response: Response): Promise<unknown> {
  const reader = response.body?.getReader();
  if (!reader) throw new Error("The sensor response is empty.");
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_BYTES) {
        await reader.cancel();
        throw new Error("The sensor response exceeds the size limit.");
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.length;
  }
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw new Error("The sensor response is invalid.");
  }
}

function pageFor(
  value: unknown,
  selection: SensorHistorySelection,
  offset: number,
): { readings: SensorReading[]; nextOffset: number | null } {
  const page = object(value);
  const start = timestamp(selection.start);
  const stop = timestamp(selection.stop);
  if (
    page.source !== "influxdb-standby" ||
    page.measurement !== selection.measurement ||
    timestamp(page.start) !== start ||
    timestamp(page.stop) !== stop ||
    page.limit !== PAGE_SIZE ||
    page.offset !== offset ||
    !Array.isArray(page.readings) ||
    page.readings.length > PAGE_SIZE ||
    (page.next_offset !== null && page.next_offset !== offset + PAGE_SIZE)
  ) {
    throw new Error("The sensor response does not match the selected window.");
  }
  const readings = page.readings.map((value: unknown) => readingFor(value, selection));
  return { readings, nextOffset: page.next_offset as number | null };
}

function readingFor(value: unknown, selection: SensorHistorySelection): SensorReading {
  const row = object(value);
  const time = timestamp(row.time);
  if (
    typeof row.sensor !== "string" ||
    !ALIAS.test(row.sensor) ||
    row.measurement !== selection.measurement ||
    !Number.isFinite(time) ||
    time < timestamp(selection.start) ||
    time >= timestamp(selection.stop) ||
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

function nanoseconds(time: string): bigint {
  const fraction = /\.(\d{1,9})/.exec(time)?.[1] ?? "";
  return BigInt(timestamp(time)) * 1_000_000n + BigInt(fraction.padEnd(9, "0").slice(3));
}

/** Summarize each alias in fixed buckets; empty buckets stay null and history stays partial. */
export function aggregateSensorHistory(
  history: SensorHistory,
  intervalMilliseconds: number,
): AggregatedSensorHistory {
  const selection = selectionFor(history.selection);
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
    !Number.isFinite(timestamp(history.fetchedAt))
  ) {
    throw new Error("The sensor history is invalid.");
  }
  const start = timestamp(selection.start);
  const stop = timestamp(selection.stop);
  const bucketCount = Math.ceil((stop - start) / intervalMilliseconds);
  const bySensor = new Map<string, SensorReading[]>();
  for (const value of history.readings) {
    const row = readingFor(value, selection);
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
        buckets[Math.floor((timestamp(row.time) - start) / intervalMilliseconds)].push(row);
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
      return { sensor, points };
    });
  return {
    selection,
    fetchedAt: history.fetchedAt,
    pages: history.pages,
    nextOffset: history.nextOffset,
    intervalMilliseconds,
    partial: history.nextOffset !== null,
    series,
  };
}

/** Own fixed-window pagination, cancellation, validation and the bounded success cache. */
export class SensorHistoryClient {
  private readonly request: typeof fetch;
  private readonly now: () => number;
  private readonly cache = new Map<string, { expires: number; history: SensorHistory }>();

  constructor(request: typeof fetch = fetch, now: () => number = Date.now) {
    this.request = request;
    this.now = now;
  }

  private async get(path: string, signal: AbortSignal): Promise<unknown> {
    let response: Response;
    try {
      const request = this.request;
      response = await request(`${API}/${path}`, {
        method: "GET",
        credentials: "omit",
        redirect: "error",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal,
      });
    } catch {
      signal.throwIfAborted();
      throw new Error("Sensor history is unavailable.");
    }
    signal.throwIfAborted();
    if (response.status === 429) throw new Error("Sensor history is busy. Try again later.");
    if (!response.ok) throw new Error("Sensor history is unavailable.");
    try {
      const value = await boundedJson(response);
      signal.throwIfAborted();
      return value;
    } catch {
      signal.throwIfAborted();
      throw new Error("The sensor response could not be read.");
    }
  }

  /** Discover only the measurement names approved by the existing public API. */
  async measurements(signal?: AbortSignal): Promise<string[]> {
    signal?.throwIfAborted();
    const deadline = AbortSignal.timeout(60_000);
    const body = object(
      await this.get("measurements", signal ? AbortSignal.any([signal, deadline]) : deadline),
    );
    const values = body.measurements;
    if (
      !Array.isArray(values) ||
      values.length > 128 ||
      values.some((value) => typeof value !== "string" || !NAME.test(value)) ||
      new Set(values).size !== values.length
    ) {
      throw new Error("The sensor measurement list is invalid.");
    }
    return [...values];
  }

  /** Read up to four serialized pages; a non-null nextOffset means partial history. */
  async read(input: SensorHistorySelection, signal?: AbortSignal): Promise<SensorHistory> {
    signal?.throwIfAborted();
    const selection = selectionFor(input);
    const key = JSON.stringify(selection);
    const cached = this.cache.get(key);
    if (cached && cached.expires > this.now()) {
      this.cache.delete(key);
      this.cache.set(key, cached);
      return structuredClone(cached.history);
    }
    this.cache.delete(key);
    const deadline = AbortSignal.timeout(60_000);
    const requestSignal = signal ? AbortSignal.any([signal, deadline]) : deadline;
    const readings: SensorReading[] = [];
    let pages = 0;
    let nextOffset: number | null = 0;
    while (nextOffset !== null && pages < MAX_PAGES) {
      requestSignal.throwIfAborted();
      const params = new URLSearchParams({
        ...selection,
        limit: String(PAGE_SIZE),
        offset: String(nextOffset),
      });
      const page = pageFor(
        await this.get(`readings?${params}`, requestSignal),
        selection,
        nextOffset,
      );
      readings.push(...page.readings);
      nextOffset = page.nextOffset;
      pages += 1;
    }
    requestSignal.throwIfAborted();
    const history = {
      selection,
      readings,
      pages,
      nextOffset,
      fetchedAt: new Date(this.now()).toISOString(),
    };
    this.cache.set(key, { history, expires: this.now() + CACHE_MILLISECONDS });
    if (this.cache.size > CACHE_ENTRIES) this.cache.delete(this.cache.keys().next().value!);
    return structuredClone(history);
  }
}

/** Read bounded anonymous history with pagination, cancellation and a success cache. */

import {
  MAX_PAGES,
  PAGE_SIZE,
  MEASUREMENT_NAME,
  normalizeSensorHistorySelection,
  sensorHistoryObject,
  sensorHistoryTimestamp,
  sensorIdentities,
  validateApiReading,
  type SensorHistory,
  type SensorHistorySelection,
  type SensorIdentity,
  type SensorReading,
} from "./sensorHistoryContract.ts";

const API = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1";
// A full page without inventory metadata is about 0.7 MB.
const MAX_BYTES = 2 * 1024 * 1024;
const CACHE_MILLISECONDS = 60_000;
const CACHE_ENTRIES = 8;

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
  identities: ReadonlyMap<string, SensorIdentity>,
): { readings: SensorReading[]; nextOffset: number | null } {
  const page = sensorHistoryObject(value);
  const start = sensorHistoryTimestamp(selection.start);
  const stop = sensorHistoryTimestamp(selection.stop);
  if (
    page.source !== "influxdb-standby" ||
    page.measurement !== selection.measurement ||
    sensorHistoryTimestamp(page.start) !== start ||
    sensorHistoryTimestamp(page.stop) !== stop ||
    page.limit !== PAGE_SIZE ||
    page.offset !== offset ||
    !Array.isArray(page.readings) ||
    page.readings.length > PAGE_SIZE ||
    (page.next_offset !== null && page.next_offset !== offset + PAGE_SIZE)
  ) {
    throw new Error("The sensor response does not match the selected window.");
  }
  const readings = page.readings.map((value: unknown) =>
    validateApiReading(value, selection, identities),
  );
  return { readings, nextOffset: page.next_offset as number | null };
}

/** Own fixed-window pagination, cancellation, validation and the bounded success cache. */
export class SensorHistoryClient {
  private readonly request: typeof fetch;
  private readonly now: () => number;
  private readonly cache = new Map<string, { expires: number; history: SensorHistory }>();
  // The sensor list changes only when the API deploys, so keep the first valid copy.
  private sensors: Map<string, SensorIdentity> | null = null;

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
    const body = sensorHistoryObject(
      await this.get("measurements", signal ? AbortSignal.any([signal, deadline]) : deadline),
    );
    const values = body.measurements;
    if (
      !Array.isArray(values) ||
      values.length > 128 ||
      values.some((value) => typeof value !== "string" || !MEASUREMENT_NAME.test(value)) ||
      new Set(values).size !== values.length
    ) {
      throw new Error("The sensor measurement list is invalid.");
    }
    return [...values];
  }

  private async identities(signal: AbortSignal): Promise<ReadonlyMap<string, SensorIdentity>> {
    this.sensors ??= sensorIdentities(await this.get("sensors", signal));
    return this.sensors;
  }

  /** Return the inventory fields of each public alias. The page reads the list only once. */
  async sensorList(signal?: AbortSignal): Promise<ReadonlyMap<string, SensorIdentity>> {
    signal?.throwIfAborted();
    const deadline = AbortSignal.timeout(60_000);
    return this.identities(signal ? AbortSignal.any([signal, deadline]) : deadline);
  }

  /** Read up to four serialized pages; a non-null nextOffset means partial history. */
  async read(input: SensorHistorySelection, signal?: AbortSignal): Promise<SensorHistory> {
    signal?.throwIfAborted();
    const selection = normalizeSensorHistorySelection(input);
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
    const identities = await this.identities(requestSignal);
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
        identities,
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

/** One client for the page, so the chart and the marker overlay share the cache and sensor list. */
export const sensorHistoryClient = new SensorHistoryClient();

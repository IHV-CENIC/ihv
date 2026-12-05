/** Read bounded anonymous interval summaries with cancellation and a success cache. */

import {
  MEASUREMENT_NAME,
  checkSummaryInterval,
  normalizeSensorHistorySelection,
  sensorHistoryObject,
  sensorIdentities,
  sensorSummaryHistory,
  type SensorHistory,
  type SensorHistorySelection,
  type SensorIdentity,
} from "./sensorHistoryContract.ts";

const API = "https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1";
// A response at the chart interval with more than 20,000 intervals cannot be charted. In the
// API format each interval takes at most about 300 bytes.
const MAX_BYTES = 8 * 1024 * 1024;
const CACHE_MILLISECONDS = 60_000;
const CACHE_ENTRIES = 8;

/** A cached summary of one window. `windowKey` names the window without its interval. */
type CacheEntry = { windowKey: string; expires: number; history: SensorHistory };

/** A response above the size limit. Its message names the change that makes it smaller. */
class ResponseTooLarge extends Error {
  constructor() {
    super("The sensor response is too large. Select a longer interval or a shorter window.");
  }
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
        throw new ResponseTooLarge();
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

/** Own summary requests, cancellation, validation and the bounded success cache. */
export class SensorHistoryClient {
  private readonly request: typeof fetch;
  private readonly now: () => number;
  // Keyed by window and interval. A finer copy of a window can answer a coarser request.
  private readonly cache = new Map<string, CacheEntry>();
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
    } catch (failure) {
      signal.throwIfAborted();
      if (failure instanceof ResponseTooLarge) throw failure;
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

  /** Return a cached copy whose interval divides the requested one, the coarsest first. */
  private cached(windowKey: string, intervalSeconds: number): SensorHistory | null {
    for (const [key, entry] of this.cache)
      if (entry.expires <= this.now()) this.cache.delete(key);
    const [best] = [...this.cache]
      .filter(
        ([, entry]) =>
          entry.windowKey === windowKey &&
          intervalSeconds % entry.history.intervalSeconds === 0,
      )
      .sort(([, a], [, b]) => b.history.intervalSeconds - a.history.intervalSeconds);
    if (!best) return null;
    // Move the hit to the end, so eviction removes the least recently used entry.
    this.cache.delete(best[0]);
    this.cache.set(...best);
    return structuredClone(best[1].history);
  }

  /**
   * Read the summaries of one window in intervals that divide the requested interval.
   *
   * A cached copy at a finer interval of the same window answers without a request, so the
   * result interval can be finer than the request. Callers merge the intervals they need.
   */
  async summaries(
    input: SensorHistorySelection,
    intervalSeconds: number,
    signal?: AbortSignal,
  ): Promise<SensorHistory> {
    signal?.throwIfAborted();
    const selection = normalizeSensorHistorySelection(input);
    checkSummaryInterval(selection, intervalSeconds);
    const windowKey = JSON.stringify(selection);
    const cached = this.cached(windowKey, intervalSeconds);
    if (cached) return cached;
    const deadline = AbortSignal.timeout(60_000);
    const requestSignal = signal ? AbortSignal.any([signal, deadline]) : deadline;
    const identities = await this.identities(requestSignal);
    const params = new URLSearchParams({
      ...selection,
      interval_seconds: String(intervalSeconds),
    });
    const body = await this.get(`summaries?${params}`, requestSignal);
    const history = sensorSummaryHistory(
      body,
      selection,
      intervalSeconds,
      identities,
      new Date(this.now()).toISOString(),
    );
    requestSignal.throwIfAborted();
    this.cache.set(JSON.stringify([selection, intervalSeconds]), {
      windowKey,
      history,
      expires: this.now() + CACHE_MILLISECONDS,
    });
    if (this.cache.size > CACHE_ENTRIES) this.cache.delete(this.cache.keys().next().value!);
    return structuredClone(history);
  }
}

/** One client for the page, so the chart and the marker overlay share the cache and sensor list. */
export const sensorHistoryClient = new SensorHistoryClient();

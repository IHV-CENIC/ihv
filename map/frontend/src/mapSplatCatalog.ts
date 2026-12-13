/** Read published splats from the shared viewer catalog and link each one to the viewer. */

/** Viewer page that the splat review Ingress serves on the Map hostname. */
export const SPLAT_VIEWER_PATH = "/splats/";

/** ES module that the viewer imports, with one record for each splat. */
export const SPLAT_CATALOG_URL = "/splats/direction-trials.js";

/** One published splat, named by its immutable SHA-256 export. */
export type PublishedSplat = {
  key: string;
  label: string;
  block: string;
  captureDate: string;
  sha256: string;
  viewerUrl: string;
};

type CatalogModule = { directionTrials?: unknown };
type ImportModule = (url: string) => Promise<CatalogModule>;

const PUBLISHED_FILE =
  /^data\/published\/[^/]+\/\d{4}-\d{2}-\d{2}\/[a-z0-9-]+\/([a-f0-9]{64})\/splat\.ply$/;

function text(record: Record<string, unknown>, field: string): string | null {
  const value = record[field];
  return typeof value === "string" && value.trim() ? value : null;
}

/** Return the viewer URL that opens one catalog record. */
export function splatViewerUrl(key: string): string {
  return `${SPLAT_VIEWER_PATH}?model=${encodeURIComponent(key)}`;
}

/**
 * Keep the published records that name a block, a capture date, and a SHA-256 export.
 * Experiments and records with a mutable or malformed file path are left out. The order is
 * by block, then by newest capture date.
 */
export function publishedSplats(trials: unknown): PublishedSplat[] {
  if (!trials || typeof trials !== "object") return [];
  const splats: PublishedSplat[] = [];
  for (const [key, value] of Object.entries(trials)) {
    if (!value || typeof value !== "object") continue;
    const record = value as Record<string, unknown>;
    const block = text(record, "block");
    const captureDate = text(record, "captureDate");
    const sha256 = PUBLISHED_FILE.exec(text(record, "file") ?? "")?.[1];
    if (record.publication !== "published" || !block || !captureDate || !sha256) continue;
    splats.push({
      key,
      label: text(record, "label") ?? key,
      block,
      captureDate,
      sha256,
      viewerUrl: splatViewerUrl(key),
    });
  }
  return splats.sort(
    (left, right) =>
      left.block.localeCompare(right.block) ||
      right.captureDate.localeCompare(left.captureDate) ||
      left.key.localeCompare(right.key),
  );
}

/** Group ordered splats by block, keeping the order of both blocks and splats. */
export function groupSplatsByBlock(splats: PublishedSplat[]): [string, PublishedSplat[]][] {
  const groups = new Map<string, PublishedSplat[]>();
  for (const splat of splats) {
    groups.set(splat.block, [...(groups.get(splat.block) ?? []), splat]);
  }
  return [...groups];
}

/** Import the viewer catalog and return its published splats. Import failures reject. */
export async function loadPublishedSplats(
  importModule: ImportModule = (url) => import(/* @vite-ignore */ url),
): Promise<PublishedSplat[]> {
  const module = await importModule(SPLAT_CATALOG_URL);
  return publishedSplats(module.directionTrials);
}

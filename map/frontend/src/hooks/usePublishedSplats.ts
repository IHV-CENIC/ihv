/** Load the published splats once for the top-bar splat menu. */

import { useEffect, useState } from "react";

import { loadPublishedSplats, type PublishedSplat } from "../mapSplatCatalog";

export type PublishedSplatState =
  | { state: "loading"; splats: [] }
  | { state: "ready"; splats: PublishedSplat[] }
  | { state: "unavailable"; splats: [] };

/** Import the viewer catalog after mount. A missing viewer leaves the menu unavailable. */
export function usePublishedSplats(): PublishedSplatState {
  const [result, setResult] = useState<PublishedSplatState>({ state: "loading", splats: [] });

  useEffect(() => {
    let cancelled = false;
    loadPublishedSplats().then(
      (splats) => {
        if (!cancelled) setResult({ state: "ready", splats });
      },
      () => {
        if (!cancelled) setResult({ state: "unavailable", splats: [] });
      },
    );
    return () => {
      cancelled = true;
    };
  }, []);

  return result;
}

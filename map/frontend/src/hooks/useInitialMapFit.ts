/** Fit the public map once after its first catalog or boundary data becomes available. */

import { useEffect, useRef, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

import { featureBounds } from "../mapFeatureState";
import { boundaryBounds } from "../mapBoundaryGeometry";
import type { Boundary, Dataset } from "../types";

type UseInitialMapFitOptions = {
  boundaries: Boundary[];
  datasets: Dataset[];
  datasetsLoaded: boolean;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
};

/** Fit the first loaded dataset extent, falling back to the vineyard boundary extent. */
export function useInitialMapFit({
  boundaries,
  datasets,
  datasetsLoaded,
  mapReady,
  mapRef,
}: UseInitialMapFitOptions) {
  const fittedToData = useRef(false);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map || fittedToData.current || !datasetsLoaded) return;
    const bounds = datasets.map(({ feature }) => featureBounds(feature)).filter(Boolean) as [
      [number, number],
      [number, number],
    ][];
    if (bounds.length) {
      map.fitBounds(
        [
          [
            Math.min(...bounds.map((item) => item[0][0])),
            Math.min(...bounds.map((item) => item[0][1])),
          ],
          [
            Math.max(...bounds.map((item) => item[1][0])),
            Math.max(...bounds.map((item) => item[1][1])),
          ],
        ],
        { padding: 48, maxZoom: 15, duration: 0 },
      );
      fittedToData.current = true;
    } else if (boundaries.length) {
      const all = boundaries
        .map(({ feature }) => boundaryBounds(feature))
        .filter((extent) => extent.every(Number.isFinite)) as number[][];
      if (all.length) {
        map.fitBounds(
          [
            [
              Math.min(...all.map((extent) => extent[0])),
              Math.min(...all.map((extent) => extent[1])),
            ],
            [
              Math.max(...all.map((extent) => extent[2])),
              Math.max(...all.map((extent) => extent[3])),
            ],
          ],
          { padding: 48, maxZoom: 15, duration: 0 },
        );
        fittedToData.current = true;
      }
    }
  }, [boundaries, datasets, datasetsLoaded, mapReady, mapRef]);
}

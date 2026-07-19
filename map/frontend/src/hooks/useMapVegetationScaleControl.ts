/** Keep the vegetation-index legend fixed beside MapLibre's metric distance scale. */

import { useEffect, useRef, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

class VegetationScaleControl implements MapLibre.IControl {
  private readonly container = document.createElement("div");

  constructor() {
    this.container.className = "maplibregl-ctrl map-vegetation-scale-control";
    this.container.setAttribute("aria-label", "Vegetation index color scale");
    this.container.setAttribute("role", "region");

    const title = document.createElement("strong");
    title.className = "map-vegetation-scale-control-title";
    title.textContent = "Vegetation index";

    const ramp = document.createElement("div");
    ramp.className = "map-vegetation-scale-ramp";
    ramp.setAttribute("aria-hidden", "true");

    const labels = document.createElement("div");
    labels.className = "map-vegetation-scale-labels";
    for (const label of ["Low −1", "0", "High +1"]) {
      const item = document.createElement("span");
      item.textContent = label;
      labels.append(item);
    }

    this.container.append(title, ramp, labels);
  }

  onAdd(): HTMLElement {
    return this.container;
  }

  onRemove(): void {
    this.container.remove();
  }

  setVisible(visible: boolean): void {
    this.container.hidden = !visible;
  }
}

type UseMapVegetationScaleControlOptions = {
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  visible: boolean;
};

/** Register the fixed legend after the metric scale, then hide it outside vegetation views. */
export function useMapVegetationScaleControl({
  mapReady,
  mapRef,
  visible,
}: UseMapVegetationScaleControlOptions): void {
  const controlRef = useRef<VegetationScaleControl | null>(null);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;

    const control = new VegetationScaleControl();
    control.setVisible(visible);
    map.addControl(control, "bottom-left");
    controlRef.current = control;
    return () => {
      if (mapRef.current === map && map.hasControl(control)) map.removeControl(control);
      controlRef.current = null;
    };
  }, [mapReady, mapRef]);

  useEffect(() => {
    controlRef.current?.setVisible(visible);
  }, [visible]);
}

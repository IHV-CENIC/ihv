/** Keep the vegetation-index legend fixed beside MapLibre's metric distance scale. */

import { useEffect, useRef, type RefObject } from "react";
import type * as MapLibre from "maplibre-gl";

class VegetationScaleControl implements MapLibre.IControl {
  private readonly container = document.createElement("div");
  private readonly helpButton = document.createElement("button");

  constructor(onOpenHelp: () => void) {
    this.container.className = "maplibregl-ctrl map-vegetation-scale-control";
    this.container.setAttribute("aria-label", "Vegetation index color scale");
    this.container.setAttribute("role", "region");

    const title = document.createElement("div");
    title.className = "map-vegetation-scale-control-title";
    const heading = document.createElement("strong");
    heading.textContent = "Vegetation index";

    this.helpButton.setAttribute("aria-controls", "vegetation-index-help");
    this.helpButton.setAttribute("aria-expanded", "false");
    this.helpButton.setAttribute("aria-haspopup", "dialog");
    this.helpButton.setAttribute("aria-label", "Open vegetation index guide");
    this.helpButton.className = "map-vegetation-scale-help-trigger";
    this.helpButton.textContent = "?";
    this.helpButton.title = "Vegetation index guide";
    this.helpButton.type = "button";
    this.helpButton.addEventListener("click", onOpenHelp);
    title.append(heading, this.helpButton);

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

  setHelpOpen(open: boolean): void {
    this.helpButton.setAttribute("aria-expanded", String(open));
  }
}

type UseMapVegetationScaleControlOptions = {
  helpOpen: boolean;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  onOpenHelp: () => void;
  visible: boolean;
};

/** Register the fixed legend after the metric scale, then hide it outside vegetation views. */
export function useMapVegetationScaleControl({
  helpOpen,
  mapReady,
  mapRef,
  onOpenHelp,
  visible,
}: UseMapVegetationScaleControlOptions): void {
  const controlRef = useRef<VegetationScaleControl | null>(null);

  useEffect(() => {
    const map = mapRef.current;
    if (!mapReady || !map) return;

    const control = new VegetationScaleControl(onOpenHelp);
    control.setVisible(visible);
    control.setHelpOpen(helpOpen);
    map.addControl(control, "bottom-left");
    controlRef.current = control;
    return () => {
      if (mapRef.current === map && map.hasControl(control)) map.removeControl(control);
      controlRef.current = null;
    };
  }, [mapReady, mapRef, onOpenHelp]);

  useEffect(() => {
    controlRef.current?.setVisible(visible);
  }, [visible]);

  useEffect(() => {
    controlRef.current?.setHelpOpen(helpOpen);
  }, [helpOpen]);
}

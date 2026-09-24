/** Persist map-layer visibility and opacity independently of catalog selection. */

import { useEffect, useState } from "react";

type LayerDisplay = {
  visible: Record<string, boolean>;
  opacity: Record<string, number>;
};

const STORAGE_KEY = "ihv-active-layer-display-v1";

function initialDisplay(): LayerDisplay {
  try {
    const saved = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "null");
    return {
      visible: saved?.visible && typeof saved.visible === "object" ? saved.visible : {},
      opacity: saved?.opacity && typeof saved.opacity === "object" ? saved.opacity : {},
    };
  } catch {
    return { visible: {}, opacity: {} };
  }
}

/** Keep hidden imagery selected so its row remains available in Active Layers. */
export function useActiveLayerDisplay() {
  const [display, setDisplay] = useState(initialDisplay);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(display));
    } catch {
      // Disabled browser storage should not block map controls.
    }
  }, [display]);

  return {
    isVisible: (id: string) => display.visible[id] !== false,
    opacity: (id: string) => {
      const value = display.opacity[id];
      return Number.isInteger(value) && value >= 10 && value <= 100 && value % 10 === 0
        ? value
        : 100;
    },
    setVisibility: (id: string, visible: boolean) =>
      setDisplay((current) => ({
        ...current,
        visible: { ...current.visible, [id]: visible },
      })),
    setManyVisible: (ids: string[], operation: "all" | "none" | "invert") =>
      setDisplay((current) => {
        const visible = { ...current.visible };
        for (const id of ids) {
          visible[id] =
            operation === "all" ? true : operation === "none" ? false : visible[id] === false;
        }
        return { ...current, visible };
      }),
    setOpacity: (id: string, value: number) =>
      setDisplay((current) => ({ ...current, opacity: { ...current.opacity, [id]: value } })),
  };
}

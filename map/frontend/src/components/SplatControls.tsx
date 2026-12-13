/** Top-bar menu that opens each published splat in the shared 3D viewer. */

import type { Dispatch, SetStateAction } from "react";
import { BoxIcon } from "lucide-react";

import { usePublishedSplats } from "../hooks/usePublishedSplats";
import { groupSplatsByBlock } from "../mapSplatCatalog";
import { MapControlPanel } from "./MapControlPanel";

type SplatControlsProps = {
  disclosures: Record<string, boolean>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
};

/** List published splats by block. Each link opens the viewer in a new tab. */
export function SplatControls({ disclosures, setDisclosures }: SplatControlsProps) {
  const { splats, state } = usePublishedSplats();
  const message =
    state === "loading"
      ? "Loading published splats…"
      : state === "unavailable"
        ? "The 3D viewer catalog is unavailable."
        : splats.length === 0
          ? "No published splats yet."
          : null;

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <span className="accordion-title">
          <span>3D splats</span>
          <span className="count" aria-live="polite">
            {splats.length}
          </span>
        </span>
      }
      panelId="panel:splats"
      setDisclosures={setDisclosures}
    >
      {message ? <p className="splat-status">{message}</p> : null}
      <div className="splat-list">
        {groupSplatsByBlock(splats).map(([block, items]) => (
          <section aria-label={`${block} splats`} className="splat-group" key={block}>
            <h3 className="splat-group-heading">{block}</h3>
            {items.map((splat) => (
              <a
                className="splat-link"
                href={splat.viewerUrl}
                key={splat.key}
                rel="noopener"
                target="_blank"
                title={`SHA-256 ${splat.sha256}`}
              >
                <BoxIcon aria-hidden="true" />
                <span className="splat-link-text">
                  <span>{splat.captureDate}</span>
                  <span className="splat-link-label">{splat.label}</span>
                </span>
              </a>
            ))}
          </section>
        ))}
      </div>
    </MapControlPanel>
  );
}

/** Top-bar composition for imagery selection and active-layer draw-order controls. */

import type { Dispatch, SetStateAction } from "react";

import type { Dataset } from "../types";
import { ActiveLayerStack } from "./ActiveLayerStack";
import { DatasetSelectionList } from "./DatasetSelectionList";
import { FeatureSelectionActions } from "./FeatureSelectionActions";
import { MapControlPanel } from "./MapControlPanel";

type ImageryControlsProps = {
  datasets: Dataset[];
  disclosures: Record<string, boolean>;
  setDatasets: Dispatch<SetStateAction<Dataset[]>>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  status: { message: string; state: "ready" | "error" };
};

/** Compose catalog selection and draw-order owners inside the public imagery menu. */
export function ImageryControls({
  datasets,
  disclosures,
  setDatasets,
  setDisclosures,
  status,
}: ImageryControlsProps) {
  const selectedDatasetCount = datasets.filter(({ enabled }) => enabled).length;

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <>
          <span className="accordion-title">Imagery layers</span>
          <span className="count" aria-live="polite">
            {selectedDatasetCount}/{datasets.length}
          </span>
        </>
      }
      panelId="panel:imagery"
      setDisclosures={setDisclosures}
    >
      <p className="status" data-state={status.state} role="status">
        {status.message}
      </p>
      <FeatureSelectionActions
        ariaLabel="Imagery selection actions"
        className="imagery-selection-actions"
        onAll={() =>
          setDatasets((current) => current.map((dataset) => ({ ...dataset, enabled: true })))
        }
        onInvert={() =>
          setDatasets((current) =>
            current.map((dataset) => ({ ...dataset, enabled: !dataset.enabled })),
          )
        }
        onNone={() =>
          setDatasets((current) => current.map((dataset) => ({ ...dataset, enabled: false })))
        }
      />
      {datasets.length ? (
        <div className="dataset-groups">
          <ActiveLayerStack datasets={datasets} setDatasets={setDatasets} />
          <DatasetSelectionList
            datasets={datasets}
            disclosures={disclosures}
            setDatasets={setDatasets}
            setDisclosures={setDisclosures}
          />
        </div>
      ) : (
        <p className="empty-state">No browser-loadable raster assets are registered yet.</p>
      )}
    </MapControlPanel>
  );
}

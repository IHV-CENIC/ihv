/** Top-bar controls for enabling individual vineyard and UGCS boundary features. */

import type { Dispatch, SetStateAction } from "react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";

import { UGCS_BOUNDARY_NAMES } from "../mapBoundaryPresentation";
import type { Boundary } from "../types";
import { FeatureSelectionActions } from "./FeatureSelectionActions";
import { disclosureAccordion, MapControlPanel } from "./MapControlPanel";

type BoundaryControlsProps = {
  boundaries: Boundary[];
  disclosures: Record<string, boolean>;
  setBoundaries: Dispatch<SetStateAction<Boundary[]>>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
};

function boundaryControlId(boundary: Boundary) {
  return `boundary-${String(boundary.feature.id).replace(/[^a-z0-9_-]/gi, "-")}`;
}

/** Manage visibility for the static boundary source without changing its canonical GeoJSON. */
export function BoundaryControls({
  boundaries,
  disclosures,
  setBoundaries,
  setDisclosures,
}: BoundaryControlsProps) {
  const ugcsBoundaries = boundaries.filter(({ feature }) =>
    UGCS_BOUNDARY_NAMES.has(feature.properties.boundary_name),
  );
  const regularBoundaries = boundaries.filter(
    ({ feature }) => !UGCS_BOUNDARY_NAMES.has(feature.properties.boundary_name),
  );
  const updateBoundary = (boundary: Boundary, enabled: boolean) => {
    setBoundaries((current) =>
      current.map((item) =>
        item.feature.id === boundary.feature.id ? { ...item, enabled } : item,
      ),
    );
  };
  const controls = (items: Boundary[]) =>
    items.map((boundary) => {
      const controlId = boundaryControlId(boundary);
      return (
        <Label
          className="boundary-control"
          htmlFor={controlId}
          key={String(boundary.feature.id)}
        >
          <Checkbox
            checked={boundary.enabled}
            id={controlId}
            onCheckedChange={(checked) => updateBoundary(boundary, checked === true)}
          />
          <span>
            {boundary.feature.properties.display_name ||
              boundary.feature.properties.boundary_name}
          </span>
        </Label>
      );
    });

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <span className="accordion-title">
          <span>Boundaries</span>
          <span className="count" aria-live="polite">
            {boundaries.filter(({ enabled }) => enabled).length}/{boundaries.length}
          </span>
        </span>
      }
      panelId="panel:boundaries"
      setDisclosures={setDisclosures}
    >
      <FeatureSelectionActions
        ariaLabel="Boundary selection actions"
        className="boundary-selection-actions"
        onAll={() =>
          setBoundaries((current) => current.map((item) => ({ ...item, enabled: true })))
        }
        onInvert={() =>
          setBoundaries((current) =>
            current.map((item) => ({ ...item, enabled: !item.enabled })),
          )
        }
        onNone={() =>
          setBoundaries((current) => current.map((item) => ({ ...item, enabled: false })))
        }
      />
      <div className="boundary-list">
        {ugcsBoundaries.length ? (
          <Accordion
            className="boundary-subgroup"
            {...disclosureAccordion(disclosures, setDisclosures, "boundary-group:ugcs")}
          >
            <AccordionItem className="border-none" value="boundary-group:ugcs">
              <AccordionTrigger className="hover:no-underline">
                <span className="accordion-title">
                  <span>UGCS</span>
                  <span className="group-count">{ugcsBoundaries.length}</span>
                </span>
              </AccordionTrigger>
              <AccordionContent className="pb-0">
                <div className="boundary-list boundary-subgroup-list">
                  {controls(ugcsBoundaries)}
                </div>
              </AccordionContent>
            </AccordionItem>
          </Accordion>
        ) : null}
        {controls(regularBoundaries)}
      </div>
    </MapControlPanel>
  );
}

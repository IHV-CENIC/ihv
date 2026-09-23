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

import { isUgcsRouteBoundary } from "../mapBoundaryPresentation";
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
  const ugcsBoundaries = boundaries.filter(({ feature }) => isUgcsRouteBoundary(feature));
  const regularBoundaries = boundaries.filter(({ feature }) => !isUgcsRouteBoundary(feature));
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
        {[
          { key: "ugcs", label: "UGCS", items: ugcsBoundaries },
          { key: "blocks", label: "Blocks", items: regularBoundaries },
        ].map(({ key, label, items }) => {
          if (!items.length) return null;
          const accordionKey = `boundary-group:${key}`;
          const enabledCount = items.filter(({ enabled }) => enabled).length;
          const checked =
            enabledCount === 0
              ? false
              : enabledCount === items.length
                ? true
                : "indeterminate";
          return (
            <Accordion
              className="boundary-subgroup"
              key={key}
              {...disclosureAccordion(disclosures, setDisclosures, accordionKey)}
            >
              <AccordionItem className="border-none" value={accordionKey}>
                <div className="boundary-group-heading">
                  <Checkbox
                    aria-label={`Toggle ${label} boundaries`}
                    checked={checked}
                    onCheckedChange={(value) => {
                      const ids = new Set(items.map(({ feature }) => feature.id));
                      setBoundaries((current) =>
                        current.map((item) =>
                          ids.has(item.feature.id)
                            ? { ...item, enabled: value === true }
                            : item,
                        ),
                      );
                    }}
                  />
                  <AccordionTrigger className="hover:no-underline">
                    <span className="accordion-title">
                      <span>{label}</span>
                      <span className="group-count">
                        {enabledCount}/{items.length}
                      </span>
                    </span>
                  </AccordionTrigger>
                </div>
                <AccordionContent className="pb-0">
                  <div className="boundary-list boundary-subgroup-list">{controls(items)}</div>
                </AccordionContent>
              </AccordionItem>
            </Accordion>
          );
        })}
      </div>
    </MapControlPanel>
  );
}

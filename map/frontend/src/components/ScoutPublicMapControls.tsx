/** Public-map controls for viewing only scout records their owners chose to share. */

import type { Dispatch, RefObject, SetStateAction } from "react";
import type * as MapLibre from "maplibre-gl";

import { Button } from "@/components/ui/button";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

import { useScoutPublicRecords } from "../hooks/useScoutPublicRecords";
import { scoutRecordLabel } from "../scoutRecordPresentation";
import { disclosureAccordion, MapControlPanel } from "./MapControlPanel";
import {
  ScoutRecordFilterFields,
  ScoutRecordList,
  ScoutRecordMedia,
} from "./ScoutRecordBrowser";
import { ScoutRouteContext } from "./ScoutRouteContext";

type ScoutPublicMapControlsProps = {
  disclosures: Record<string, boolean>;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  styleRevision: number;
  visible: boolean;
  setVisible: (visible: boolean) => void;
  opacity: number;
};

/** Show a stable fragment of a voluntarily public ID without implying it is a display name. */
function publicScoutUserLabel(ownerId: string) {
  return `Public scout user ${ownerId.slice(0, 8)}`;
}

/** Filter and inspect public Scout records without invoking any signed-in workspace API. */
export function ScoutPublicMapControls({
  disclosures,
  mapReady,
  mapRef,
  setDisclosures,
  styleRevision,
  visible,
  setVisible,
  opacity,
}: ScoutPublicMapControlsProps) {
  const {
    clearFilters,
    error,
    filters,
    playback,
    records,
    route,
    selected,
    selectRecord,
    showPlayback,
    sources,
    status,
    updateFilter,
  } = useScoutPublicRecords({ mapReady, mapRef, styleRevision, visible, opacity });

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <span className="accordion-title">
          <span>Scout</span>
          <span aria-live="polite" className="count">
            {records.length}
          </span>
        </span>
      }
      panelId="panel:scout"
      setDisclosures={setDisclosures}
    >
      <section aria-labelledby="public-scout-heading" className="public-scout-panel">
        <div className="scout-records-heading">
          <div>
            <h3 id="public-scout-heading">Public Scout layer</h3>
            <p>Shows entries only when their owner explicitly shared them.</p>
          </div>
        </div>
        <Accordion
          {...disclosureAccordion(disclosures, setDisclosures, "scout:filters")}
          className="scout-filter-disclosure"
        >
          <AccordionItem className="border-none" value="scout:filters">
            <AccordionTrigger className="scout-filter-trigger">
              <span>Filters</span>{" "}
              <span className="scout-filter-summary">Visibility and record matching</span>
            </AccordionTrigger>
            <AccordionContent className="scout-filter-content">
              <div className="scout-filter-actions">
                <Label className="layer-control" htmlFor="show-public-scout-records">
                  <Switch
                    checked={visible}
                    id="show-public-scout-records"
                    onCheckedChange={setVisible}
                  />
                  <span>
                    <span className="dataset-name">Show public Scout points</span>
                    <span className="dataset-meta">
                      Severity colors identify each point on the map.
                    </span>
                  </span>
                </Label>
                <Button onClick={clearFilters} type="button" variant="outline">
                  Clear filters
                </Button>
              </div>
              <ScoutRecordFilterFields
                filters={filters}
                onFilterChange={updateFilter}
                sources={sources}
                userFilter={
                  <label className="auth-field">
                    <span>Public user ID</span>
                    <input
                      onChange={(event) => updateFilter("userId", event.target.value)}
                      placeholder="Owner ID"
                      type="text"
                      value={filters.userId}
                    />
                  </label>
                }
              />
            </AccordionContent>
          </AccordionItem>
        </Accordion>
        <p aria-live="polite" className="workspace-status">
          {status}
        </p>
        {error ? <p className="auth-error">{error}</p> : null}
        <div className="scout-record-layout">
          <ScoutRecordList
            onSelect={(record) => void selectRecord(record)}
            records={records}
            selectedEventId={selected?.event_id || null}
          />
          {selected ? (
            <article className="scout-record-detail">
              <h4>{scoutRecordLabel(selected)}</h4>
              <p>{selected.text}</p>
              <p className="workspace-status">
                {selected.latitude.toFixed(6)}, {selected.longitude.toFixed(6)} ·{" "}
                {selected.source || "No source"} · {selected.severity}
              </p>
              <p className="workspace-status">{publicScoutUserLabel(selected.owner_id)}</p>
              {route ? <ScoutRouteContext event={selected} points={route} /> : null}
              <ScoutRecordMedia
                onShowPlayback={(media) => void showPlayback(media)}
                playback={playback}
                record={selected}
              />
            </article>
          ) : null}
        </div>
      </section>
    </MapControlPanel>
  );
}

/** Public-map controls for viewing only scout records their owners chose to share. */

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type Dispatch,
  type RefObject,
  type SetStateAction,
} from "react";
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

import {
  listPublicScoutRecords,
  publicScoutMediaDownload,
  publicScoutRouteContext,
} from "../fieldCaptureScoutApi";
import type {
  ScoutMedia,
  ScoutRecord,
  ScoutRecordFilters,
  ScoutTrackPoint,
} from "../fieldCaptureContracts";
import { useScoutPublicMapLayer } from "../hooks/useScoutPublicMapLayer";
import { disclosureAccordion, MapControlPanel } from "./MapControlPanel";
import {
  ScoutRecordFilterFields,
  ScoutRecordList,
  ScoutRecordMedia,
  scoutRecordSources,
  type ScoutPlayback,
} from "./ScoutRecordBrowser";
import { ScoutRouteContext } from "./ScoutRouteContext";

type ScoutPublicMapControlsProps = {
  disclosures: Record<string, boolean>;
  mapReady: boolean;
  mapRef: RefObject<MapLibre.Map | null>;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  styleRevision: number;
};

const EMPTY_FILTERS: ScoutRecordFilters = {
  dateFrom: "",
  dateTo: "",
  eventType: "",
  severity: "",
  source: "",
  userId: "",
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
}: ScoutPublicMapControlsProps) {
  const [filters, setFilters] = useState<ScoutRecordFilters>(EMPTY_FILTERS);
  const [records, setRecords] = useState<ScoutRecord[]>([]);
  const [selected, setSelected] = useState<ScoutRecord | null>(null);
  const [route, setRoute] = useState<ScoutTrackPoint[] | null>(null);
  const [playback, setPlayback] = useState<ScoutPlayback>(null);
  const [visible, setVisible] = useState(true);
  const [status, setStatus] = useState("Loading public Scout records…");
  const [error, setError] = useState<string | null>(null);
  const selectionVersion = useRef(0);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    setStatus("Loading public Scout records…");
    void listPublicScoutRecords(filters)
      .then(({ events }) => {
        if (cancelled) return;
        setRecords(events);
        setSelected((current) =>
          current ? events.find((event) => event.event_id === current.event_id) || null : null,
        );
        setStatus(
          events.length
            ? `${events.length} public Scout records.`
            : "No public Scout records match.",
        );
      })
      .catch((requestError: unknown) => {
        if (cancelled) return;
        setError(
          requestError instanceof Error
            ? requestError.message
            : "Could not load public Scout records.",
        );
        setStatus("Public Scout records are unavailable.");
      });
    return () => {
      cancelled = true;
    };
  }, [filters]);

  const sources = useMemo(() => scoutRecordSources(records), [records]);

  const selectRecord = useCallback(async (record: ScoutRecord) => {
    const selection = selectionVersion.current + 1;
    selectionVersion.current = selection;
    setSelected(record);
    setPlayback(null);
    setRoute(null);
    setError(null);
    try {
      const points = await publicScoutRouteContext(record.event_id);
      if (selectionVersion.current === selection) setRoute(points);
    } catch (requestError) {
      if (selectionVersion.current !== selection) return;
      setError(
        requestError instanceof Error ? requestError.message : "Could not load route context.",
      );
    }
  }, []);

  useScoutPublicMapLayer({
    events: records,
    mapReady,
    mapRef,
    onSelect: (eventId) => {
      const record = records.find((event) => event.event_id === eventId);
      if (record) void selectRecord(record);
    },
    route,
    styleRevision,
    visible,
  });

  function updateFilter<Key extends keyof ScoutRecordFilters>(
    key: Key,
    value: ScoutRecordFilters[Key],
  ) {
    setFilters((current) => ({ ...current, [key]: value }));
  }

  async function showPlayback(media: ScoutMedia) {
    setError(null);
    try {
      setPlayback({ media, url: await publicScoutMediaDownload(media.media_id) });
    } catch (requestError) {
      setError(
        requestError instanceof Error ? requestError.message : "Could not open this media.",
      );
    }
  }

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
                <Button
                  onClick={() => setFilters(EMPTY_FILTERS)}
                  type="button"
                  variant="outline"
                >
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
              <h4>{selected.event_type.replaceAll("_", " ")}</h4>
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

/** Top-bar controls for selecting static sensor features and their map labels. */

import { useMemo, type Dispatch, type ReactNode, type SetStateAction } from "react";
import { ChartLineIcon } from "lucide-react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

import {
  sensorBlock,
  sensorHistoryFocus,
  sensorName,
  sensorType,
} from "../mapSensorPresentation";
import type { Sensor, SensorGrouping, SensorHistoryFocus } from "../types";
import { FeatureSelectionActions } from "./FeatureSelectionActions";
import { disclosureAccordion, MapControlPanel } from "./MapControlPanel";

type SensorControlsProps = {
  hasChartedDevices: boolean;
  onClearChartedDevices: () => void;
  onOpenHistory: (focus: SensorHistoryFocus | null) => void;
  overlayControls: ReactNode;
  disclosures: Record<string, boolean>;
  sensors: Sensor[];
  grouping: SensorGrouping;
  setGrouping: Dispatch<SetStateAction<SensorGrouping>>;
  sensorsVisible: boolean;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  setSensors: Dispatch<SetStateAction<Sensor[]>>;
  setSensorsVisible: Dispatch<SetStateAction<boolean>>;
};

/** Group sensors by block or type and control their visibility in the map source. */
export function SensorControls({
  hasChartedDevices,
  onClearChartedDevices,
  onOpenHistory,
  overlayControls,
  disclosures,
  sensors,
  grouping,
  setGrouping,
  sensorsVisible,
  setDisclosures,
  setSensors,
  setSensorsVisible,
}: SensorControlsProps) {
  const groupedSensors = useMemo(() => {
    const groups = new Map<string, Sensor[]>();
    for (const sensor of sensors) {
      const block =
        grouping === "type" ? sensorType(sensor.feature) : sensorBlock(sensor.feature);
      groups.set(block, [...(groups.get(block) || []), sensor]);
    }
    return [...groups.entries()].sort(([left], [right]) =>
      left.localeCompare(right, undefined, { numeric: true }),
    );
  }, [sensors, grouping]);
  const selectedSensorCount = sensors.filter(({ enabled }) => enabled).length;
  const updateSensor = (sensor: Sensor, enabled: boolean) => {
    setSensors((current) =>
      current.map((item) =>
        item.feature.id === sensor.feature.id ? { ...item, enabled } : item,
      ),
    );
  };

  return (
    <MapControlPanel
      disclosures={disclosures}
      heading={
        <span className="accordion-title">
          <span>Sensors</span>
          <span className="count" aria-live="polite">
            {selectedSensorCount}/{sensors.length}
          </span>
        </span>
      }
      panelId="panel:sensors"
      setDisclosures={setDisclosures}
    >
      <Button onClick={() => onOpenHistory(null)} type="button" variant="outline">
        Open sensor history
      </Button>
      {hasChartedDevices && (
        <p className="dataset-meta">
          A ring in its chart color marks each charted device on the map.{" "}
          <Button onClick={onClearChartedDevices} size="sm" type="button" variant="link">
            Clear the rings
          </Button>
        </p>
      )}
      <FeatureSelectionActions
        ariaLabel="Sensor selection actions"
        className="sensor-selection-actions"
        onAll={() =>
          setSensors((current) => current.map((item) => ({ ...item, enabled: true })))
        }
        onInvert={() =>
          setSensors((current) => current.map((item) => ({ ...item, enabled: !item.enabled })))
        }
        onNone={() =>
          setSensors((current) => current.map((item) => ({ ...item, enabled: false })))
        }
      />
      <label className="imagery-browse-control">
        <span>Group</span>
        <select
          aria-label="Group sensors"
          value={grouping}
          onChange={(event) => setGrouping(event.target.value as SensorGrouping)}
        >
          <option value="block">Block</option>
          <option value="type">Sensor type</option>
        </select>
      </label>
      <Label className="layer-control" htmlFor="show-selected-sensors">
        <Switch
          checked={sensorsVisible}
          id="show-selected-sensors"
          onCheckedChange={setSensorsVisible}
        />
        <span>
          <span className="dataset-name">Show selected sensors</span>
          <span className="dataset-meta">
            {selectedSensorCount} of {sensors.length} sensors selected
          </span>
        </span>
      </Label>
      {overlayControls}
      <div className="sensor-list">
        {groupedSensors.map(([label, group]) => {
          const key = `sensor-${grouping}:${label}`;
          const enabledCount = group.filter(({ enabled }) => enabled).length;
          const checked =
            enabledCount === 0
              ? false
              : enabledCount === group.length
                ? true
                : "indeterminate";
          return (
            <Accordion
              className="sensor-subgroup"
              key={key}
              {...disclosureAccordion(disclosures, setDisclosures, key)}
            >
              <AccordionItem className="border-none" value={key}>
                <div className="sensor-group-heading">
                  <Checkbox
                    aria-label={`Toggle ${label} sensors`}
                    checked={checked}
                    onCheckedChange={(value) => {
                      const ids = new Set(group.map(({ feature }) => feature.id));
                      setSensors((current) =>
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
                        {enabledCount}/{group.length}
                      </span>
                    </span>
                  </AccordionTrigger>
                  <HistoryButton
                    focus={sensorHistoryFocus(`${label} sensors`, group)}
                    onOpenHistory={onOpenHistory}
                  />
                </div>
                <AccordionContent className="pb-0">
                  <div className="sensor-list sensor-subgroup-list">
                    {group.map((sensor) => {
                      const controlId = `sensor-${String(sensor.feature.id).replace(/[^a-z0-9_-]/gi, "-")}`;
                      return (
                        <div className="sensor-control-row" key={String(sensor.feature.id)}>
                          <Label className="sensor-control" htmlFor={controlId}>
                            <Checkbox
                              checked={sensor.enabled}
                              id={controlId}
                              onCheckedChange={(checked) =>
                                updateSensor(sensor, checked === true)
                              }
                            />
                            <span>
                              <span className="dataset-name">
                                {sensorName(sensor.feature)}
                              </span>
                              <span className="dataset-meta">
                                {sensor.feature.properties.description ||
                                  sensor.feature.properties.label ||
                                  ""}
                              </span>
                            </span>
                          </Label>
                          <HistoryButton
                            focus={sensorHistoryFocus(sensorName(sensor.feature), [sensor])}
                            onOpenHistory={onOpenHistory}
                          />
                        </div>
                      );
                    })}
                  </div>
                </AccordionContent>
              </AccordionItem>
            </Accordion>
          );
        })}
      </div>
    </MapControlPanel>
  );
}

/** Open public history for map sensors that have an inventory device name. */
function HistoryButton({
  focus,
  onOpenHistory,
}: {
  focus: SensorHistoryFocus;
  onOpenHistory: (focus: SensorHistoryFocus) => void;
}) {
  return (
    <Button
      aria-label={`Open history for ${focus.title}`}
      disabled={!focus.devices.length}
      onClick={() => onOpenHistory(focus)}
      size="icon-sm"
      title={`Open history for ${focus.title}`}
      type="button"
      variant="ghost"
    >
      <ChartLineIcon aria-hidden="true" />
    </Button>
  );
}

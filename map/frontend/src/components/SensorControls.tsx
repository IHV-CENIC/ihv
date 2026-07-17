/** Top-bar controls for selecting static sensor features and their map labels. */

import { useMemo, type Dispatch, type SetStateAction } from "react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";

import { sensorBlock, sensorName } from "../mapUtils";
import type { Sensor } from "../types";
import { disclosureAccordion, MapControlPanel } from "./MapControlPanel";

type SensorControlsProps = {
  disclosures: Record<string, boolean>;
  sensors: Sensor[];
  sensorsVisible: boolean;
  setDisclosures: Dispatch<SetStateAction<Record<string, boolean>>>;
  setSensors: Dispatch<SetStateAction<Sensor[]>>;
  setSensorsVisible: Dispatch<SetStateAction<boolean>>;
};

/** Group selected sensors by block and control their visibility in the map source. */
export function SensorControls({
  disclosures,
  sensors,
  sensorsVisible,
  setDisclosures,
  setSensors,
  setSensorsVisible,
}: SensorControlsProps) {
  const groupedSensors = useMemo(() => {
    const groups = new Map<string, Sensor[]>();
    for (const sensor of sensors) {
      const block = sensorBlock(sensor.feature);
      groups.set(block, [...(groups.get(block) || []), sensor]);
    }
    return [...groups.entries()].sort(([left], [right]) =>
      left.localeCompare(right, undefined, { numeric: true }),
    );
  }, [sensors]);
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
      <ButtonGroup
        aria-label="Sensor selection actions"
        className="selection-actions sensor-selection-actions"
      >
        <Button
          onClick={() =>
            setSensors((current) => current.map((item) => ({ ...item, enabled: true })))
          }
          size="xs"
          type="button"
          variant="outline"
        >
          All
        </Button>
        <Button
          onClick={() =>
            setSensors((current) => current.map((item) => ({ ...item, enabled: false })))
          }
          size="xs"
          type="button"
          variant="outline"
        >
          None
        </Button>
        <Button
          onClick={() =>
            setSensors((current) =>
              current.map((item) => ({ ...item, enabled: !item.enabled })),
            )
          }
          size="xs"
          type="button"
          variant="outline"
        >
          Invert
        </Button>
      </ButtonGroup>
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
      <div className="sensor-list">
        {groupedSensors.map(([block, group]) => {
          const key = `sensor-block:${block}`;
          return (
            <Accordion
              className="sensor-subgroup"
              key={block}
              {...disclosureAccordion(disclosures, setDisclosures, key)}
            >
              <AccordionItem className="border-none" value={key}>
                <AccordionTrigger className="hover:no-underline">
                  <span className="accordion-title">
                    <span>{block}</span>
                    <span className="group-count">
                      {group.filter(({ enabled }) => enabled).length}/{group.length}
                    </span>
                  </span>
                </AccordionTrigger>
                <AccordionContent className="pb-0">
                  <div className="sensor-list sensor-subgroup-list">
                    {group.map((sensor) => {
                      const controlId = `sensor-${String(sensor.feature.id).replace(/[^a-z0-9_-]/gi, "-")}`;
                      return (
                        <Label
                          className="sensor-control"
                          htmlFor={controlId}
                          key={String(sensor.feature.id)}
                        >
                          <Checkbox
                            checked={sensor.enabled}
                            id={controlId}
                            onCheckedChange={(checked) =>
                              updateSensor(sensor, checked === true)
                            }
                          />
                          <span>
                            <span className="dataset-name">{sensorName(sensor.feature)}</span>
                            <span className="dataset-meta">
                              {sensor.feature.properties.description ||
                                sensor.feature.properties.label ||
                                ""}
                            </span>
                          </span>
                        </Label>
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

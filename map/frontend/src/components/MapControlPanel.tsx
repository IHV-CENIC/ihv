/** Shared disclosure behavior and shell for mutually exclusive top-bar map controls. */

import type { Dispatch, ReactNode, SetStateAction } from "react";

import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";

export type MapControlPanelId =
  "panel:imagery" | "panel:boundaries" | "panel:splats" | "panel:sensors" | "panel:scout";

type DisclosureState = Record<string, boolean>;
type SetDisclosures = Dispatch<SetStateAction<DisclosureState>>;

type MapControlPanelProps = {
  children: ReactNode;
  disclosures: DisclosureState;
  heading: ReactNode;
  panelId: MapControlPanelId;
  setDisclosures: SetDisclosures;
};

/** Return controlled accordion props for nested control groups. */
export function disclosureAccordion(
  disclosures: DisclosureState,
  setDisclosures: SetDisclosures,
  key: string,
  defaultExpanded = true,
) {
  return {
    collapsible: true,
    type: "single" as const,
    value: (disclosures[key] ?? defaultExpanded) ? key : "",
    onValueChange: (value: string) => {
      setDisclosures((current) => ({ ...current, [key]: value === key }));
    },
  };
}

/** Render one top-bar menu and close the other menus whenever it opens. */
export function MapControlPanel({
  children,
  disclosures,
  heading,
  panelId,
  setDisclosures,
}: MapControlPanelProps) {
  return (
    <Accordion
      className="panel filter-panel"
      collapsible
      data-map-control-panel={panelId}
      onValueChange={(value) => {
        const expanded = value === panelId;
        setDisclosures((current) => ({
          ...current,
          "panel:imagery": panelId === "panel:imagery" ? expanded : false,
          "panel:boundaries": panelId === "panel:boundaries" ? expanded : false,
          "panel:splats": panelId === "panel:splats" ? expanded : false,
          "panel:sensors": panelId === "panel:sensors" ? expanded : false,
          "panel:scout": panelId === "panel:scout" ? expanded : false,
        }));
      }}
      type="single"
      value={(disclosures[panelId] ?? false) ? panelId : ""}
    >
      <AccordionItem className="border-none" value={panelId}>
        <AccordionTrigger className="panel-heading py-0 hover:no-underline">
          {heading}
        </AccordionTrigger>
        <AccordionContent className="filter-panel-content pb-0">{children}</AccordionContent>
      </AccordionItem>
    </Accordion>
  );
}

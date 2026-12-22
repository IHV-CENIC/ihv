/**
 * Check that MapControlPanel opens one top-bar menu at a time and keeps other disclosures, and
 * that disclosureAccordion opens nested groups by default and stores each change by key.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  disclosureAccordion,
  MapControlPanel,
  type MapControlPanelId,
} from "@/components/MapControlPanel";

afterEach(cleanup);

type Disclosures = Record<string, boolean>;

const PANELS: MapControlPanelId[] = [
  "panel:imagery",
  "panel:boundaries",
  "panel:splats",
  "panel:sensors",
  "panel:scout",
];

/** Render every top-bar panel over one shared disclosure state, as MapApp does. */
function Menus({ initial }: { initial: Disclosures }) {
  const [disclosures, setDisclosures] = useState(initial);
  return (
    <>
      {PANELS.map((panelId) => (
        <MapControlPanel
          disclosures={disclosures}
          heading={panelId}
          key={panelId}
          panelId={panelId}
          setDisclosures={setDisclosures}
        >
          <p>{`${panelId} content`}</p>
        </MapControlPanel>
      ))}
      <output data-testid="state">{JSON.stringify(disclosures)}</output>
    </>
  );
}

function state(): Disclosures {
  return JSON.parse(screen.getByTestId("state").textContent ?? "{}") as Disclosures;
}

function openPanels(): string[] {
  return PANELS.filter((panelId) => screen.queryByText(`${panelId} content`));
}

describe("MapControlPanel", () => {
  it("starts closed when the disclosure state has no entry", () => {
    render(<Menus initial={{}} />);
    expect(openPanels()).toEqual([]);
    expect(
      screen.getByRole("button", { name: "panel:imagery" }).getAttribute("aria-expanded"),
    ).toBe("false");
  });

  it("opens one menu and closes the others", async () => {
    const user = userEvent.setup();
    render(<Menus initial={{ "panel:scout": true }} />);
    expect(openPanels()).toEqual(["panel:scout"]);
    for (const panelId of PANELS) {
      await user.click(screen.getByRole("button", { name: panelId }));
      expect(openPanels()).toEqual([panelId]);
      expect(state()).toStrictEqual(
        Object.fromEntries(PANELS.map((other) => [other, other === panelId])),
      );
    }
  });

  it("closes the open menu and keeps nested disclosures", async () => {
    const user = userEvent.setup();
    render(<Menus initial={{ "panel:scout": true, "boundary-group:ugcs": false }} />);
    await user.click(screen.getByRole("button", { name: "panel:scout" }));
    expect(openPanels()).toEqual([]);
    expect(state()["panel:scout"]).toBe(false);
    expect(state()["boundary-group:ugcs"]).toBe(false);
  });
});

describe("disclosureAccordion", () => {
  it("opens a group with no entry by default, or closed when asked", () => {
    const set = () => {};
    expect(disclosureAccordion({}, set, "group:a").value).toBe("group:a");
    expect(disclosureAccordion({}, set, "group:a", false).value).toBe("");
    expect(disclosureAccordion({ "group:a": false }, set, "group:a").value).toBe("");
    expect(disclosureAccordion({ "group:a": true }, set, "group:a", false).value).toBe(
      "group:a",
    );
  });

  it("stores an open or closed change under its key and keeps other keys", () => {
    const setDisclosures = vi.fn<(update: SetStateAction<Disclosures>) => void>();
    const props = disclosureAccordion({}, setDisclosures, "group:a");
    props.onValueChange("");
    props.onValueChange("group:a");
    const [close, open] = setDisclosures.mock.calls.map(([update]) => update);
    if (typeof close !== "function" || typeof open !== "function") {
      throw new Error("expected update functions");
    }
    const current = { "group:a": true, "panel:imagery": true };
    expect(close(current)).toStrictEqual({ "group:a": false, "panel:imagery": true });
    expect(open({ "panel:imagery": true })).toStrictEqual({
      "group:a": true,
      "panel:imagery": true,
    });
    expect(current).toStrictEqual({ "group:a": true, "panel:imagery": true });
  });
});

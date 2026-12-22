/**
 * Check that ScoutRouteContext fits the saved GPS points into its drawing, marks the selected
 * observation on the same scale, and explains a route with no points.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ScoutRouteContext } from "@/components/ScoutRouteContext";
import type { ScoutTrackPoint } from "@/fieldCaptureContracts";

import { scoutRecord } from "../support/scoutFixtures";

afterEach(cleanup);

function point(longitude: number, latitude: number): ScoutTrackPoint {
  return { accuracy_meters: 4, latitude, longitude, observed_at: "2026-07-24T18:00:00Z" };
}

function drawing() {
  const svg = screen.getByRole("img", { name: "Route context" });
  const circle = svg.querySelector("circle");
  return {
    route: svg.querySelector("polyline")?.getAttribute("points"),
    selected: [circle?.getAttribute("cx"), circle?.getAttribute("cy")],
  };
}

describe("ScoutRouteContext", () => {
  it("explains a route with no saved points", () => {
    render(<ScoutRouteContext event={scoutRecord()} points={[]} />);
    expect(screen.getByText("No saved GPS points near this observation.")).toBeTruthy();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("fits the route into the drawing with north at the top", () => {
    render(
      <ScoutRouteContext
        event={scoutRecord({ longitude: -121.5, latitude: 38.5 })}
        points={[point(-122, 38), point(-121, 38), point(-121, 39)]}
      />,
    );
    const { route, selected } = drawing();
    expect(route?.split(" ").map((pair) => pair.split(",").map(Number))).toEqual([
      [6, 94],
      [94, 94],
      [94, 6],
    ]);
    expect(selected.map(Number)).toEqual([50, 50]);
    expect(
      screen.getByText("3 saved GPS points within 15 minutes of this observation."),
    ).toBeTruthy();
  });

  it("draws one point without a zero span", () => {
    render(
      <ScoutRouteContext
        event={scoutRecord({ longitude: -122.25, latitude: 38.15 })}
        points={[point(-122.25, 38.15)]}
      />,
    );
    expect(drawing()).toEqual({ route: "6,94", selected: ["6", "94"] });
  });
});

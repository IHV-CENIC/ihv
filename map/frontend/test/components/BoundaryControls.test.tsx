/**
 * Check the boundary menu: the UGCS and block groups, their counts and mixed state, and that
 * each checkbox or bulk action sends one update that changes only the named boundaries.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BoundaryControls } from "@/components/BoundaryControls";
import type { Boundary } from "@/types";

afterEach(cleanup);

function boundary(
  id: string,
  type: "ugcs_route_boundary" | "vineyard_block",
  enabled: boolean,
  displayName?: string,
): Boundary {
  return {
    enabled,
    feature: {
      type: "Feature",
      id,
      geometry: null,
      properties: {
        boundary_name: `${id} name`,
        boundary_type: type,
        ...(displayName ? { display_name: displayName } : {}),
      },
    },
  };
}

const BOUNDARIES = [
  boundary("route/1", "ugcs_route_boundary", true, "Route 1"),
  boundary("route-2", "ugcs_route_boundary", false),
  boundary("block-b", "vineyard_block", true, "Block B"),
  boundary("block-c", "vineyard_block", true, "Block C"),
];

function renderControls(boundaries: Boundary[] = BOUNDARIES) {
  const setBoundaries = vi.fn<(update: SetStateAction<Boundary[]>) => void>();
  render(
    <BoundaryControls
      boundaries={boundaries}
      disclosures={{ "panel:boundaries": true }}
      setBoundaries={setBoundaries}
      setDisclosures={() => {}}
    />,
  );
  return {
    user: userEvent.setup(),
    /** Apply the one update that the user action sent, and check that it kept its input. */
    applied(current: Boundary[] = BOUNDARIES): Boundary[] {
      expect(setBoundaries).toHaveBeenCalledTimes(1);
      const update = setBoundaries.mock.calls[0][0];
      if (typeof update !== "function") throw new Error("expected an update function");
      const before = JSON.stringify(current);
      const next = update(current);
      expect(JSON.stringify(current)).toBe(before);
      return next;
    },
  };
}

function enabledIds(boundaries: Boundary[]): (string | number | undefined)[] {
  return boundaries.filter(({ enabled }) => enabled).map(({ feature }) => feature.id);
}

function group(label: string): HTMLElement {
  const toggle = screen.getByRole("checkbox", { name: `Toggle ${label} boundaries` });
  const item = toggle.closest('[data-slot="accordion-item"]');
  if (!(item instanceof HTMLElement)) throw new Error(`no group ${label}`);
  return item;
}

describe("BoundaryControls", () => {
  it("counts the enabled boundaries in the menu and in each group", () => {
    renderControls();
    const heading = screen.getByRole("button", { name: /Boundaries/ });
    expect(heading.querySelector(".count")?.textContent).toBe("3/4");
    expect(group("UGCS").querySelector(".group-count")?.textContent).toBe("1/2");
    expect(group("Blocks").querySelector(".group-count")?.textContent).toBe("2/2");
  });

  it("puts UGCS routes and blocks in their own groups, by display name first", () => {
    renderControls();
    const names = (label: string) =>
      within(group(label))
        .getAllByRole("checkbox")
        .slice(1)
        .map((box) => box.closest("label")?.textContent);
    expect(names("UGCS")).toEqual(["Route 1", "route-2 name"]);
    expect(names("Blocks")).toEqual(["Block B", "Block C"]);
  });

  it("uses the shared selection actions as its only button group", () => {
    renderControls();
    expect(
      screen.getAllByRole("group").map((item) => item.getAttribute("aria-label")),
    ).toEqual(["Boundary selection actions"]);
  });

  it("hides a group that has no boundaries", () => {
    renderControls(BOUNDARIES.slice(2));
    expect(screen.queryByRole("checkbox", { name: "Toggle UGCS boundaries" })).toBeNull();
    expect(screen.getByRole("checkbox", { name: "Toggle Blocks boundaries" })).toBeTruthy();
  });

  it("shows a group as checked, mixed, or clear", () => {
    renderControls([...BOUNDARIES, boundary("block-d", "vineyard_block", false)].slice(1));
    const state = (label: string) =>
      screen
        .getByRole("checkbox", { name: `Toggle ${label} boundaries` })
        .getAttribute("aria-checked");
    expect(state("UGCS")).toBe("false");
    expect(state("Blocks")).toBe("mixed");
    cleanup();
    renderControls(BOUNDARIES.slice(2));
    expect(state("Blocks")).toBe("true");
  });

  it("toggles one boundary by its feature ID in the newest state", async () => {
    const { applied, user } = renderControls();
    const box = screen.getByRole("checkbox", { name: "route-2 name" });
    expect(box.id).toBe("boundary-route-2");
    await user.click(box);
    const fresh = BOUNDARIES.map((item) => ({ ...item, enabled: false }));
    expect(enabledIds(applied(fresh))).toEqual(["route-2"]);
  });

  it("gives each checkbox an ID with only safe characters", () => {
    renderControls();
    expect(screen.getByRole("checkbox", { name: "Route 1" }).id).toBe("boundary-route-1");
  });

  it("enables the whole mixed group and keeps the other group", async () => {
    const { applied, user } = renderControls();
    await user.click(screen.getByRole("checkbox", { name: "Toggle UGCS boundaries" }));
    expect(enabledIds(applied())).toEqual(["route/1", "route-2", "block-b", "block-c"]);
  });

  it("clears a checked group", async () => {
    const { applied, user } = renderControls();
    await user.click(screen.getByRole("checkbox", { name: "Toggle Blocks boundaries" }));
    expect(enabledIds(applied())).toEqual(["route/1"]);
  });

  it.each([
    ["All", ["route/1", "route-2", "block-b", "block-c"]],
    ["None", []],
    ["Invert", ["route-2"]],
  ])("selects %s of the boundaries", async (label, expected) => {
    const { applied, user } = renderControls();
    const actions = screen.getByRole("group", { name: "Boundary selection actions" });
    await user.click(within(actions).getByRole("button", { name: label }));
    expect(enabledIds(applied())).toEqual(expected);
  });
});

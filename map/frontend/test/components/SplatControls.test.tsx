/**
 * Check the splat menu: its count, the message for each catalog state, the splats grouped by
 * block in catalog order, each link that opens the viewer in a new tab, and the menu ID.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { SetStateAction } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { SplatControls } from "@/components/SplatControls";
import type { PublishedSplatState } from "@/hooks/usePublishedSplats";
import type { PublishedSplat } from "@/mapSplatCatalog";

import { onlyUpdate } from "../support/stateUpdates";

const hook = vi.hoisted(() => ({
  state: { state: "loading", splats: [] } as unknown as PublishedSplatState,
}));

vi.mock("@/hooks/usePublishedSplats", () => ({ usePublishedSplats: () => hook.state }));

afterEach(cleanup);

function splat(
  block: string,
  captureDate: string,
  label: string,
  digit: string,
): PublishedSplat {
  const sha256 = digit.repeat(64);
  return {
    block,
    captureDate,
    key: `${block}/${captureDate}/${label}`,
    label,
    sha256,
    viewerUrl: `/splats/viewer.html?model=${block}-${captureDate}-${label}`,
  };
}

const SPLATS = [
  splat("P", "2026-07-24", "Drone", "1"),
  splat("B North", "2026-07-13", "i360", "2"),
  splat("P", "2026-07-03", "Drone", "3"),
];

function renderMenu(
  state: PublishedSplatState,
  disclosures: Record<string, boolean> = { "panel:splats": true },
) {
  hook.state = state;
  const setDisclosures = vi.fn<(update: SetStateAction<Record<string, boolean>>) => void>();
  render(<SplatControls disclosures={disclosures} setDisclosures={setDisclosures} />);
  return { setDisclosures };
}

function count(): string | null {
  return document.querySelector(".accordion-title .count")?.textContent ?? null;
}

function status(): string | null {
  return document.querySelector(".splat-status")?.textContent ?? null;
}

describe("SplatControls", () => {
  it.each([
    ["loading", "Loading published splats…"],
    ["unavailable", "The 3D viewer catalog is unavailable."],
    ["ready", "No published splats yet."],
  ] as [PublishedSplatState["state"], string][])(
    "explains a %s catalog with no splats",
    (state, text) => {
      renderMenu({ state, splats: [] } as PublishedSplatState);
      expect(count()).toBe("0");
      expect(status()).toBe(text);
      expect(screen.queryAllByRole("link")).toEqual([]);
    },
  );

  it("groups the splats by block in catalog order, with no message", () => {
    renderMenu({ state: "ready", splats: SPLATS });
    expect(count()).toBe("3");
    expect(status()).toBeNull();
    const groups = [...document.querySelectorAll(".splat-group")];
    expect(groups.map((group) => group.getAttribute("aria-label"))).toEqual([
      "P splats",
      "B North splats",
    ]);
    expect(
      within(screen.getByRole("region", { name: "P splats" }))
        .getAllByRole("link")
        .map((link) => link.textContent),
    ).toEqual(["2026-07-24Drone", "2026-07-03Drone"]);
  });

  it("opens each splat in the viewer in a new tab and names its SHA-256", () => {
    renderMenu({ state: "ready", splats: SPLATS });
    const link = within(screen.getByRole("region", { name: "B North splats" })).getByRole(
      "link",
    );
    expect(link.getAttribute("href")).toBe(SPLATS[1].viewerUrl);
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("rel")).toBe("noopener");
    expect(link.getAttribute("title")).toBe(`SHA-256 ${"2".repeat(64)}`);
  });

  it("opens as the splats menu of the top bar", async () => {
    const { setDisclosures } = renderMenu({ state: "ready", splats: SPLATS }, {});
    expect(screen.queryByRole("link")).toBeNull();
    await userEvent.setup().click(screen.getByRole("button", { name: /3D splats/ }));
    expect(onlyUpdate(setDisclosures)({})).toMatchObject({ "panel:splats": true });
  });
});

/**
 * Check the map overlay card: its region name, collapse toggle, saved position, and a pointer
 * drag that keeps the card inside the map panel.
 *
 * @vitest-environment jsdom
 */

import { cleanup, createEvent, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef, type RefObject } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MapOverlayCard } from "@/components/MapOverlayCard";
import type { OverlayCardId, OverlayCardPosition } from "@/types";

/** A 300 x 200 map panel at (10, 20) in the page, with a 100 x 50 card. */
const PANEL = { left: 10, top: 20, width: 300, height: 200 };
const CARD = { width: 100, height: 50 };

function rect(left: number, top: number, width: number, height: number): DOMRect {
  return { left, top, width, height, right: left + width, bottom: top + height } as DOMRect;
}

beforeEach(() => {
  vi.spyOn(HTMLElement.prototype, "offsetWidth", "get").mockReturnValue(CARD.width);
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(CARD.height);
  const captured = new Set<number>();
  Object.assign(HTMLElement.prototype, {
    hasPointerCapture: (id: number) => captured.has(id),
    releasePointerCapture: (id: number) => captured.delete(id),
    setPointerCapture: (id: number) => captured.add(id),
  });
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function panelRef(): RefObject<HTMLElement | null> {
  const panel = document.createElement("div");
  Object.defineProperty(panel, "clientWidth", { value: PANEL.width });
  Object.defineProperty(panel, "clientHeight", { value: PANEL.height });
  vi.spyOn(panel, "getBoundingClientRect").mockReturnValue(
    rect(PANEL.left, PANEL.top, PANEL.width, PANEL.height),
  );
  const ref = createRef<HTMLElement>() as { current: HTMLElement | null };
  ref.current = panel;
  return ref;
}

function renderCard({
  expanded = true,
  position,
  ariaLabel = "Active layers",
}: { expanded?: boolean; position?: OverlayCardPosition; ariaLabel?: string } = {}) {
  const onExpandedChange = vi.fn<(expanded: boolean) => void>();
  const onPositionChange =
    vi.fn<(cardId: OverlayCardId, position: OverlayCardPosition) => void>();
  const { container } = render(
    <MapOverlayCard
      action={<button type="button">Hide</button>}
      ariaLabel={ariaLabel}
      cardId="activeLayers"
      className="active-layers"
      expanded={expanded}
      mapPanelRef={panelRef()}
      onExpandedChange={onExpandedChange}
      onPositionChange={onPositionChange}
      position={position}
      title="Layers"
    >
      <p>Card body</p>
    </MapOverlayCard>,
  );
  const card = container.querySelector<HTMLElement>(".map-overlay-card");
  if (!card) throw new Error("no card");
  return { card, onExpandedChange, onPositionChange, user: userEvent.setup() };
}

/** Send one pointer event with the fields that jsdom leaves out of its event init. */
function pointer(
  type: "pointerDown" | "pointerMove" | "pointerUp",
  target: HTMLElement,
  fields: { button?: number; clientX: number; clientY: number; pointerId?: number },
) {
  const event = createEvent[type](target);
  for (const [key, value] of Object.entries({ button: 0, pointerId: 1, ...fields })) {
    Object.defineProperty(event, key, { value });
  }
  fireEvent(target, event);
}

describe("MapOverlayCard", () => {
  it("names its region and shows the body only while expanded", () => {
    renderCard();
    expect(screen.getByRole("region", { name: "Active layers" })).toBeTruthy();
    expect(screen.getByText("Card body")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Hide" })).toBeTruthy();
    cleanup();
    renderCard({ expanded: false });
    expect(screen.queryByText("Card body")).toBeNull();
  });

  it.each([true, false])("asks to flip the expanded state from %s", async (expanded) => {
    const { onExpandedChange, user } = renderCard({ expanded });
    await user.click(screen.getByRole("button", { name: "Layers" }));
    expect(onExpandedChange.mock.calls).toEqual([[!expanded]]);
  });

  it("names its drag handle by the region, or by the card ID", () => {
    renderCard();
    expect(screen.getByRole("button", { name: "Move Active layers" })).toBeTruthy();
    cleanup();
    renderCard({ ariaLabel: "" });
    expect(screen.getByRole("button", { name: "Move activeLayers" })).toBeTruthy();
  });

  it("places the card at its saved position, or leaves it to the stylesheet", () => {
    const { card } = renderCard({ position: { x: 40, y: 30 } });
    expect([card.style.left, card.style.top, card.style.right, card.style.bottom]).toEqual([
      "40px",
      "30px",
      "auto",
      "auto",
    ]);
    cleanup();
    expect(renderCard().card.getAttribute("style")).toBeNull();
  });

  it("keeps a saved position that fits, and moves one that does not into the panel", () => {
    expect(
      renderCard({ position: { x: 200, y: 150 } }).onPositionChange,
    ).not.toHaveBeenCalled();
    cleanup();
    expect(renderCard({ position: { x: 500, y: -5 } }).onPositionChange.mock.calls).toEqual([
      ["activeLayers", { x: 200, y: 0 }],
    ]);
  });

  it("drags the card by its handle and stops at the panel edges", () => {
    const { card, onPositionChange } = renderCard();
    vi.spyOn(card, "getBoundingClientRect").mockReturnValue(
      rect(60, 70, CARD.width, CARD.height),
    );
    const handle = screen.getByRole("button", { name: "Move Active layers" });
    pointer("pointerDown", handle, { clientX: 100, clientY: 100 });
    expect(card.classList.contains("is-dragging")).toBe(true);
    pointer("pointerMove", handle, { clientX: 130, clientY: 90 });
    pointer("pointerMove", handle, { clientX: 500, clientY: 0 });
    pointer("pointerMove", handle, { clientX: 0, clientY: 300 });
    pointer("pointerMove", handle, { clientX: 130, clientY: 90, pointerId: 2 });
    pointer("pointerUp", handle, { clientX: 130, clientY: 90, pointerId: 2 });
    expect(card.classList.contains("is-dragging")).toBe(true);
    pointer("pointerUp", handle, { clientX: 500, clientY: 0 });
    pointer("pointerMove", handle, { clientX: 130, clientY: 90 });
    expect(card.classList.contains("is-dragging")).toBe(false);
    expect(handle.hasPointerCapture(1)).toBe(false);
    expect(onPositionChange.mock.calls).toEqual([
      ["activeLayers", { x: 50, y: 50 }],
      ["activeLayers", { x: 80, y: 40 }],
      ["activeLayers", { x: 200, y: 0 }],
      ["activeLayers", { x: 0, y: 150 }],
    ]);
  });

  it("ignores a press with a button other than the main one", () => {
    const { onPositionChange } = renderCard();
    const handle = screen.getByRole("button", { name: "Move Active layers" });
    pointer("pointerDown", handle, { button: 2, clientX: 100, clientY: 100 });
    pointer("pointerMove", handle, { clientX: 130, clientY: 90 });
    expect(onPositionChange).not.toHaveBeenCalled();
  });
});

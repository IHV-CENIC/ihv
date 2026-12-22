/**
 * Check the vegetation index guide: it opens as a modal dialog only while `open` is true, it
 * lists each index with its description, and its close button and a native close both tell the
 * parent that it closed.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { VegetationIndexHelpDialog } from "@/components/VegetationIndexHelpDialog";
import { VEGETATION_INDEX_HELP_ITEMS } from "@/mapRasterRendering";

import { stubDialogMethods } from "../support/dialog";

let dialogMethods: ReturnType<typeof stubDialogMethods>;

beforeEach(() => {
  dialogMethods = stubDialogMethods();
});

afterEach(() => {
  cleanup();
  dialogMethods.restore();
});

function renderGuide(open: boolean) {
  const onOpenChange = vi.fn();
  const view = render(<VegetationIndexHelpDialog onOpenChange={onOpenChange} open={open} />);
  const dialog = document.querySelector("dialog") as HTMLDialogElement;
  return {
    dialog,
    onOpenChange,
    rerender: (next: boolean) =>
      view.rerender(<VegetationIndexHelpDialog onOpenChange={onOpenChange} open={next} />),
  };
}

describe("VegetationIndexHelpDialog", () => {
  it("opens as a modal only while open, and closes when the parent closes it", () => {
    const { dialog, onOpenChange, rerender } = renderGuide(false);
    expect(dialog.open).toBe(false);
    expect(dialogMethods.showModal).not.toHaveBeenCalled();

    rerender(true);
    expect(dialog.open).toBe(true);
    expect(dialogMethods.showModal).toHaveBeenCalledTimes(1);
    rerender(true);
    expect(dialogMethods.showModal).toHaveBeenCalledTimes(1);

    rerender(false);
    expect(dialog.open).toBe(false);
    expect(dialogMethods.close).toHaveBeenCalledTimes(1);
    expect(onOpenChange.mock.calls).toEqual([[false]]);
  });

  it("opens once when React runs its effects twice, as StrictMode does", () => {
    const onOpenChange = vi.fn();
    render(
      <StrictMode>
        <VegetationIndexHelpDialog onOpenChange={onOpenChange} open={true} />
      </StrictMode>,
    );
    expect((document.querySelector("dialog") as HTMLDialogElement).open).toBe(true);
    expect(dialogMethods.showModal).toHaveBeenCalledTimes(1);
  });

  it("names the guide and lists each index with its description", () => {
    renderGuide(true);
    const dialog = screen.getByRole("dialog", { name: "Vegetation and visual indices" });
    expect(dialog.id).toBe("vegetation-index-help");
    const terms = [...dialog.querySelectorAll("dt")].map((term) => term.textContent);
    const details = [...dialog.querySelectorAll("dd")].map((detail) => detail.textContent);
    expect(terms).toEqual(VEGETATION_INDEX_HELP_ITEMS.map(({ label }) => label));
    expect(details).toEqual(VEGETATION_INDEX_HELP_ITEMS.map(({ description }) => description));
    expect(terms).toContain("VARI");
  });

  it("asks the parent to close from the close button", async () => {
    const { onOpenChange } = renderGuide(true);
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Close vegetation index guide" }));
    expect(onOpenChange.mock.calls).toEqual([[false]]);
  });

  it("tells the parent when the browser closes it, as the Escape key does", () => {
    const { dialog, onOpenChange } = renderGuide(true);
    dialog.close();
    expect(onOpenChange.mock.calls).toEqual([[false]]);
  });
});

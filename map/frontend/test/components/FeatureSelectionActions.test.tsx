/**
 * Check that FeatureSelectionActions names its group and sends each bulk action to its own
 * handler exactly once.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FeatureSelectionActions } from "@/components/FeatureSelectionActions";

afterEach(cleanup);

function renderActions(className?: string) {
  const handlers = { onAll: vi.fn(), onInvert: vi.fn(), onNone: vi.fn() };
  const { container } = render(
    <FeatureSelectionActions
      ariaLabel="Boundary selection actions"
      className={className}
      {...handlers}
    />,
  );
  return { container, handlers, user: userEvent.setup() };
}

describe("FeatureSelectionActions", () => {
  it("shows All, None, and Invert in a labelled group", () => {
    renderActions();
    const group = screen.getByRole("group", { name: "Boundary selection actions" });
    expect([...group.querySelectorAll("button")].map((button) => button.textContent)).toEqual([
      "All",
      "None",
      "Invert",
    ]);
    expect(screen.getByText("Selection")).toBeTruthy();
  });

  it.each([
    ["All", "onAll"],
    ["None", "onNone"],
    ["Invert", "onInvert"],
  ] as const)("sends %s to %s only", async (label, handler) => {
    const { handlers, user } = renderActions();
    await user.click(screen.getByRole("button", { name: label }));
    for (const [name, mock] of Object.entries(handlers)) {
      expect(mock).toHaveBeenCalledTimes(name === handler ? 1 : 0);
    }
  });

  it("adds an extra class after the shared class", () => {
    expect(
      renderActions("imagery-selection-actions").container.firstElementChild?.className,
    ).toBe("selection-action-control imagery-selection-actions");
    cleanup();
    expect(renderActions().container.firstElementChild?.className).toBe(
      "selection-action-control",
    );
  });
});

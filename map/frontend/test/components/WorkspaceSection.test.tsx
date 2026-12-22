/**
 * Check that WorkspaceSection names its region, links its toggle to its content, keeps the
 * content mounted while closed, and asks to flip its state.
 *
 * @vitest-environment jsdom
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { WorkspaceSection } from "@/components/WorkspaceSection";

afterEach(cleanup);

function renderSection(open: boolean) {
  const onOpenChange = vi.fn<(open: boolean) => void>();
  render(
    <WorkspaceSection id="notes" onOpenChange={onOpenChange} open={open} title="Field notes">
      <input aria-label="Draft note" defaultValue="Row 12" />
    </WorkspaceSection>,
  );
  return { onOpenChange, user: userEvent.setup() };
}

describe("WorkspaceSection", () => {
  it("names the region by its title and links the toggle to the content", () => {
    renderSection(true);
    expect(screen.getByRole("region", { name: "Field notes" })).toBeTruthy();
    const toggle = screen.getByRole("button", { name: "Field notes" });
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const content = document.getElementById(toggle.getAttribute("aria-controls") ?? "");
    expect(content?.contains(screen.getByRole("textbox", { name: "Draft note" }))).toBe(true);
    expect(content?.hidden).toBe(false);
  });

  it("keeps the content and its state mounted while closed", () => {
    renderSection(false);
    const toggle = screen.getByRole("button", { name: "Field notes" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    const content = document.getElementById("notes-content");
    expect(content?.hidden).toBe(true);
    expect(content?.querySelector("input")?.value).toBe("Row 12");
  });

  it.each([true, false])("asks to flip the open state from %s", async (open) => {
    const { onOpenChange, user } = renderSection(open);
    await user.click(screen.getByRole("button", { name: "Field notes" }));
    expect(onOpenChange.mock.calls).toEqual([[!open]]);
  });
});

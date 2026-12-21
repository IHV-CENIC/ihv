/** Exercise the capture gallery's filters through the shipped script and its input events. */

import { readFileSync } from "node:fs";
import vm from "node:vm";

import { describe, expect, it } from "vitest";

/** The plain browser script, which runs here in a context with a fake DOM. */
const GALLERY_SCRIPT = readFileSync(
  new URL("../../../public/sources/gallery.js", import.meta.url),
  "utf8",
);

/** The part of a DOM element that the gallery script reads and writes. */
class Element {
  dataset: Record<string, string> = {};
  children: Element[] = [];
  value = "";
  hidden = false;
  textContent = "";
  listeners: Record<string, () => void> = {};

  append(...children: Element[]) {
    this.children.push(...children);
  }

  replaceChildren(...children: Element[]) {
    this.children = children;
  }

  addEventListener(name: string, listener: () => void) {
    this.listeners[name] = listener;
  }
}

type CaptureSet = {
  name: string;
  date: string;
  path: string;
  source: string;
  state: string;
  gps_status: string;
  plotted_points: number;
  image: string;
};

const row = (name: string, date: string, path: string, source = "m3m"): CaptureSet => ({
  name,
  date,
  path,
  source,
  state: "sorted",
  gps_status: "available",
  plotted_points: 1,
  image: "images/" + "a".repeat(16) + "-" + "b".repeat(64) + ".png",
});

describe("gallery.js", () => {
  it("composes search, block, and date filters that survive a changed manifest", async () => {
    const ids: Record<string, Element> = Object.fromEntries(
      [
        "source",
        "state",
        "gps",
        "search",
        "block",
        "from",
        "to",
        "count",
        "updated",
        "empty",
      ].map((id) => [id, new Element()]),
    );
    const main = new Element();
    const document = {
      getElementById: (id: string) => ids[id],
      createElement: () => new Element(),
      querySelector: () => main,
    };
    let manifest = {
      generated_at: "2026-11-14T00:00:00Z",
      sets: [
        row("north", "2026-07-24", "IHV/SORTED/BLOCKS/B-North/2026-07-24/m3m/north"),
        row(
          "combined",
          "2026-07-25",
          "IHV/SORTED/BLOCKS/F+P/2026-07-25/i360/combined",
          "i360",
        ),
        row("south", "2026-07-26", "IHV/SORTED/BLOCKS/B-South/2026-07-26/m3m/south"),
        row("unknown", "Unknown", "IHV_UPLOAD/_unsorted/I360/unknown", "i360"),
        row("route", "2026-07-24", "IHV/SORTED/UGCS/P/2026-07-24/m3m/route"),
      ],
    };
    const timer: { refresh?: () => Promise<void> } = {};
    const context = vm.createContext({
      document,
      fetch: async () => ({ ok: true, json: async () => manifest }),
      setInterval: (refresh: () => Promise<void>) => {
        timer.refresh = refresh;
      },
    });
    vm.runInContext(GALLERY_SCRIPT, context);
    const refresh = async () => {
      await vm.runInContext("refresh()", context);
    };
    const input = (id: string, value: string) => {
      ids[id].value = value;
      ids[id].listeners.input();
    };
    const count = (expected: number) =>
      expect(ids.count.textContent).toBe(`${expected} / ${manifest.sets.length} sets`);
    const visibleDays = () => main.children.filter((day) => !day.hidden);

    await refresh();
    count(5);
    input("search", "  B NORTH  ");
    count(1);
    input("search", "north 2026-07-24");
    count(1);
    input("search", "not present");
    count(0);
    expect(visibleDays().length).toBe(0);
    expect(ids.empty.hidden).toBe(false);
    input("search", "");
    input("block", "P");
    count(1); // explicit composite, never UGCS/P
    input("source", "m3m");
    count(0);
    input("source", "");
    input("from", "2026-07-25");
    input("to", "2026-07-25");
    count(1);
    input("block", "");
    count(1); // inclusive ends and unknown-date exclusion
    input("to", "2026-07-24");
    count(0); // reversed range fails closed
    input("from", "");
    input("to", "");
    count(5);
    input("block", "B North");
    count(1);
    manifest = { ...manifest, generated_at: "2026-11-14T00:01:00Z", sets: [manifest.sets[1]] };
    if (!timer.refresh) throw new Error("gallery.js set no refresh interval");
    await timer.refresh();
    count(0);
    expect(ids.block.value).toBe("B North");
    expect(ids.block.children.some((option) => option.value === "B North")).toBe(true);
    input("block", "");
    count(1);
    expect(ids.empty.hidden).toBe(true);
  });
});

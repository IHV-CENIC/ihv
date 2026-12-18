import assert from "node:assert/strict";
import { test } from "node:test";
import { catalogName, matchesCatalogFilters, splatSources } from "./review-catalog.js";
import { directionTrials } from "./public/direction-trials.js";
import { splatDetailRows, splatDownload } from "./review-details.js";

test("combines block, publication, source and visibility filters", () => {
  const combined = { source: ["drone", "i360"], block: "P", publication: "experiment" };
  const spec = { block: "P", source: "i360", publication: "experiment" };
  assert.equal(matchesCatalogFilters(combined, spec, false), true);
  assert.equal(matchesCatalogFilters(combined, { ...spec, source: "drone" }, false), true);
  assert.equal(matchesCatalogFilters(combined, { ...spec, block: "B North" }, false), false);
  assert.equal(
    matchesCatalogFilters(combined, { ...spec, publication: "published" }, false),
    false,
  );
  assert.equal(matchesCatalogFilters(combined, spec, true), false);
  assert.equal(matchesCatalogFilters(combined, { ...spec, showHidden: true }, true), true);
});

test("retains label-based sources and displays actual generation settings", () => {
  const old = { label: "i360 · foliage", block: "B North", steps: "2,000" };
  assert.deepEqual(splatSources(old), ["i360"]);
  const trial = {
    ...old,
    source: "drone",
    parameters: "Cross-grid",
    generation: { Cutoff: 0.95 },
  };
  const details = Object.fromEntries(splatDetailRows(trial));
  assert.equal(details.Source, "Drone");
  assert.equal(details.Parameters, "Cross-grid");
  assert.equal(details.Cutoff, 0.95);
  assert.equal(details["Export time"], undefined);
});

test("names the download after the format of the served file", () => {
  const sha = "a".repeat(64);
  const trial = {
    block: "P",
    captureDate: "2026-07-24",
    file: `data/experiments/d-${sha}.spz`,
  };
  assert.deepEqual(splatDownload(trial, "dense"), {
    name: "P-2026-07-24-dense.spz",
    label: "Download SPZ",
  });
  const ply = { ...trial, file: `data/published/P/2026-07-24/drone/${sha}/splat.ply` };
  assert.deepEqual(splatDownload(ply, "dense"), {
    name: "P-2026-07-24-dense.ply",
    label: "Download PLY",
  });
  assert.equal(splatDownload({ file: "splat.ply" }, "baseline").name, "baseline.ply");
});

test("gives every catalog row a short unique name", () => {
  assert.equal(catalogName({ name: "Short", parameters: "Long text" }), "Short");
  assert.equal(catalogName({ parameters: "Long text", label: "Label" }), "Long text");
  const names = Object.values(directionTrials).map(catalogName);
  assert.deepEqual(
    names.filter((name) => name.length > 40),
    [],
  );
  assert.equal(new Set(names).size, names.length);
});

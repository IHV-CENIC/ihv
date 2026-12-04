import assert from "node:assert/strict";
import { test } from "node:test";
import { matchesCatalogFilters, splatSources } from "./review-catalog.js";
import { splatDetailRows } from "./review-details.js";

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

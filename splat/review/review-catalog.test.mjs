import assert from "node:assert/strict";
import { test } from "node:test";
import {
  catalogName,
  chooseFormat,
  matchesCatalogFilters,
  splatFormats,
  splatSources,
} from "./review-catalog.js";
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
  const duplicate = { ...combined, duplicateOf: "other" };
  assert.equal(matchesCatalogFilters(duplicate, spec, false), false);
  assert.equal(matchesCatalogFilters(duplicate, { ...spec, showHidden: true }, false), true);
});

test("hides a duplicate row only when the row it names serves the same files", () => {
  const duplicates = Object.entries(directionTrials).filter(([, trial]) => trial.duplicateOf);
  assert.deepEqual(duplicates.map(([key]) => key).sort(), [
    "pdetailx004y016dense12kspz",
    "pdetailx004y016mid12kspz",
    "stitchedfull100farhold4kspz",
    "stitchedfull100holefillcap1m4kspz",
  ]);
  // A published PLY sits at another path than its experiment copy, under the same SHA-256.
  const hashes = (row) =>
    Object.fromEntries(
      Object.entries(splatFormats(row)).map(([format, { file }]) => [
        format,
        file.match(/[0-9a-f]{64}/)[0],
      ]),
    );
  for (const [key, trial] of duplicates) {
    const original = directionTrials[trial.duplicateOf];
    assert.ok(original && !original.duplicateOf, key);
    assert.deepEqual(hashes(trial), hashes(original), key);
  }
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

test("lists the served file and the same model in the other format", () => {
  const sha = "b".repeat(64);
  const ply = { file: `data/experiments/a-${sha}.ply`, bytes: 1000 };
  const spz = { file: `data/experiments/a-${sha}.spz`, bytes: 90 };
  assert.deepEqual(splatFormats({ ...ply, spz }), { ply, spz });
  assert.deepEqual(splatFormats({ ...spz, ply }), { spz, ply });
  assert.deepEqual(splatFormats(ply), { ply });
  assert.equal(splatDownload({ block: "P", ...spz, ply }, "a", ply.file).name, "P-a.ply");
});

test("loads the SPZ unless the reviewer asks for the PLY", () => {
  const both = { spz: { file: "a.spz" }, ply: { file: "a.ply" } };
  assert.equal(chooseFormat(both, null), "spz");
  assert.equal(chooseFormat(both, "ply"), "ply");
  assert.equal(chooseFormat(both, "spz"), "spz");
  assert.equal(chooseFormat(both, "PLY"), "spz");
  assert.equal(chooseFormat(both, "toString"), "spz");
  assert.equal(chooseFormat({ ply: both.ply }, null), "ply");
});

test("gives every catalog row a public SPZ and PLY of one model", () => {
  for (const [key, trial] of Object.entries(directionTrials)) {
    const formats = splatFormats(trial);
    assert.deepEqual(Object.keys(formats).sort(), ["ply", "spz"], key);
    for (const [format, entry] of Object.entries(formats)) {
      if (entry.file === trial.file) continue;
      const pattern = new RegExp(`^data/experiments/[a-z0-9-]+-[a-f0-9]{64}\\.${format}$`);
      assert.match(entry.file, pattern, key);
      assert.ok(Number.isSafeInteger(entry.bytes) && entry.bytes > 0, key);
    }
  }
});

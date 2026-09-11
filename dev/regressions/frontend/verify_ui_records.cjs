/** Compare decoder values, property order, and retained record identity against the baseline. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { execFileSync } = require("node:child_process");
const frontendRequire = createRequire(path.resolve("map/frontend/package.json"));
const { build } = frontendRequire("rolldown");
const sourcePath = "map/frontend/src/uiStateSchema.ts";
const input = path.resolve(sourcePath);
async function load(source) {
  const result = await build({
    input,
    plugins: [{ name: "baseline-source", load: (id) => (id === input ? source : null) }],
    output: { format: "cjs" },
    write: false,
  });
  const module = { exports: {} };
  new Function("require", "module", "exports", result.output[0].code)(
    frontendRequire,
    module,
    module.exports,
  );
  return module.exports.decodeUiState;
}
async function main() {
  const baseline = fs.readFileSync("tmp/ui-records-baseline.txt", "utf8").trim();
  const before = await load(
    execFileSync("git", ["show", `${baseline}:${sourcePath}`], { encoding: "utf8" }),
  );
  const after = await load(fs.readFileSync(sourcePath, "utf8"));
  const fields = ["disclosures", "vegetationIndexByDatasetId", "rgbRenderingByDatasetId"];
  const values = [
    undefined,
    null,
    true,
    false,
    0,
    1,
    "",
    [],
    [true],
    {},
    { one: true },
    { one: false },
    { one: "rgb" },
    { one: "vari" },
    ...["ndvi", "ndre", "gndvi", "msavi", "evi", "ndwi"].map((one) => ({ one })),
    { one: "invalid" },
    { one: undefined },
    { one: null },
    { one: 1 },
    { one: {} },
    { one: [] },
    { one: true, two: "rgb" },
    { one: "ndvi", two: "invalid" },
    Object.create(null),
    Object.assign(Object.create(null), { one: "rgb" }),
    Object.create({ inherited: "invalid" }),
  ];
  let count = 0;
  for (const field of fields)
    for (const value of values) {
      const state = {
        version: 2,
        basemap: "street",
        enabledDatasetIds: ["a"],
        selectedDate: null,
        sensorsVisible: false,
        [field]: value,
      };
      const old = before(state),
        current = after(state);
      assert.deepEqual(current, old);
      assert.equal(JSON.stringify(current), JSON.stringify(old));
      if (Object.hasOwn(old, field)) assert.equal(current[field], value);
      count++;
    }
  for (const value of [
    null,
    undefined,
    [],
    {},
    { version: 1 },
    {
      version: 2,
      disclosures: { a: true },
      vegetationIndexByDatasetId: { b: "ndre" },
      rgbRenderingByDatasetId: { c: "vari" },
    },
  ]) {
    assert.deepEqual(after(value), before(value));
    count++;
  }
  console.log(
    `${count} decoder comparisons passed with real domain predicates, including invalid records, empty records, null prototypes, and inherited keys.`,
  );
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

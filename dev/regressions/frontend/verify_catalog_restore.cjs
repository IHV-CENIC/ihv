/** Compare restored map datasets from a baseline catalog-records module and the working tree. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { execFileSync } = require("node:child_process");
const frontendRequire = createRequire(path.resolve("map/frontend/package.json"));
const { build } = frontendRequire("rolldown");
const sourcePath = "map/frontend/src/catalog/mapCatalogRecords.ts";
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
  return module.exports.buildMapDatasets;
}

const tiff = "image/tiff; application=geotiff; profile=cloud-optimized";
const clip = (key, id, name, type = "vineyard_block") => ({
  [key]: {
    href: `https://example.org/${key}.tif`,
    type: tiff,
    roles: ["data", "boundary-clip"],
    "ihv:boundary_id": id,
    "ihv:boundary_name": name,
    "ihv:boundary_type": type,
  },
});
const feature = (id, properties, assets) => ({
  type: "Feature",
  id,
  geometry: null,
  bbox: [-122.3, 38.1, -122.2, 38.2],
  properties: { datetime: "2026-07-24T18:00:00Z", ...properties },
  assets,
});
const features = [
  feature(
    "ms1",
    { "ihv:modality": "multispectral", title: "Multispectral orthomosaic" },
    { data: { href: "https://example.org/ms1.tif", type: tiff, roles: ["data"] } },
  ),
  feature(
    "rgb1",
    { title: "RGB orthomosaic" },
    {
      data: { href: "https://example.org/rgb1_orthomosaic.tif", type: tiff, roles: ["data"] },
      ...clip("block_b", "b", "Block B"),
      ...clip("route_a", "r", "Route A", "ugcs_route_boundary"),
      ...clip("no_name", "x", ""),
    },
  ),
  feature(
    "ndvi1",
    { title: "NDVI vegetation index" },
    { data: { href: "https://example.org/ndvi1.tif", type: tiff, roles: ["data"] } },
  ),
  feature(
    7,
    { "ihv:modality": "multispectral", title: "Numeric id" },
    { data: { href: "https://example.org/seven.tif", type: tiff, roles: ["data"] } },
  ),
  feature(
    "constructor",
    { title: "RGB orthophoto" },
    {
      data: {
        href: "https://example.org/constructor_rgb_orthomosaic.tif",
        type: tiff,
        roles: ["data"],
      },
    },
  ),
  feature(
    null,
    { title: "RGB orthomosaic without id" },
    {
      data: {
        href: "https://example.org/none_rgb_orthomosaic.tif",
        type: tiff,
        roles: ["data"],
      },
    },
  ),
];
const pool = [
  undefined,
  null,
  "ndre",
  [],
  ["ms1"],
  {},
  Object.create(null),
  Object.assign(Object.create(null), { ms1: "gndvi", rgb1: "vari" }),
  Object.create({ ms1: "ndre", rgb1: "clip:block_b" }),
  { ms1: "ndre", 7: "evi", ndvi1: "gndvi", rgb1: "ndre", constructor: "ndre" },
  { ms1: "invalid", 7: null, rgb1: "vari", constructor: "vari", "": "vari" },
  { rgb1: "rgb", ms1: "vari", ndvi1: "vari" },
  { rgb1: "clip:block_b", ms1: "clip:block_b", constructor: "all" },
  { rgb1: "clip:route_a" },
  { rgb1: "clip:no_name", 7: "all" },
  { rgb1: "clip:missing" },
];

async function main() {
  const baseline = process.argv[2];
  if (!baseline) throw new Error("usage: node verify_catalog_restore.cjs BASELINE_REF");
  const before = await load(
    execFileSync("git", ["show", `${baseline}:${sourcePath}`], { encoding: "utf8" }),
  );
  const after = await load(fs.readFileSync(sourcePath, "utf8"));
  const payload = { type: "FeatureCollection", features };
  const seen = { clipped: 0, rendered: 0, indexed: 0 };
  let count = 0;
  for (const vegetation of pool)
    for (const rgb of pool)
      for (const view of pool)
        for (const enabled of [undefined, ["rgb1", "7"]]) {
          const state = {
            enabledDatasetIds: enabled,
            knownDatasetIds: enabled && ["rgb1"],
            orderedDatasetIds: ["ndvi1", "rgb1", "ms1"],
            vegetationIndexByDatasetId: vegetation,
            rgbRenderingByDatasetId: rgb,
            rasterViewByDatasetId: view,
          };
          const old = before(payload, state);
          const current = after(payload, state);
          assert.deepEqual(current, old);
          assert.equal(JSON.stringify(current), JSON.stringify(old));
          for (const dataset of old) {
            if (dataset.rasterViewId !== "all") seen.clipped++;
            if (dataset.rgbRendering === "vari") seen.rendered++;
            if (dataset.kind === "multispectral" && dataset.vegetationIndex !== "ndvi")
              seen.indexed++;
          }
          count++;
        }
  const kinds = new Set(before(payload, {}).map((dataset) => dataset.kind));
  assert.deepEqual([...kinds].sort(), ["multispectral", "rgb", "vegetation_index"]);
  for (const [name, total] of Object.entries(seen)) assert.ok(total > 0, `no ${name} dataset`);
  console.log(
    `${count} buildMapDatasets comparisons passed: ${seen.indexed} restored indices, ${seen.rendered} restored VARI renderings, ${seen.clipped} restored clips.`,
  );
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

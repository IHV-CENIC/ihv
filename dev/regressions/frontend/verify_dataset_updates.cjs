/** Compare old and new dataset-selection events, including immutable object identity. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { createRequire } = require("node:module");
const { execFileSync } = require("node:child_process");
const frontendRequire = createRequire(path.resolve("map/frontend/package.json"));
const { build } = frontendRequire("rolldown");
const sourcePath = "map/frontend/src/components/DatasetSelectionList.tsx";
const baseline = fs.readFileSync("tmp/dataset-updates-baseline.txt", "utf8").trim();
let renderingCalls;

async function load(source) {
  const result = await build({
    input: "dataset-updates.tsx",
    external: (id) => id !== "dataset-updates.tsx",
    plugins: [
      {
        name: "source",
        resolveId: (id) => (id === "dataset-updates.tsx" ? id : null),
        load: (id) => (id === "dataset-updates.tsx" ? source : null),
      },
    ],
    transform: { jsx: "react-jsx" },
    output: { format: "cjs" },
    write: false,
  });
  const module = { exports: {} };
  const requireDependency = (name) => {
    if (name.startsWith("@/components/ui/"))
      return new Proxy({}, { get: (_, key) => String(key) });
    if (name.endsWith("MapControlPanel")) return { disclosureAccordion: () => ({}) };
    if (name.endsWith("mapDatasetBrowsing"))
      return { browserDatasetGroups: (datasets) => [{ key: "all", label: "All", datasets }] };
    if (name.endsWith("mapDatasetMetadata"))
      return {
        formatDatasetName: (feature) => feature.name,
        formatCaptureTimestamp: () => "date",
      };
    if (name.endsWith("mapRasterRendering"))
      return {
        DATASET_LABELS: { rgb: "RGB", multispectral: "Multispectral" },
        RGB_RENDERING_OPTIONS: [
          { value: "rgb", label: "RGB" },
          { value: "vari", label: "VARI" },
        ],
        VEGETATION_INDEX_LABELS: { ndvi: "NDVI", ndre: "NDRE" },
        VEGETATION_INDEX_OPTIONS: [
          { value: "ndvi", label: "NDVI" },
          { value: "ndre", label: "NDRE" },
        ],
        tileUrl: (...args) => {
          renderingCalls.push(["tileUrl", ...args]);
          return JSON.stringify(args);
        },
        usesVegetationScale: (...args) => {
          renderingCalls.push(["usesVegetationScale", ...args]);
          return args[2] === "vari";
        },
      };
    return frontendRequire(name);
  };
  new Function("require", "module", "exports", result.output[0].code)(
    requireDependency,
    module,
    module.exports,
  );
  return module.exports.DatasetSelectionList;
}

function* elements(node) {
  if (Array.isArray(node)) {
    for (const child of node) yield* elements(child);
  } else if (node && typeof node === "object" && node.props) {
    yield node;
    yield* elements(node.props.children);
  }
}

function execute(component, action, variant) {
  const datasets = [
    {
      layerId: "ms",
      kind: "multispectral",
      asset: "ms-asset",
      feature: { name: "MS" },
      enabled: false,
      vegetationIndex: "ndvi",
    },
    {
      layerId: "rgb",
      kind: "rgb",
      asset: "rgb-asset",
      feature: { name: "RGB" },
      enabled: true,
      supportsRgbVari: true,
      rgbRendering: "rgb",
    },
    {
      layerId: "other",
      kind: "rgb",
      asset: "other-asset",
      feature: { name: "Other" },
      enabled: true,
    },
  ];
  let state = datasets;
  renderingCalls = [];
  const tree = component({
    datasets,
    disclosures: {},
    grouping: "source",
    sort: "date",
    sortDirection: "ascending",
    setDisclosures: () => {},
    setDatasets: (update) => {
      state = update(state);
    },
  });
  if (variant === "fresh")
    state = datasets.map((item) => ({
      ...item,
      asset: `${item.asset}-fresh`,
      concurrent: true,
    }));
  if (variant === "duplicate")
    state = [
      ...datasets,
      { ...datasets[0], asset: "duplicate-ms" },
      { ...datasets[1], asset: "duplicate-rgb" },
    ];
  if (variant === "missing") state = [{ ...datasets[2], layerId: "later" }];
  const prior = state;
  const priorBytes = JSON.stringify(prior);
  const nodes = [...elements(tree)];
  const control = nodes.find((node) =>
    action.id ? node.props.id === action.id : node.props["aria-label"] === action.label,
  );
  assert.ok(control, action);
  if (action.id) control.props.onCheckedChange(action.value);
  else control.props.onChange({ target: { value: action.value } });
  assert.equal(JSON.stringify(prior), priorBytes, "Input state was mutated");
  assert.notEqual(state, prior, "Expected a new state array");
  return { state, renderingCalls, reused: state.map((item, index) => item === prior[index]) };
}

async function main() {
  const original = execFileSync("git", ["show", `${baseline}:${sourcePath}`], {
    encoding: "utf8",
  });
  const before = await load(original);
  const after = await load(fs.readFileSync(sourcePath, "utf8"));
  const actions = [
    { id: "dataset-ms", value: true },
    { id: "dataset-rgb", value: "indeterminate" },
    { id: "dataset-group-all", value: true },
    { id: "dataset-group-all", value: false },
    { label: "Vegetation index for MS", value: "ndre" },
    { label: "RGB rendering for RGB", value: "vari" },
  ];
  for (const action of actions)
    for (const variant of ["original", "fresh", "duplicate", "missing"]) {
      assert.deepEqual(
        execute(after, action, variant),
        execute(before, action, variant),
        `${JSON.stringify(action)} ${variant}`,
      );
    }
  console.log(
    "All 24 event/state cases preserve output state, rendering arguments, input immutability, and untouched object identity.",
  );
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

/** Build a native-import workbook from the shared analysis, using artifact-tool. */
import fs from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";

const args = Object.fromEntries(
  process.argv.slice(2).reduce((out, item, index, all) => {
    if (item.startsWith("--")) out.push([item.slice(2), all[index + 1]]);
    return out;
  }, []),
);
if (!args.analysis || !args.output || !args["runtime-dir"]) {
  throw new Error("Use --analysis DIR --output FILE.xlsx --runtime-dir DIR.");
}
const require = createRequire(path.resolve(args["runtime-dir"], "anchor.cjs"));
const { Workbook, SpreadsheetFile } = await import(require.resolve("@oai/artifact-tool"));
const input = JSON.parse(
  await fs.readFile(path.join(args.analysis, "workbook-input.json"), "utf8"),
);
const wb = Workbook.create();
for (const name of input.sheetOrder) wb.worksheets.add(name);
for (const name of input.sheetOrder) {
  const spec = input.sheets[name];
  const sheet = wb.worksheets.getItem(name);
  sheet.showGridLines = false;
  const rows = spec.values.length;
  const cols = Math.max(...spec.values.map((row) => row.length));
  const values = spec.values.map((row) =>
    Array.from({ length: cols }, (_, i) => row[i] ?? null),
  );
  sheet.getRangeByIndexes(0, 0, rows, cols).values = values;
  const used = sheet.getRangeByIndexes(0, 0, rows, cols);
  used.format.font.name = "Arial";
  used.format.font.size = 10;
  used.format.verticalAlignment = "center";
  used.format.rowHeight = 20;
  used.format.columnWidth = name === "Overview" ? 22 : 24;
  const header = spec.headerRow ?? 0;
  sheet.getRangeByIndexes(header, 0, 1, cols).format.fill = "#eeeeee";
  sheet.getRangeByIndexes(header, 0, 1, cols).format.font.bold = true;
  sheet.getRangeByIndexes(header, 0, 1, cols).format.wrapText = true;
  sheet.getRangeByIndexes(header, 0, 1, cols).format.rowHeight =
    name === "Hourly_source" ? 65 : 42;
  if (rows > 50) sheet.freezePanes.freezeRows(header + 1);
  if (name === "Hourly_source") sheet.freezePanes.freezeColumns(2);
  for (const [cell, formula] of Object.entries(spec.formulas ?? {})) {
    sheet.getRange(cell).formulas = [[formula]];
  }
  for (const [range, format] of Object.entries(spec.numberFormats ?? {})) {
    sheet.getRange(range).setNumberFormat(format);
  }
  for (const [range, width] of Object.entries(spec.widths ?? {})) {
    sheet.getRange(range).format.columnWidth = width;
  }
  if (name === "Overview") {
    sheet.getRange("A1").format.font.size = 14;
    sheet.getRange("A1").format.font.bold = true;
  }
}
wb.recalculate();
await fs.mkdir(path.dirname(args.output), { recursive: true });
const inspected = await wb.inspect({
  kind: "region",
  sheetId: "Overview",
  range: "A6:F13",
  maxChars: 3500,
});
await fs.writeFile(
  path.join(path.dirname(args.output), "workbook-inspection.txt"),
  inspected.ndjson,
);
const preview = await wb.render({
  sheetName: "Overview",
  range: "A1:F15",
  scale: 1.4,
  format: "png",
});
await fs.writeFile(
  path.join(path.dirname(args.output), "workbook-preview.png"),
  new Uint8Array(await preview.arrayBuffer()),
);
const output = await SpreadsheetFile.exportXlsx(wb);
await output.save(args.output);
console.log(args.output);

# Sensor notebook cleaning and table recipes

Date: 2026-10-11

Request: Include sections on cleaning data and manipulating tables in different ways.

## Changes

Append two optional Markdown tutorial cells to each notebook through its shared producer.
Regenerate the repository notebooks and append the same sections to the saved Hub copies. All
existing cells, IDs, code, settings, outputs, execution counts, and top-level metadata remain
unchanged. The analysis notebook now has 28 cells; the export notebook has 10.

The analysis tutorial explains the decoder's existing cleaning policy, raw evidence, quality
flags, missingness, and a stricter coverage mask applied to a copy. It includes examples for
selecting dates and probes, filtering lazy records, grouping, joining metadata, converting
between long and wide tables, calculating changes and rolling summaries, comparing paired
observations, and saving derived tables and charts.

The export tutorial uses only its bounded preview and catalog. It explains timestamp and
numeric conversion, missing values, repeated-key inspection, column selection and renaming,
group summaries, group-wise transformations, and guarded reshaping. Preview statistics do not
describe the full export. Successful parsing does not establish physical validity.

Both tutorials explain command syntax and preserve original tables. The optional examples
remain fenced code in Markdown; readers can copy selected examples into new code cells. This
update does not run the large CSV, query InfluxDB, start an export, alter cleaning rules, or
update the Hub image or runtime helpers.

## Verification

- Execute all 14 fenced examples on small fixtures with missing values, invalid timestamps,
  parse failures, and repeated keys. Check copies, reshape results, exclusion counts, gap
  preservation, and temporary chart/table outputs.
- All 86 analysis, export, notebook-generation, and notebook-runtime tests pass.
- Ruff and format checks pass for both producers and generated notebooks.
- Compare all existing local cells before and after regeneration: identical.
- Compare each saved Hub notebook with its captured pre-update copy: all original cells and
  metadata are identical, and the two appended cells match the generated tutorial payload.
- Fresh readback verifies 28 analysis cells and 10 export cells.

Browser control could not load the updated notebooks. Extension control reported an unattached
debugger, and the native control connection later closed. Saved-file verification is complete;
visual verification of the new sections remains unavailable. Reopen the notebooks to load the
appended sections without rerunning preparation.

The adjacent evidence folder retains local and Hub snapshots, tutorial payloads, the fixture
verification script, and the append-only Hub update script.

## Follow-up: separate matric and temperature columns

Append one optional Markdown section to each producer and notebook. Analysis section 14 shows
whitespace splitting, separate numeric conversion, framed-response parsing, and selection of
separate columns from cached hourly tables. The export section uses its bounded preview.
Matric-only views drop rows based on matric alone; temperature availability does not enter that
selection. All original response fields and source tables remain intact.

Execute all seven new examples on ordinary pairs, a supported framed response, an invalid
response, an empty export preview, and an hourly table with missing temperatures. The
matric-only hourly table retains the valid matric reading whose temperature is missing. Five
notebook-generation tests, Ruff, formatting, and diff whitespace checks pass. No CSV scan or
database query is required.

Append the same sections to both saved Hub notebooks. Fresh readback confirms 29 analysis cells
and 11 export cells, with all original cells and top-level metadata unchanged. The adjacent
split-live-evidence folder retains before/after snapshots. Browser control remains unavailable;
reopen each notebook to view the appended section.

# Repeatable sensor reporting

Use this workflow to compare public sensor readings over an explicit period. It creates a
frozen source export, analysis tables, figures, and a report. The same hourly data can feed
native Google Sheets formulas and charts.

## Dependencies

Use the project Python environment. For a separate reporting environment, run these commands
from the repository root:

```bash
python3 -m venv tmp/sensor-report-venv
tmp/sensor-report-venv/bin/python -m pip install -r sensors/reporting/requirements.txt
```

The reporting tests pass with the recorded versions on Python 3.14.8. The workflow uses Pandas,
NumPy, Polars, and Matplotlib. The public export needs no account or API token.

The workbook builder uses openpyxl from the reporting requirements.

Native Google outputs need a connected Google Drive account with permission to create files.
This workflow creates private files. It does not grant sharing access.

## Export and analyze

Use offset-aware timestamps. The start is inclusive and the stop is exclusive. Freeze the stop
before exporting so every request uses the same period.

```bash
.venv/bin/python -m sensors.reporting.fetch \
  --start '2026-10-01T00:00:00-07:00' \
  --stop '2026-11-12T05:00:13Z' \
  --measurements all --workers 3 \
  --output tmp/sensor-report/snapshot

.venv/bin/python -m sensors.reporting.analyze \
  --snapshot tmp/sensor-report/snapshot \
  --output tmp/sensor-report/analysis \
  --minimum-daily-hours 18 --dry-gap-hours 6 --minimum-event-mm 1

MPLCONFIGDIR=tmp/sensor-report/mpl .venv/bin/python -m sensors.reporting.plot \
  --analysis tmp/sensor-report/analysis --output tmp/sensor-report/output/figures
```

Replace `all` with space-separated public measurement names to limit the export. The fetcher
splits long periods into windows of at most 30 days. It follows every page, including empty
decoded pages that still have a continuation offset. Failed fields keep the snapshot
incomplete. Add `--resume` with the exact original arguments to retry an interrupted export.
Completed files are reused only when their recorded hashes match. The fetcher replaces
`manifest.json` in one step after each measurement, so a stop during a write cannot leave a
partial manifest.

The analysis reuses the notebook aggregation and gap functions in
[`sensor_csv_analysis.py`](../influxdb/sensor_csv_analysis.py). An adapter supplies the public
fields, inventory, units, and quality rules. It does not decode packets again.

## Two report paths

### CLI figures and Markdown

Create a reviewed content JSON with a `title`, optional `subtitle`, and ordered `blocks`.
Supported block kinds are `heading`, `paragraph`, `bullets`, `table`, `table_ref`, and
`figure`. Figure paths are relative to the report. A paragraph can include a `url`. A heading
can include `level` and `page_break`.

```json
{
  "title": "Vineyard sensor report",
  "blocks": [
    { "kind": "paragraph", "text": "Reviewed findings for the selected period." },
    {
      "kind": "figure",
      "path": "figures/rain-soil.png",
      "caption": "Recorded rain and soil response."
    }
  ]
}
```

Generate numerical tables for the chosen dates. Keep reviewed interpretation in a separate
content template.

Tables identify source nodes and measured channels. Soil-water values use SE01-LS `soil_water`
or SE0X-LS `soil_water_1` through `soil_water_4`, in reported percent. TEROS-22
`matric_potential_kpa` is a separate measurement. Air slope comparisons use EM500-CO2
`temperature`, `humidity`, and `co2`. Preserve these distinctions in narrative and figure
captions. The workbook `Inventory` and `ReadMe` tabs retain source identities, units, and
aggregation rules.

```bash
.venv/bin/python -m sensors.reporting.tables \
  --analysis tmp/sensor-report/analysis \
  --pre-date 2026-11-02 --post-date 2026-11-10 \
  --output tmp/sensor-report/output/report-tables.json

.venv/bin/python -m sensors.reporting.assemble \
  --content tmp/sensor-report/output/report-template.json \
  --tables tmp/sensor-report/output/report-tables.json \
  --format markdown --output tmp/sensor-report/output/PUBLIC-REPORT.md
```

Use table references such as `{ "kind": "table_ref", "name": "soil_single" }`. The generated
table names are `rain`, `soil_single`, `soil_all`, `slopes`, and `completeness`.

Add `{ "kind": "table_ref", "name": "completeness" }` to show observation counts in a Markdown
report. The workbook includes the same table in its `Completeness` tab. This table separates
source rows, accepted rows and exclusions from clock-hour presence. It also shows accepted
observations per elapsed selection hour and median accepted observations per clock hour. The
elapsed rate uses the exact selection duration. Clock-hour counts include empty and partial
boundary hours. Rerun analysis to populate these new rate fields in an older inventory.

The analysis writes `hourly_observation_counts.csv.gz` on the same UTC-based grid as the
values. Zero in this file means no accepted observations. A measured zero still counts as one
accepted observation. These counts preserve both repeated local hours at daylight-saving
fallback. They do not prove a configured schedule or establish radio-loss rates. Compare them
with dated device settings and source counters before interpreting missing reports or block
differences.

Review the narrative for each new period. The renderer preserves supplied findings. It does not
invent explanations, update numbers in prose, or infer causes from a chart.

### Native Google Sheets and Google Docs

```bash
MPLCONFIGDIR=tmp/sensor-report/mpl .venv/bin/python -m sensors.reporting.prepare_sheets \
  --analysis tmp/sensor-report/analysis \
  --pre-date 2026-11-02 --post-date 2026-11-10

.venv/bin/python -m sensors.reporting.workbook \
  --analysis tmp/sensor-report/analysis \
  --output tmp/sensor-report/output/sensor-analysis.xlsx
```

The workbook contains accepted hourly summaries. Raw exported rows remain in the hashed
snapshot. Excel or Google Sheets calculates the daily formulas from the imported hourly cells.
UTC hour keys preserve both instances of the repeated local hour at daylight-saving fallback.
`workbook_sheets.py` builds the source, formula, chart data, inventory, and ReadMe sheets.
`prepare_sheets.py` chooses the comparison days, assembles the workbook, and binds chart
requests.

Import the workbook with the Google Drive connector using `native_google_sheets`. Read back its
metadata and save the spreadsheet resource as JSON. Then bind chart requests to the observed
sheet IDs:

```bash
MPLCONFIGDIR=tmp/sensor-report/mpl .venv/bin/python -m sensors.reporting.prepare_sheets \
  --analysis tmp/sensor-report/analysis \
  --pre-date 2026-11-02 --post-date 2026-11-10 \
  --spreadsheet-metadata tmp/sensor-report/spreadsheet-metadata.json \
  --requests-output tmp/sensor-report/chart-requests.json
```

Send that request array through the connector's Sheets batch-update action. Charts use native
range references. Repeated runs update the workflow's existing chart IDs. Use this operation
only on the workbook created for this workflow.

Create a native Google Doc and read its tab ID. Use the same reviewed content JSON:

```bash
.venv/bin/python -m sensors.reporting.assemble \
  --content tmp/sensor-report/output/report-template.json \
  --tables tmp/sensor-report/output/report-tables.json --format google-docs \
  --tab-id t.0 --output tmp/sensor-report/document-plan.json
```

Send `document-plan.json`'s `requests` through the connector's Docs batch-update action.
Require the document's current revision. Read the native document back and populate its table
cells from the observed indexes:

```bash
.venv/bin/python -m sensors.reporting.assemble \
  --table-plan tmp/sensor-report/document-plan.json \
  --document tmp/sensor-report/document-before-table-fill.json \
  --tab-id t.0 --output tmp/sensor-report/table-requests.json
```

Send the resulting array through the same action with the new revision. The script accepts
native Docs resources and the connector's flattened tab structure.

In Google Docs, place the cursor in the chart appendix. Select **Insert > Chart > From
Sheets**. Select the new workbook and its charts. Keep **Link to spreadsheet** checked, then
select **Import**. This preserves native source links. The Docs write action does not expose
linked Sheets chart insertion, so this final operation uses the native interface.

Linked charts are document snapshots. After changing the workbook, update its linked objects in
Google Docs. Do not claim that source edits refresh the document automatically.

## Verify both paths

Read the exact populated `Daily` rectangle from Sheets using `UNFORMATTED_VALUE`. Save the
returned range resource as JSON:

```bash
MPLCONFIGDIR=tmp/sensor-report/mpl .venv/bin/python -m sensors.reporting.verify \
  --analysis tmp/sensor-report/analysis \
  --native-daily tmp/sensor-report/native-daily.json \
  --output tmp/sensor-report/native-cli-comparison.json
```

This check compares every daily number and every missing value. It also checks local date keys.
The numeric tolerance is `1e-9`, with no relative tolerance. Render and inspect the native
Google Doc after chart insertion. Verify every chart's source spreadsheet and chart ID.

## Analysis rules

- Preserve source timestamps and raw exports. Do not fill missing observations with zero.
- Use hourly medians for non-rain measurements. Sum accepted interval rain amounts.
- Require 18 observed hours for a non-rain daily median by default. Rain sums remain explicitly
  incomplete and need at least one observation.
- Exclude unresolved-unit matric potentials and incomplete matric temperatures. Do not claim
  calibrated plant-stress thresholds.
- Keep pipe pressure in kPa and EM500 atmospheric pressure in hPa. The public alias alone does
  not determine the unit.
- Keep PurpleAir channels and estimate variants separate. Do not interpret linear wind
  direction medians as prevailing directions.

The six-hour dry gap and one-millimeter substantial-event threshold are report parameters. They
do not define a meteorological storm. Current inventory labels do not prove historical sensor
placement, equal probe depth, or equal calibration.

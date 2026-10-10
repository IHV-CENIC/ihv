# Sensor CSV analysis notebook

Date: October 10, 2026.

## Scope and ownership

The user requested a sensor-data-analysis notebook with CSV tools and chart creation. The
notebook lives in `notebooks/sensor-notebooks/sensor-data-analysis.ipynb`. The task owns its
shared helpers, generator integration, focused tests, and sensor README. The task also owns
this record and its bounded TODO and changelog entries.

The initial tree snapshot is in `sensor-data-analysis-2026-10-10/baseline/`. It records HEAD,
dirty files, unstaged changes, staged changes, and owned file baselines. Existing YOLO, Hub,
storage, and recovery work remains outside this slice. Other tasks changed shared records
during execution. Their entries and working markers remain intact. No files were staged. The
task does not publish a Hub image or change live services.

## Behavior

The notebook streams the CSV into a new selected-native Parquet file. It inventories every
source channel and retains raw values, native tags, and metadata. It decodes soil channels,
matric response framing, and ATMOS weather values. It removes duplicate weighting and excludes
conflicting keys and fault readings from aggregates. It retains rejected raw values and their
quality flags.

UTC hours precede Pacific daily summaries. Missing values stay missing. Rainfall sums unique
interval reports. Other hourly values use medians. Daily summaries require 18 observed hours by
default. The notebook creates block charts, coverage charts, paired probe comparisons,
temperature comparisons, raw excursion plots, threshold summaries, drying trends, and rainfall
timing charts. Ca remains separate from Cc. Cc block charts omit matric temperature. Other
blocks show complete and estimated matric temperatures separately. The matric reference is -500
kPa. No model is fitted.

## Validation and review

The focused suite passes 37 tests with warnings treated as errors. It runs every generated code
cell in a fresh process against a CSV fixture. The notebook generator retains exact clean
documents and rejects unknown filenames before writing. Owned Ruff checks, formatting checks,
and explicit Mypy checks pass. The prose draft scores 1.60 violations per 100 words, below the
2.5 limit. Both code-review axes pass without remaining blockers or follow-ups. The final
runtime review snapshot has SHA-256
`023150e460fae5ed9c05febe38bb036f26def7403b97eba08ef9cb2e4162ba90`.

A parity check exposed rejected matric NaNs changing Polars medians. A regression failed before
the repair and passed after it. Accepted matric aggregate inputs now require a finite value and
a valid logical key. Rejected readings become null inputs while their raw records remain
available.

The initial kernel harness emitted a TCP warning and a parent-exit warning. The final harness
uses IPC and shuts down its kernel explicitly. Historical logs remain in the evidence
directory. Final execution, complete-data parity, repository gate results, and rendered figures
are recorded below.

## Complete-data results

Every cell ran in a fresh IPC kernel against the complete CSV. The final run finished in 206
seconds without error outputs or stderr. It scanned 40,338,376 rows and retained 18,554,418
selected native rows. The source file has 11,574,346,721 bytes and zero invalid timestamps in
the inventory. Its SHA-256 matches the earlier complete-export receipt:
`5770aeb5645c181e636f4f87ccb52555e7327525f389b82f91c0cdc18bfa9b04`. Source size and
modification time remained unchanged throughout the analysis.

All 40 soil curves and four matric-potential curves match the earlier verified hourly medians.
Their missing-hour masks also match. The comparison receipt is
`sensor-data-analysis-2026-10-10/prior-chart-parity.json`. All 14 figures were visually
inspected. Detailed inspection covered B North and the raw Cc excursion. Charts include
separate temperature estimates and preserve outages in raw plots.

The executed notebook is `~/Downloads/ece514/sensor-data-analysis-executed.ipynb`. The final
tables and working files are under
`~/Downloads/ece514/sensor-data-analysis/20261010T150224Z-bab433bb/`. The 14 PNG and 14 SVG
files are under `~/Downloads/ece514/charts/sensor-data-analysis/20261010T150224Z-bab433bb/`.
Earlier run directories remain available with their original receipts.

## Repository gates

`make build` passed both frontend typechecking and the production build. `make test` passed
4,890 main tests and 148 Dagster tests, with 38 existing skips. Its JavaScript and shell checks
also passed. This broad run began before the final finite-value repair. The focused 37-test
suite ran after that repair and includes the new regression. The complete-data execution and
all 44 curve comparisons also ran after the repair. The explicit Mypy check covers all five
owned runtime and rendering modules.

Earlier lint attempts caught formatting and a conditional-import type error. The owned errors
were repaired. A concurrent task also changed TODO formatting. Its content and marker were
preserved. The final aggregate result is in `sensor-data-analysis-2026-10-10/lint-final.log`.

The named notebook task is complete. Other active repository tasks remain outside this request.
No user permission, live deployment, or model experiment remains for this slice.

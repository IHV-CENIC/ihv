# Sensor analysis notebook in JupyterHub

The original notebook searched only the current directory and its parents for analysis code.
Its CSV default pointed to the checkout root. The Sensor Data image lacked the analysis helpers
and Polars. These defaults could not run from the user home in JupyterHub.

The notebook now finds packaged helpers through `NOTEBOOK_REPO_ROOT`. Local checkout search
remains available. In Hub, the configuration cell lists saved exports under `~/sensor-exports`.
The user sets `CSV_PATH` to one of those files. No export is selected silently. This avoids
assuming that the older January through August export is complete. The local CSV default stays
at the checkout root.

Hub outputs go under `~/ece514`. Local outputs stay under `~/Downloads/ece514`. Both paths
retain the existing chart and working-file layout. The image includes Polars, the analysis
helpers, and the notebook. Startup seeds the analysis notebook only when it is absent. Existing
analysis edits survive restarts.

All 49 focused tests pass. They include full notebook execution from a Hub working directory,
explicit CSV selection, helper imports from the image payload, and saved-edit preservation.
Ruff, Mypy, Dockerfile lint, and owned formatting checks pass. Repository lint stops on an
unrelated TODO formatting change. Independent build and test checks pass with 5,058 main tests,
38 skips, and 148 additional tests.

The published image and the user server both pass the full notebook check. Each creates eight
fixture charts in PNG and SVG. The export check saves 9,384 records in CSV, JSON, and Excel.
The Hub values differ only in the Sensor Data image. The original kernels were idle before
restart. Saved notebooks have a backup in the user volume. The eight saved CSV files retain
their sizes and modification times. The analysis setup cells are updated. All other analysis
cells are retained. The export date selection is restored. Other saved notebooks retain their
hashes.

Evidence and source baselines are in `sensor-analysis-hub-2026-10-10/`. Private Hub values are
outside the checkout under `~/Downloads/ihv-health-evidence/2026-10-10-sensor-analysis-hub/`.

The last live check found a root-owned cache directory. Matplotlib could not create its cache.
The first repair Job was rejected for its node setting and added capability. The final Job uses
Pod affinity and no added capabilities. It creates only the missing Matplotlib directory with
group 100 and mode 0775. The user can write there. The Job is removed with its UID checked. A
fresh live notebook run has no error outputs or stderr. CSV selection lists all eight saved
exports and requires a choice before creating analysis outputs.

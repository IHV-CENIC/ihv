# Sensor export progress update

The notebook now shows one live progress display. It says `Exporting` while the export runs. It
shows completed batches, total batches, date coverage, and the number of records written. It
also shows an estimate of the final record count. The `~` mark identifies that estimate.
Changes in reporting rate can change it. Empty starting windows leave the estimate unavailable.

Each planned batch covers up to 24 hours. The last batch can be shorter. Each query has a
two-minute timeout. A timed-out window splits in half. Windows of one hour or less do not split
again. All pieces must finish before their daily batch counts as complete. The percentage shows
date coverage. It does not claim to measure the fraction of records exported.

The display says `Finalizing files` while files close. Only successful publication produces
`Export complete` and an exact record count. Failure or cancellation removes partial files. The
old progress callback still works. The Save the exports text explains batching and file
formats.

## Checks

All 67 focused tests pass. They cover changes in record rate, empty intervals, short final
windows, retries, cancellation, and publication timing. Ruff and Mypy pass for the changed
code. The repository lint target stops on an unrelated document's Prettier formatting. Build
and test checks pass with 4,981 main tests, 38 skips, and 148 additional tests. Image
publication passes. The published image and the user server both pass the notebook check with
9,384 records. All code cells run in CSV, JSON, and Excel. The progress display reaches
`Export complete`. The deployed Hub settings differ only in the Sensor Data image.

The local notebook kernel did not start with IPC. A second probe uses TCP and passes with 9,384
records in CSV, JSON, and Excel. The first image build was superseded after a notebook
formatting fix. That build was deleted with its UID checked. Only the second build is a
deployment candidate.

## User data

The user authorized cancellation. The export kernel was idle when checked. It did not need an
interrupt. The saved notebook has a backup in
`/home/jovyan/.sensor-export-notebook-backups/20261010T174442Z/`. Preserve its January through
September UTC selection and CSV format. Keep saved exports intact.

Changed files include the exporter, notebook generator, generated notebook, tests, guide,
changelog entry, and Sensor Data image setting. Keep unrelated work intact. Evidence is in
`tmp/tasks/notebooks/sensor-export-progress-2026-10-10/`. Private Hub settings are outside the
checkout in `~/Downloads/ihv-health-evidence/2026-10-10-sensor-export-progress/`.

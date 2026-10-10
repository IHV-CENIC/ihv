# Analysis notebook CSV selection

Status: complete for the user's saved Hub notebook and the repository template.

## Request and change

Make the persistent `sensor-exports` folder and CSV choice visible in the analysis notebook.
Section 1a now lists visible CSV files recursively under `~/sensor-exports`. It prints relative
filenames and sizes. It excludes notebook checkpoints and other hidden files. Section 1b starts
with an editable `CSV_FILE = ""` control. Its instructions include relative and absolute path
examples. Relative paths resolve from `EXPORT_DIR`, independent of the current notebook
directory. An explicit choice takes priority over `IHV_SENSOR_CSV`. The existing local fallback
remains available outside Hub.

Hub requires a choice before outputs are created or source hashing starts. File listing is a
separate step that can run with no choice. Neither listing nor size proves completeness. The
CSV files stay unchanged.

## Saved Hub update

Updated `/home/jovyan/sensor-data-analysis.ipynb` on the persistent volume without a server
restart. The patch checked the original file SHA-256 before writing. Its backup is
`/home/jovyan/.sensor-notebook-backups/20261010T212840.156893Z/sensor-data-analysis.ipynb`. The
update retained the 20 cells after setup and their saved outputs. It retained the existing cell
identities. The new listing cells have separate identities.

The notebook saves a fresh listing of eight visible CSV files. The recent export is
`20261010T205636229309Z/sensor-data.csv`, with 11,855,031,765 bytes at verification time. The
saved browser export output reported 243/243 batches and 40,334,361 observations. This confirms
export completion reported by the notebook, not independent channel completeness. The checks
cover other saved notebooks and all nine CSV files, including a hidden checkpoint. Their hashes
or file size and modification time remain unchanged, as appropriate.

The updated saved notebook SHA-256 is
`ae3b957f5bcf7de4a2b23cf27b9e850c82e24457c0953f801697185e0b5ec1d3`.

## Validation

- 51 focused tests passed across analysis, generation, image payload, and build contexts.
- Ruff lint and format, mypy, Prettier, and Markdownlint passed for the changed files.
- Executed every cell of the actual saved Hub notebook in a fresh kernel on a 37-row fixture.
  Selection used a filename relative to an overridden export directory. The kernel generated
  eight PNG and SVG charts. The fixture hash and contents remain unchanged.
- Tests cover relative and absolute choices from an unrelated working directory. They cover
  precedence over an incorrect environment variable, renamed CSV discovery, and hidden
  checkpoint exclusion. An empty Hub choice creates no output directories.

Evidence: `tmp/tasks/notebooks/sensor-analysis-csv-selection-2026-10-10/`.

## Packaging scope

The generator and generated repository notebook contain the update for the next image build.
The running immutable image retains its earlier template. This persistent file update required
no image deployment or server restart. Startup preserves an existing analysis notebook, so this
user copy will retain the change across restarts.

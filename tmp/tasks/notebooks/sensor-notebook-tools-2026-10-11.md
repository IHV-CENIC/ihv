# Sensor notebook tool overviews

Date: 2026-10-11

Request: Add overviews of the tools used in both notebooks.

## Changes

Add a tool table and workflow explanation to each introductory Markdown cell. The analysis
overview explains Polars, Pandas, NumPy, Matplotlib, display tools, standard-library tools,
shared analysis helpers, the cache, and the matric parser. It explains lazy queries, memory
use, cache reuse, and file formats.

The export overview explains InfluxDB, its client, Flux, Pandas, openpyxl, display tools,
standard-library tools, the shared exporter, and fleet metadata. It connects database queries
to batch writing, previews, and measurement discovery.

Regenerate both repository notebooks and update both saved Hub notebooks. Only introductory
Markdown changes. All code cells remain byte-identical. The live update preserves every other
cell, settings, outputs, counts, IDs, and metadata. No CSV scan, live database query, export,
or analysis rerun is required. The runtime helpers and global Hub image remain unchanged.

## Verification

- All 70 analysis, export, and notebook-generation tests pass.
- Ruff and format checks pass for both producers and generated notebooks.
- Notebook prose scores 2.20 for analysis and 1.97 for export, with no em dashes.
- The Hub update compares all content outside the introductory Markdown before saving.
- Fresh Hub readback confirms both overviews and nine tool rows per table.

Browser layout verification was unavailable after two computer-use connection timeouts. Fresh
readback verifies the saved Hub files directly. The adjacent evidence folder retains
before/after notebook snapshots and update checks.

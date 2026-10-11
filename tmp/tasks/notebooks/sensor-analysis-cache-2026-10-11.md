# Persistent sensor analysis preparation

The user asked to avoid repeating preparation of the 11 GB sensor CSV after timeouts. The old
notebook hashed the source and scanned it twice. Its completed dataset cache depended on Python
variables in one kernel.

## Change

Added `sensors/influxdb/sensor_csv_analysis_cache.py`. It owns disk receipts, source checks,
stage reuse, and detached workers. The analysis module retains shared reads, decoding,
aggregation, and plotting. Removing the cache owner would put recovery logic back in several
notebook cells. This keeps that logic in one place.

The first preparation converts the source CSV to native Parquet in one streaming scan.
Inventory and selection use that file. Partitioning reads at most 100,000 selected rows at a
time. It closes each day fragment after writing. Decoding reads all fragments for one UTC day
together. Exact-time duplicate keys, aliases, and fault flags can therefore join across
fragments. Each decoded day has a completion receipt. Hourly and daily tables have receipts
too.

Receipts are written last through an atomic replacement. Reuse checks source path, size,
modification/change times, inode, settings, relevant code, libraries, and output file metadata.
Partial or changed outputs get fresh attempt directories. Existing files are retained. Metadata
checks cannot detect edits that preserve every checked attribute. A full SHA-256 is optional
and cached. Preparation does not prove export completeness or physical sensor accuracy.

Cell 8 starts or joins a detached worker. A source lock prevents duplicate workers. The worker
continues after a notebook interrupt or kernel restart. A Hub server stop ends the worker. A
later run resumes completed stages from disk. An interrupted first CSV conversion still needs a
new conversion attempt. Completed CSV conversion avoids that source scan on later runs.

The shared producer, generated notebook, image payload list, import smoke check, and notebook
README are updated. The saved Hub notebook uses the new per-user runtime at
`~/.ihv-analysis-runtime`. Its CSV choice was preserved. The image has not been deployed
globally. CSVs and existing working files were not changed. The unrelated dirty `TODO.md` was
not edited for this task.

## Full-export verification

Source: `/home/jovyan/sensor-exports/20261010T205636229309Z/sensor-data.csv`. Its size is
11,855,031,765 bytes. Its source identity stayed unchanged. The first CSV conversion took
845.19 seconds. It saved a 167,562,579-byte native Parquet file. Inventory counted 40,334,361
source rows and no invalid timestamps. The Jan-Aug selection contains 18,547,037 rows.

The first full-size trial exposed an OOM at the broad partitioned sink. The Hub container
restarted at `2026-10-11T17:41:16Z`. The CSV conversion, inventory, and selection receipts
survived. This identifies the failure in that trial. It does not establish the cause of all
earlier notebook timeouts.

An isolated native-sink probe failed under a 3.5 GB virtual-address ceiling. The bounded
version then partitioned all selected rows in 186 batches. Observed anonymous memory during
partitioning was about 0.52 GB. An artificial ceiling also stopped decoding after 63 days with
a thread-allocation error. The normal notebook worker reused those days and finished the
remaining 157 days and aggregates in 59.20 seconds. No further Hub container restart occurred.
Post-restart memory events show no OOM. The recorded cgroup peak includes diagnostic probes and
is not a peak measurement of the final worker alone.

There are 225 completed stages, including 220 decoded days with observations. The hourly table
is 5,831 by 120. The daily table and daily coverage table are each 243 by 120. Empty dates
remain in the time grid.

A fresh process restored preparation and all tables in 7.48 seconds. The verification replaced
CSV scanning, decoding, and aggregation collection with functions that raise. They were never
called. Every Parquet path and file stat stayed unchanged. All 220 decode batches were reused
and none were rebuilt. The notebook also restored all 220 decoded files in cell 10 and reused
aggregates in cell 12.

Evidence is under `sensor-analysis-cache-2026-10-11/`: `live-completion.json`,
`warm-verification.json`, the bounded memory probe, logs, and notebook screenshots. The probe
scripts are retained as diagnostic evidence. They are not notebook entrypoints.

## Validation and review

The worker-state regression first failed: a reconnect could consume an older successful job
result. The fix publishes state before launch and selects the completed state and result under
the source lock. The regression now reports the current worker failure.

The bounded-write regression also failed before its fix. It now verifies three-row fragment
limits, total row preservation, and equality with unpartitioned decoding. Other checks cover
interrupted conversion, daily resume, changed source/settings/files, fresh-kernel reuse,
detached-worker survival, and complete fixture charts.

The focused suite passed 60 tests. After the final slice-pushdown change, the CSV and notebook
generation suite passed all 34 tests. Ruff, type checks, notebook generation, and the
repository lint gate passed. Full build and test results are recorded in
`build-test-final.log`: 5,128 tests passed and 38 were skipped. The isolated Dagster suite
passed all 148 tests. The frontend build and shell checks also passed.

Standards and Intent reviews found no remaining blocker in the bounded snapshot. Its SHA-256 is
`d296116d052b68cd283c6c427f0c33714dae0ae8058a7206d45af1dccacd4ffc`. The optional private
`_json` naming suggestion was deferred. It has no public-interface or behavior impact. Two
earlier notebook task records were formatted and shortened to pass the repository prose gate.
Their facts were retained.

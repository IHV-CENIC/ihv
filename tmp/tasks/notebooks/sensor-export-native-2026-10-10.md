# Native sensor export notebook update

The public export notebook discarded native series tags and value types. Its datetime parser
also limited timestamps to microseconds. The exporter now reads native CSV annotations. It adds
`value_type` and `source_tags_json` after the existing eleven columns. Timestamps retain
nanosecond precision. Original tag sets distinguish source records with otherwise equal visible
values. Catalogue filters and current block metadata retain their existing meaning. The
exporter does not decode responses or remove sensor sentinels.

The notebook explains these columns and the October 4 database repair. That repair restored
query access to historical readings. Saved exports do not refresh automatically. This update
preserves all saved user exports. It does not replace the September CSV on the user volume.

## Validation

All 63 focused export, generation, runtime, and image checks pass. Tests cover distinct native
identities, nanosecond timestamps, mixed integer precision, raw multiline responses, boolean
values, quoted tags, empty results, query error tables, incomplete records, batching, timeout
subdivision, and failed-export cleanup. Direct Ruff and Mypy checks pass.

A fresh March 15, 00:00–01:00 UTC export contains 9,384 records. Its native identities, tags,
timestamps, types, and values match the October 8 archived native snapshot. The hour contains
2,300 soil water and temperature records. CSV, JSON, and Excel exports all complete.

The initial live check assumed only double and string types. The source also contains long and
boolean types. The exporter retained all four types. The independent snapshot comparison
confirms their values. This was a verification assumption failure, not a dropped record.

The first aggregate stops on three long documentation source lines. Source-only line wraps
resolve the lint errors. The generated notebook remains byte-identical to the build snapshot.
The final lint, build, and test aggregate passes. It reports 4,929 main tests, 148 Dagster
tests, and 38 existing skips. The image reference update passes all ten image and profile
checks. The final lint rerun also passes.

## Scope and evidence

Owned files are the export module, its tests, notebook renderer, generated export notebook,
Notebook guide, one changelog entry, Sensor Data image reference, and this record. Preserve all
other dirty work and profile settings. Baseline copies and execution evidence are under
`tmp/tasks/notebooks/sensor-export-native-2026-10-10/`. Captured Hub values contain
configuration and have private file permissions. Do not publish those captures.

## Publication and live acceptance

The published image is
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-sensor-jupyterhub@sha256:8828611d838202c892b0352fd8d131cff917b07ad3bb29efe7697464328b7265`.
A disposable UID 1000 Job runs all four notebook code cells against this image. All three
formats retain the thirteen columns and 9,384 records, including 2,300 soil records. The
packaged notebook and exporter hashes match the frozen source hashes.

The guarded Helm upgrade changes only the Sensor Data image. All other Hub values match the
captured baseline. The user's idle server restarts through the Hub API onto the new image. All
four code cells then pass on the existing user volume. Validation outputs are under
`/home/jovyan/.sensor-export-validation-20261010/`. The original release notebook remains
unchanged during execution. Its SHA-256 is
`b461d353334b2c80036305802bebb38ee42c2a93b10bc4f6e0b85be8f1e6282e`.

The old September export retains its size and modification time. The other user notebook
retains its hash. The local generated notebook and profile image reference match the live
release. The validation fixture is deleted with its recorded UID as a deletion precondition.
The validation exports are new files. This task does not regenerate the full January–August
export on the user volume.

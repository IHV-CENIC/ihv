# Packet-permanent storage payload consolidation

One complete stdin payload now owns both packet storage checks. The `shadow` selector keeps all
selected rows. The `renamed` selector keeps the exact case-sensitive DevEUI filter and its
detailed error fields. The default remains the full shadow check. No tracked launcher
references the two retired payload filenames. The local README gives the new filename and
selector commands.

## Interface and preserved behavior

The module owns the common query, database lifecycle, integration refresh, replay conversion,
verification, and final JSON output. It uses only existing archive-service imports. Deleting it
would put the same query and loop back into two files. No new remote helper module or image is
required when the complete payload is sent on stdin.

The SQL bytes and selected column order match both original programs. Connection and cursor
closure happen before the integration repository is created. The integration refresh still runs
once, including when no rows match. That existing refresh writes snapshots into the archive.
This is not a wholly read-only diagnostic, and no live execution occurs here.

Replay conversion, normalization, device configuration, and server selection keep their
original order and exception scope. Storage exceptions remain result rows. The renamed mode
retains HTTP status, configured device ID, and error URL. Missing device IDs retain the empty
string default. Query, refresh, conversion, and configuration failures still propagate before
final output. No minimum row count, streaming output, replay, or all-stored assertion is added.

## Qualification

Immutable copies of both original programs produce twenty-eight frozen traces before the
implementation changes. Fourteen cases per selector cover exact query and lifecycle, empty
selection, mixed device identities, case-sensitive filtering, false storage results, exceptions
with and without details, missing tokens and IDs, missing API keys, and failures before the
storage check. The replacement matches every trace, including serialized JSON order and
exception text.

Three credential-free subprocess checks execute the complete payload from a foreign directory
with isolated Python. Only the existing service import names are provided. Both selectors and
the default produce the original shadow or renamed output. An unknown selector fails before any
database query or integration refresh. All thirty-two payload tests pass. The focused suite
also passes the existing containment and storage-verification tests: 80 tests total, including
the source-inventory tests and two relocated-evidence test modules. Explicit Mypy on the new
payload and scoped Ruff pass.

The first scoped Ruff pass reports one long line in the subprocess test bootstrap. The
corrected bootstrap passes formatting and lint. No runtime warning, dependency install, live
credential read, database refresh, service restart, queue change, or deployment occurs.

The earlier aggregate attempts stop at twenty-four concurrently edited Markdown files, two
stale evidence roots, the retired indexed source paths, and a concurrent notebook edit. The
unchanged original traces remain verified. Two previously clean test modules now use the new
evidence root after all thirteen relocated artifacts match their original Git bytes. Only the
three owned source paths are staged so the strict tracked-source audit sees the new payload and
both retired files. Its missing-file policy remains unchanged.

A bounded prose correction fixes the sole remaining shared lint failure in the new Dragino
collection note. All collected facts, numbers, file paths, hardware limits, and missing
originals remain unchanged. The concurrent notebook later matches its generator without this
slice changing notebook files. The final `make lint build test` exits zero. It passes 5,011
main tests and 148 Dagster tests, with eight existing skips. Both independent reviews find no
blockers. The consolidation task closes.

## Evidence

The immutable baseline, original trace generation, frozen review diff, subprocess checks, and
validation output are retained at `/tmp/ihv-packet-storage-20261010/`. The original program
hashes remain in `tests/fixtures/packet_storage_traces.json`. Unrelated notebook, sensor
export, backup, and earlier backlog changes remain outside this slice. The three owned source
paths are staged. No commit is created.

Verified private evidence archive:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-packet-storage-payload`. The
archive excludes raw credentials and the `.env` file.

The final lint rerun first finds formatting in a concurrent sensor-export progress note.
Prettier fixes whitespace only. All non-whitespace characters match its saved baseline. This
changes no notebook, export state, or prose facts.

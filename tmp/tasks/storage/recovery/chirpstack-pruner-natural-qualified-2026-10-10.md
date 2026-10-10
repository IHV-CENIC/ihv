# ChirpStack natural retention qualification

Date: 2026-10-10

## Result

The later read-only check at `08:49:07 UTC` qualifies natural use of both installed timestamp
fixes. Archive, core, and service-state launch agents each ran exactly once after the retained
before snapshot. Each completed with exit zero. The service-state receipt completed at
`08:26:29 UTC`.

The local seven-day cutoff was `20261003T082629Z`. Exactly five eligible October 3 ciphertexts
were removed: the ChirpStack and integration dumps, Redis state, and both MQTT state files.
Each absence matches the current run's removal log. All other 30 earlier paths retain their
size, mode, and modification time. All five current ciphertexts exist, match receipt sizes, and
have mode `0600`. All five installed program hashes match maintained source bytes. Their
installed metadata matches the before snapshot.

The West pruner ran and found zero eligible versions. This qualifies natural execution of both
retention fixes and real local aged-file deletion. It does not qualify aged West or East
version deletion. It adds no independent October 10 regional ciphertext readback or restore.
Escrow, backup-alert delivery, original broker client continuity, and West outage application
recovery remain open. The parent task stays in progress.

## Method and validation

The earlier `08:26 UTC` checkpoint failed the qualification gate because the service-state
agent was still running. Preserve that dated checkpoint. The same verifier now passes against
the completed run. No manual backup, prune, launch-agent restart, or outage investigation ran.

A saved Teleport connection supplied the fresh SSH bind address. The bounded read-only SSH
check exited zero in 0.54 seconds. The verifier compares before and after receipts, installed
bytes, launch-agent state, retained metadata, current ciphertext sizes and modes, and removal
logs. It rejects an active producer, stale receipt, unexpected deletion, or changed program.

All five focused retention tests pass. Repository lint passes after correcting owned Markdown
formatting. All 11 local guide and record links resolve. All five maintained source hashes
remain unchanged. Independent Standards and Intent reviews report no blockers. This slice
changes only records and guides.

## Evidence and ownership

Owned files: TODO, changelog, the core and service-state backup guides, and this record. The
immutable baseline follows the completed S3 audit and excludes all concurrent CVAT work.

Scratch evidence: `/tmp/ihv-chirpstack-pruner-natural-late-20261010/`. Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-chirpstack-pruner-natural-qualified/`.

The retained before snapshot, intermediate checkpoint, completed snapshot, byte-parity receipt,
verifier, connection receipt, and natural qualification result define this gate. Broader
regional and application recovery checks keep their existing ownership and deadlines.

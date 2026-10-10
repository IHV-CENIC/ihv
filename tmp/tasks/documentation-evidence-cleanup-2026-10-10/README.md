# Repository task evidence cleanup, October 10, 2026

## Scope

Move 206 task records and captured files into `tmp/tasks/`. This includes sensor reconciliation
reports, security audits, storage verification, vision acceptance, incident evidence, and the
Dragino research collection. Keep reusable gateway guidance in its project README.

The [relocation manifest](evidence/relocations.json) lists every original and retained path
with SHA-256 hashes. All 198 raw reports, media files, and research captures retain their
bytes. Eight Markdown records retain their facts, commands, results, limitations, and open
gates. Their links follow the new locations.

One ignored local splat screenshot moved to `tmp/tasks/splat/scratch/`. Its bytes and ignored
status remain unchanged. The versioned relocation manifest covers the 206 tracked records.

## Placement and consumers

Git tracks reviewed data in `tmp/tasks/**/evidence/`. Formatters leave captured bytes intact.
Other scratch captures and task baselines stay ignored. New local report defaults use the
retained evidence paths. Tools and executable sources stay with their project owners.

The sensor reconciliation builder reads the moved parity report and packages it at the existing
image path. Its Dockerfile, entrypoint default, and report bytes stay unchanged. Historical
report fields still name the original paths. Use the relocation manifest to resolve them. These
captured fields are records of the original run.

Maintained configuration, dashboard definitions, sensor catalogs, source CSV and GIS datasets,
vendor metadata, test fixtures, and operational manifests stay with their owners. The
ThingsBoard telemetry-key catalog remains a dashboard generator input. The separate live
inventory and variable probe exports move here as task evidence. Incident Markdown stays in the
established monitoring archive. Incident data now lives in `tmp/`.

## Verification

The file audit passes for 198 captured files and eight Markdown command-block comparisons. The
link sweep finds no new missing targets. Four pre-existing dashboard guide links now resolve.
All 160 focused tests pass. The context-only sensor build test passes with the same packaged
report bytes and mode.

The RF producer smoke writes both outputs under `tmp/` and creates missing directories. The
maintained verifier checks the retained Markdown and JSON. It passes all 25 devices, inventory
labels, gap totals, rates, report membership, and local links.

The initial repository check stops in prose scoring. Git treats the collection copy and short
power-budget redirect as new files. The checker supports explicit rename mappings, but Make did
not pass them. `PROSE_ARGS` now forwards those existing options. Scores and thresholds stay
unchanged. Scoped prose checks pass with all eight mappings.

The first aggregate lint and build checks pass. A later lint check catches an active notebook's
formatting. Its owner repairs that formatting. The next lint check passes the source checks,
including Mypy for 1,366 files, then stops on the separate sensor-export-progress task record.
That new prose scores 3.88 against the 2.5 threshold. Keep this record outside the cleanup
slice. Track its repair in the root TODO and rerun `make lint` after the owner updates it.

The first full test run reaches 3,462 passes and 30 skips before a temporary-Git fixture fails.
The validation index environment reaches that fixture and prevents creation of its normal
index. The isolated-index setting now applies only to lint. The failed test passes with the
normal environment. Two normal reruns stop at a concurrent notebook-generation mismatch, the
later run after 4,159 passes and 36 skips. The notebook comparison passes in isolation. The
final normal `make test` wrapper passes: 4,981 tests, 38 skips, and another 148 Dagster tests.
The authentication Node tests and macOS shell checks also pass.

## Standards

No documented-standard blockers remain. The RF verifier's old Markdown path and the nested
audit link in `SECURITY.md` are repaired and verified. A possible Shotgun Surgery follow-up
remains: five RF diagnostics repeat one report path. Consider a shared locator before the next
coordinated path change. This optional change is outside the evidence relocation.

## Intent

The stale RF Markdown reader was an intent blocker. Its repaired path resolves the retained
record, and the direct verifier passes. The second review finds no remaining intent blockers or
follow-ups. The checksum evidence and other task captures now live under `tmp/tasks/`.

Standards: one optional follow-up, no blockers. Intent: no remaining findings or blockers.

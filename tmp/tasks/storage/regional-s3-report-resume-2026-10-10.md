# Central report-copy resume

Date: 2026-10-10

## Scope and current result

The original Central copy Job is terminally failed. Its final log reports 252 errors, with a
last S3 PUT HTTP 403 `SignatureDoesNotMatch`. This count does not identify every missing or
wrong object. Cause remains unknown. The original East Job remains outside this resume.

A new wrapper supplies the retained selection to the original copy script. It requires the
saved list's SHA-256, 70,221 names, and the saved 194,249,053,121-byte initial size record. It
also checks the mounted original script hash. The immutable original ConfigMap retains UID
`33ccdcfe-c063-4d34-b4bc-a6167958506f`. Its mounted source matches the maintained original. The
retained source-run ID is the failed Pod UID, `87750788-316d-421b-9086-0a01f541537e`.

Only inventory acquisition changes. Original copy and check settings, resources, image digest,
private destination policy, and all-object downloaded comparison remain. The wrapper has no
West writer or deletion path. The list pins names, not source versions or an atomic snapshot.
The original initial byte count is metadata, not a new full-content proof.

## Design and acceptance

One local shell seam intercepts inventory reads. All later commands use the original native
rclone transport. Deleting the wrapper would restore a fresh inventory and lose the verified
retained selection. No full copy or completion implementation is duplicated.

All 19 focused cases pass. They exercise the actual wrapper and original shell together.
Missing or changed lists, wrong counts or bytes, script drift, invalid identities or modes, and
a wrong destination stop writes. Full-copy, failed-copy, failed-check, and omitted-check cases
retain completion and evidence gates. Raw names keep whitespace and comment characters.
Preflight mode reads both inputs and starts no copy. The manifest keeps the pinned image,
resources, namespace, region, API-token policy, and original immutable script mount.

Native server dry runs pass for the resume Job, new ConfigMap, and preflight clone. The
read-only preflight completes at 10:14:29 UTC with exit 0 on Central compute. Its
original-script check, selected-list hash, object count, size record, and no-copy marker all
match. Job UID: `c2bb1a52-d826-48b4-90a2-d0af77863fde`. Pod UID:
`e55741d6-ccc6-497b-92fd-2f2a24b07581`. This qualifies the retained input files and mounted
scripts. It does not qualify report contents, copy completion, or failure cause.

The full aggregate passes 4,882 main tests and 148 Dagster tests, with eight documented skips.
Both source review axes have no blocker. The original copy manifest remains byte-identical.
Native prelaunch checks find the same failed Central and active East identities, with no active
Central copy. Both immutable ConfigMap payloads match the reviewed source.

The full resume is created at 10:31:44 UTC. Job UID: `fda75739-d620-4048-9378-d2e8dafc3633`.
Pod UID: `902a4878-252b-4483-8649-7bf01822c9fb`. Its container starts at 10:31:49 UTC on
`hcc-nrp-pki-c1703.unl.edu`, with the pinned image and no restart. Startup logs confirm the
original-script and retained-input guards. Running state is not copy parity. The twelve-hour
Job deadline is 22:31:44 UTC. The original East deadline remains 11:33:00 UTC.

The completed preflight Job and Pod are absent after UID/resourceVersion-guarded foreground
cleanup. Its logs and metadata remain in the evidence. The new immutable ConfigMap remains for
the full resume. All original failed resources and the active East copy remain intact. A client
observation timeout will not stop or replace a Job. The next observation belongs after other
work, using the same identities.

## Validation repairs

The first setup command used system Python without PyYAML. It stopped before capturing the
baseline. The next tool created only the new wrapper before that failure was inspected. The
repository environment then captured all existing-file baselines before their edits. The new
wrapper uses an explicit null baseline and its creation receipt. Standards review records this
baseline-order exception as a process disposition. One new test docstring exceeded the
95-character line limit. Its shorter contract passes Ruff and all 19 focused cases. The first
aggregate failure remains in the evidence.

A later aggregate run finds a missing default GIS typecheck executable after Homebrew updates.
The framework has `python3.14` but lacks `python3`. The typecheck owner now keeps its existing
unversioned default when present and selects the matching versioned executable when absent.
Explicit `GIS_PYTHON` overrides remain. Captured commands preserve all other source groups and
arguments. The actual `make mypy` passes all three groups. An initial control double also
intercepted Git inventory; binding the real inventory before command capture fixes that
control. The same full aggregate gate then passes with exit 0. The typecheck owner is the
eighth owned file. A prelaunch control initially treated a hash-only receipt as a pathname.
Using the explicit original manifest path fixes that control, with its saved hash unchanged.

## Evidence and remaining gates

The owned slice contains the wrapper, Central Job manifest, focused test, maintained regional
guide, TODO, changelog, this record, and the typecheck owner. The original copy manifest
remains unchanged. No CVAT source or application operation belongs to this slice.

Scratch evidence: `/tmp/ihv-report-resume-20261010/`. Retained evidence:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-report-resume/`. The bundle
retains immutable baselines, native identities, source hashes, tests, dry runs, preflight
outcomes, and review packets. Full parity, destination-only reads, report version retention,
and a sustainable update schedule remain open until their own proofs pass.

## Later checkpoint

One read-only checkpoint follows the completed SDK and PurpleAir slices. At about 11:00 UTC,
the original East Job and Central resume remain active under their saved Job UIDs. Their Pods
are Running. The original Central Job retains its failed status and saved UID. No Job is
replaced, restarted, or deleted. The original East deadline remains 11:33:00 UTC. The Central
resume deadline remains 22:31:44 UTC.

A bounded 100-line log request returns three East lines and 60 Central resume lines. East
retains its startup list hash and metadata. The Central tail includes HTTP 403
`SignatureDoesNotMatch` failures from S3 writes. The tail is partial evidence. It does not
establish the total error count, unique failed keys, final copy result, or failure cause.
Neither active status nor startup guards prove full selected-report parity.

Further retries stay on hold until a concrete corrective change or new actionable evidence
exists. Preserve existing destinations, the original selection, and all failure evidence. Leave
both bounded Jobs under their existing deadlines. Do other backlog work before another
observation. Check the same identities when a terminal result becomes useful.

Checkpoint evidence: `/tmp/ihv-report-checkpoint-20261010-1100/`. The private
credential-inventory closeout bundle also retains these native states and log tails. No full
parity, destination-only read, version-retention, or recurring update gate closes from this
checkpoint.

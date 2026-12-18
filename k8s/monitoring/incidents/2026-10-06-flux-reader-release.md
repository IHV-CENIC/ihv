# Flux reader image release: October 6, 2026

Both packaged sensor readers now contain the shared Flux CSV parser fix. The sensor ingestion
and reconciliation images passed a real query with numeric and string tables. The old sensor
image reproduced the invalid `_time` failure on the same response. Both live API Deployments
now use the released sensor image.

## Published images and consumers

The image exports (`sensors/config/runtime-images.env`, removed on December 16) contain
immutable registry digests. The sensor image serves `map-sensor-ingestion` and
`ihv-alert-audit`. Their API and schema-check containers use the new digest. The maintained
alert API and schema manifests use the same image. Sensor deployment and schema templates
retain their image placeholders.

The reconciliation image contains the history backfill, fleet replay, PurpleAir verification,
and sensor-store audit readers. Its manual Job templates retain their image placeholders. The
map and sensor dashboard instructions load the released image exports before rendering those
templates. Server dry-run accepted the rendered templates. No backfill, repair, or schema
migration ran for this release.

The collector and notebook image contexts omit this CSV parser. They need no image change. The
notebook reader uses the InfluxDB client library. Historical release reports retain their
original image identities.

The sensor context differs from the old deployed Python source in the parser and an updated
migration-probe module. The API and authentication source files match. The API does not import
or call that probe module.

## Real mixed-table proof

Three isolated West Jobs queried the primary `/public/api/v2/query` route. They used the
existing operator-token Secret reference in the InfluxDB namespace. They mounted no claims,
used UID 10001, and requested 1 CPU and 2 GiB memory. They added no tolerations.

The fixed query window was October 5, 15:00 through 15:30 UTC. It selected the last
`temperatureF` and `sensorName` values for PurpleAir sensor `286076`. InfluxDB returned two CSV
headers and two records at `2026-10-05T15:29:39Z`. The numeric value was `69`. The string value
was `Iron Horse Vineyards`.

Both new images returned exactly those records and values. The old image returned a third
record containing the repeated header. Timestamp parsing then reproduced the original failure.
All three responses had the same CSV SHA-256. Missing and invalid tokens returned HTTP 401 in
each image. All three Jobs completed. Their evidence was archived before normal UID and
resource-version guarded deletion.

## Live rollout and preservation

Guarded patches changed only two image references in each API Deployment. Server dry-run and
live readback matched the candidates. All four new Pods passed liveness and database readiness.
Each Pod returned HTTP 401 for missing and invalid API tokens. Authenticated integration
preflight returned HTTP 204 with the existing token. Each loaded the released parser hash and
exact image digest. Both Deployments have two ready replicas.

All baseline Deployment, StatefulSet, CronJob, ConfigMap, and claim identities remain intact.
Their configuration matches the baseline, apart from the four reviewed image changes. This
comparison includes regional placement, authentication references, file pauses, and the Pacific
pause. The two earlier unfinished tasks remain open.

## Validation and evidence

The focused transport, history reader, deployment, and build-context checks passed 37 tests.
The repository gate and independent reviews are recorded in the adjacent
[release evidence](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/k8s/monitoring/evidence/2026-10-06-flux-reader-release.json).

Durable evidence is in
`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-06-flux-reader-release-20261006T191119Z/`.
It includes build exports, source hashes, probe code and results, admitted templates, guarded
patches, resource comparisons, Pod health checks, and probe cleanup records. Tokens are absent
from the release report.

## Standards

The independent Standards review found no violations, possible smells, blockers, or follow-ups.
It reviewed the frozen slice diff and excluded earlier local edits.

## Intent

The independent Intent review found no missing behavior, scope creep, blockers, or follow-ups.
Both reviews used the same frozen snapshot. Each axis reported zero findings.

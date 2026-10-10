# October 8 CVAT worker source mounts

## Scope

The server-file browser and import worker need the read-only IHV source share. The other seven
workers use their existing backend data or queues. Keep the source share off those workers so
their startup does not depend on that claim. Preserve the writable backend claim, task data,
credentials, resource settings, and replica counts.

The maintained values put the source volume and mount in the server and import settings. Both
use the same YAML anchors. The claim stays `ihv-data-cephfs-west-v1`, and the mount stays
read-only at `/home/django/share`. The backend claim stays `cvat-backend-data-west-v1`.

## Chart helper repair

The pinned CVAT 2.73.0 chart uses server settings in its shared permission initializer. A
private values-only prototype leaves missing volume references in the annotation, export, and
utility initializers. That prototype was never deployed.

The existing guarded chart patcher now passes each initializer its caller's mount list. An
empty list stays empty. The helper retains its existing server-derived resource settings. All
five callers and the helper expression must match before the patcher writes any template. The
same operation still checks all six writable backend claim consumers and the PVC guard. It
preserves the legacy claim fallback.

The first prototype omits the maintained digest-only image patch and fails YAML parsing.
Applying that existing patch repairs the diagnostic. The first comparison also retains an empty
mount key after removing the baseline source mount. The corrected comparison treats that empty
key and its absence as the same source-removal result. Both failures remain in private
evidence.

## Qualification

Focused tests cover claim fallback, atomic rejection of chart drift, and real Helm rendering.
The render checks empty worker mounts, read-only server/import access, valid volume references,
and unchanged initializer resources.

The first focused run fails an adjacent capacity check that compares the complete import
settings. The added mount keys do not change capacity. Its replacement checks the same exact
replica and resource values. Source checks now cover both local consumers and the other
workers.

A complete pinned-chart comparison changes exactly seven Deployment specifications. The only
changes remove `ihv-data` volumes and mounts, including initializer mounts. The server and
import worker specifications match exactly. All other Deployment settings match after that
source removal. No candidate was deployed during this comparison.

A full Helm preview also changes the revision-named database initializer Job. This rollout uses
seven guarded Deployment patches to limit live changes to worker source mounts. Server dry runs
verify each complete resulting specification. Each patch tests the current UID and resource
version. The maintained chart and values contain the same source-mount result for the next
normal Helm deployment.

The full aggregate exits zero. It passes 4,672 warning-strict main tests, eight existing skips,
and 148 Dagster tests. Format, lint, type, build, and the 33 focused tests pass. Both
preliminary implementation reviews report no blockers.

All seven guarded patches apply with exact resulting specifications. Each new worker Pod is
Ready and has no source volume or mount. The complete controller check preserves all 76
original identities. It permits only the seven source-mount removals. The server and import
specifications match their baseline. All 110 original claim identities and specifications
match. Task 11's 3,727,037-byte frame retains SHA-256
`a1231a28369e4bea1d778ca7b339482714caaee0cb36e9826894e81bf8280472`. The server-file browser
still lists the IHV source directory.

The first preservation read starts before the rollout checks finish. It sees the export worker
still becoming ready and fails. The check passes after all seven rollout commands return zero.
The failed sample remains in private evidence.

A 25-second `helm status` diagnostic times out. A direct release-Secret read confirms revision
38, deployed status, and unchanged stored values. The first fallback harness parses YAML values
as JSON and fails. The corrected YAML parser passes. Both diagnostic failures remain in private
evidence.

The stored Helm release stays at revision 38. This rollout changes only the seven Deployment
specifications. The maintained chart and values produce the same mount layout for the next
normal deployment. No database initialization Job was created by this rollout.

A new post-rollout canary passes fresh image import and complete image decoding. All three
annotation jobs return the written rectangle. Consensus merges the expected rectangle. The
export passes ZIP integrity, contains that rectangle, and decodes the expected image. The
quality report returns three valid annotations with no conflicts, missing annotations, or extra
annotations. The new webhook fixture verifies a `create:task` delivery with HTTP 204. Task 11's
full frame hash and the source-browser read also pass.

Both image-canary tasks and the webhook task, project, and hook are deleted with guarded
identity checks and verified HTTP 404 responses. UID-preconditioned deletion removes the
receiver Pod, Service, and Ingress. Fresh reads confirm that all three resources are absent.
The final controller check passes after the import worker's normal return to zero replicas.
Review results accompany the private evidence. The parent CVAT task stays open for coordinated
application restore and first natural daily backup runs. Evidence is in
`../../../ihv-health-evidence/2026-10-08-webdav-recovery-20261008T162227Z/worker-slice/`.

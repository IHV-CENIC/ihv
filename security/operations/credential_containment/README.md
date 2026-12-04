# Credential containment scripts

These scripts preserve the September 2026 containment workflow. Their dated results stay in
`tmp/task-credential-containment/`. Those results do not establish current credential validity
or current service health.

## Reuse limits

`consumer-inventory.py` combines managed inventory with a remote database probe. Three
historical runs timed out before remote output. The cause remains unknown. The combined helper
remains unqualified for reuse. Its partial output cannot establish a complete consumer
inventory.

`remote-inventory-probe.py` loads the same remote payload. Its historical success does not
qualify the combined helper. It also retains fixed SSH connection arguments.

`rotate-collector-tokens.py` supports interrupted recovery from its frozen plan and private
journal. Local failure tests qualify old/new server and Secret combinations, lost replies, and
reruns. This hardening does not rotate live credentials or qualify another live cutover.

## Collector recovery

Keep the same `device-token-plan.secret.json` and `collector-token-journal.json` in
`tmp/task-credential-containment/`. Run the maintained helper from the repository root:

```bash
python3 security/operations/credential_containment/rotate-collector-tokens.py
```

The helper records schedule intent before suspension. It preserves schedules that were already
suspended when the journal began. This includes interrupted historical runs without a journal.
It accepts only the two supported collectors in `ihv-cenic`. It checks the complete plan before
changing a collector. A local file lock prevents simultaneous reuse of the same journal.

Each collector stays suspended until fresh server and Secret reads match the frozen old or new
token. The helper updates only the remaining old side. UID and resource-version tests guard
Kubernetes patches. Unknown tokens, changed identities, active producers, and failed checks
stop the helper. It does not poll for an active producer to finish. Rerun after that producer
finishes. Preserve the journal and resolve a reported mismatch before reuse.

Old-token rejection and new-token acceptance must pass before schedule restoration. A
plan-specific verification Job is created while the schedule is suspended. Reruns reuse that
Job by owner and recorded UID. A missing recorded Job or replacement stops recovery. Job
creation does not prove telemetry delivery. Run `collector-proof.py` after the Job completes
for that separate live proof. The helper writes private atomic results with the existing result
fields and an added `schedule_suspended` field.

The [hardening record](../../../tmp/tasks/security/collector-token-resume-2026-10-10.md)
contains the local qualification. Completed September rotations remain historical evidence.

## Before reuse

PurpleAir has run as a Deployment since December 4, 2026. The helper suspends only CronJobs, so
it cannot stop the PurpleAir collector during a rotation. We must add Deployment support before
we rotate the PurpleAir token with it.

We must qualify the combined helper before we use its results for another credential change. We
must preserve incomplete inventory as incomplete. We must qualify interrupted collector
recovery before another collector rotation. We must reconcile server and Secret states before
restoring incomplete producers.

We must read the [local Studio connection guide](../../../STUDIO.md) before connecting to
Studio. Keep the guide outside Git. Copy it to each workstation before access. We must preserve
revoked credential status when we use historical evidence.

The
[historical closeout](../../../tmp/tasks/security/credential-inventory-closeout-2026-10-10.md)
records the unknown cause and reopening criteria for the inventory helper. The October 10
hardening record qualifies local interrupted collector recovery. A future live cutover still
needs fresh live proof.

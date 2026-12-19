# Credential containment scripts

These scripts keep the tested parts of the September 2026 containment workflow. On December 18
we deleted the one-off scripts that nothing referenced, and git history holds them. Their dated
results stay in `tmp/task-credential-containment/`. Those results do not establish current
credential validity or current service health.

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
stop the helper. It does not poll for an active CronJob producer to finish. Rerun after that
producer finishes. Preserve the journal and resolve a reported mismatch before reuse.

Old-token rejection and new-token acceptance must pass before schedule restoration. A
plan-specific verification Job is created while the schedule is suspended. Reruns reuse that
Job by owner and recorded UID. A missing recorded Job or replacement stops recovery. Job
creation does not prove telemetry delivery. Run `collector-proof.py` after the Job completes
for that separate live proof. The helper writes private atomic results with the existing result
fields and an added `schedule_suspended` field.

The weather.gov collector is a CronJob. PurpleAir has run as a Deployment since December
4, 2026. For PurpleAir the helper records the replica count, scales the Deployment to 0, and
waits up to 90 seconds for its Pod to end. Before the Pod ends, it saves the log of a cycle
that was running. The token changes only after the Pod ends. A Failed or evicted Pod does not
stop the rotation. After the token checks pass, the helper restores the recorded replica count.

The new Pod runs a cycle at start, and that cycle uses the new token. `collector-proof.py`
reads the first cycle of that Pod. It requires a success with at least one ThingsBoard write.
The PurpleAir result has `deployment`, `replicas_restored`, `replicas`, and `pod_selector` in
place of `cronjob`, `schedule_restored`, `schedule_suspended`, and `verification_job`.

A journal from before December 4 recorded the PurpleAir CronJob. The helper stops on that
journal before it scales the Deployment. A rerun after the restore scales the Deployment down
and up again. This restarts the Pod, as the two-day restart does.

The
[hardening record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/security/collector-token-resume-2026-10-10.md)
contains the local qualification. Completed September rotations remain historical evidence.

## Before reuse

Local tests qualify the PurpleAir Deployment path, but no live rotation has used it. The
PurpleAir metrics alert fires after 15 minutes without a scrape. A rotation that keeps the
Deployment at 0 replicas longer than that sends an alert.

We must qualify the combined helper before we use its results for another credential change. We
must preserve incomplete inventory as incomplete. We must qualify interrupted collector
recovery before another collector rotation. We must reconcile server and Secret states before
restoring incomplete producers.

We must read the [local Studio connection guide](../../../STUDIO.md) before connecting to
Studio. Keep the guide outside Git. Copy it to each workstation before access. We must preserve
revoked credential status when we use historical evidence.

The
[historical closeout](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/security/credential-inventory-closeout-2026-10-10.md)
records the unknown cause and reopening criteria for the inventory helper. The October 10
hardening record qualifies local interrupted collector recovery. A future live cutover still
needs fresh live proof.

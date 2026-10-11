# October 11 quarantined Map controller retirement

## Scope and identity

Retire the verified-stopped replacement Pod of the legacy `map-postgis-west` controller. Keep
the controller, wildcard fence, client quarantine, and both original claims. The parent cleanup
task remains open for historical process-stop proof and unique history.

The reachable Pod is a replacement on `pas.lasv.net.internet2.edu`. Its UID is
`05d0fca0-e641-45ca-9670-46db3d7aa6fd`. It is not the original Humboldt Pod, UID
`0cb47d48-2834-4dc8-b2f0-e7b0b66cee5e`. Neither replacement reachability nor deletion proves
the original process stopped on `cph-blade12.humboldt.edu`.

A complete `/proc` command-name scan finds no PostgreSQL process in the replacement container.
`pg_ctl status` exits three with `no server running`. Repeat this check against the same UID
before normal deletion. Preserve both outputs in private evidence.

The named ThingsBoard database and gateway Pods return `NotFound`. Their absence does not prove
original-host process stop. Their retained-object, fence, storage, and history requirements
remain open. No ThingsBoard resource changes.

## Bounded controls

The guarded hibernation request preserves the wildcard fence. Its single 45-second check exits
one. The operator reports `WaitingForHealthy`, with hibernation status `False`. Keep the failed
attempt. Do not remove the fence to make the legacy cluster healthy.

Use the documented
[CNPG 1.29 reconciliation annotation](https://cloudnative-pg.io/docs/1.29/labels_annotations/#predefined-annotations)
instead. Test the Cluster UID, resource version, and complete annotation map. Remove only this
slice's hibernation annotation. Add `cnpg.io/reconciliationLoop: disabled`. Preserve
`cnpg.io/fencedInstances: '["*"]'`.

Verify process stop again before deletion. Use normal API deletion with the replacement Pod's
UID and resource-version preconditions. Keep the default termination grace. No forced deletion,
claim removal, controller removal, stale-timeline routing, or history reuse is authorized.

## Outcome and remaining requirements

The native normal deletion completes with exit zero. No legacy Pod remains in the terminal
readback. Reconciliation is disabled, and the wildcard fence remains set. The original Humboldt
process-stop and history gates remain unqualified.

The active production Pod has UID `aefa89ec-591a-48e3-98e0-8c30e4daf07a`. Its claims are
separate from the legacy pair. Before and after checks preserve all 52 claim UIDs and
specifications. Cluster and Service UIDs and specifications remain unchanged. The client
quarantine remains unchanged. The canonical endpoint still selects the active production Pod.

The maintained legacy manifest records disabled reconciliation beside its wildcard fence.
Reapplying the legacy manifest must preserve both annotations. Keep the controller and claims.
Do not enable reconciliation, remove the fence, reuse claims, or route stale history before the
existing shutdown, isolation, and history requirements pass.

Private evidence is retained under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-11-legacy-map-controller-retirement/`.
It includes resource baselines, process outputs, guarded requests, terminal results, complete
readback, immutable review snapshots, and byte/SHA-256 inventories.

## Validation and review

The native process, normal deletion, and complete resource-preservation checks pass. The
repository aggregate and both independent review axes must pass before commit. Retain their
exact outputs with the immutable evidence inventory.

The parent task keeps the original host-return and history requirements. No new open task is
added. Unrelated notebook edits and earlier closed-row removals stay outside the commit.

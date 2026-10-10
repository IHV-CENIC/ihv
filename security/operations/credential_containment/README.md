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

`rotate-collector-tokens.py` lacks qualified recovery for an interrupted rotation. Keep its
resumable recovery task open. Completed September rotations do not qualify another cutover.

## Before reuse

You must qualify the combined helper before you use its results for another credential change.
You must preserve incomplete inventory as incomplete. You must qualify interrupted collector
recovery before another collector rotation. You must reconcile server and Secret states before
restoring incomplete producers. You must read [Studio connection guidance](../../../STUDIO.md)
before connecting to Studio. You must preserve revoked credential status when you use
historical evidence.

The
[historical closeout](../../../tmp/tasks/security/credential-inventory-closeout-2026-10-10.md)
records the unknown cause and reopening criteria. The project TODO retains collector recovery
hardening separately. No script in this directory changes as part of that closeout.

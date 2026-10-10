# Central CVAT cloud-copy continuation

The retained recovery point contains 217 exact West object versions totaling 755,365,180 bytes.
East already qualifies complete copies and a matching application restore. Central remains
incomplete after three prior attempts. The captured Central probe records intermittent HTTP 302
responses whose Location matches the same URL. Its service cause remains unknown.

## Bounded correction

The copy CLI now permits two retries for that exact Central read response. Each retry keeps
verified HTTPS, the same URL, and the same version query. It covers bucket versioning, object
HEAD, object GET, and object ACL reads. It changes no write policy, source object, destination
identity, receipt schema, retention rule, application route, claim, or schedule.

An actual SDK test catches an extra region-discovery HEAD request from a later retry handler.
The correction marks only the matched request as already redirected. It then repeats the
original request after 0.25 and 0.5 seconds. The third matching failure stops explicitly. A
different host, URL, scheme, port, operation, method, or response receives no special retry.
Other regions keep the existing SDK policy.

The focused suite passes 39 warning-strict tests. Actual installed SDK requests exercise all
four operations, eventual success, and exhausted retries. They retain exact URLs and versions
and forbid extra region discovery. Existing tests still enforce complete source and destination
hashes, private ACLs, anonymous denial, retained-object reuse, and receipt ordering. An early
synthetic response used a success XML body for an error. Correct error bodies pass the
error-code check. Ruff and explicit source Mypy pass. Full `make lint build test` passes 5,069
main tests and 148 Dagster tests, with 8 existing skips.

Review finds one verifier-bound blocker. A hard five-minute outer process deadline now kills
the verifier and its threads on expiry. Executor shutdown cannot extend that deadline. Both
corrected review axes clear the slice before live use. The record also limits its native
preflight claims to observed evidence. Repository executable source is unchanged after the
aggregate.

## Native report preflight disposition

The original East report-readback preflight Job reaches its fixed deadline at 18:36:36 UTC. Its
last container observation is `ContainerCreating`. No worker execution or proof qualifies. Its
Pod is absent; its immutable ConfigMap and terminal Job remain. No full reader, retry, image
rebuild, or node investigation starts. This separate qualification stays open until a bounded
usable runtime method exists.

## Scope and next gate

The one bounded copy starts at 18:52:24 UTC and ends with exit 1 after 25.819 seconds. It uses
the retained inventory and existing private `.env` credentials. Its sanitized failure reports
`PutObject` and HTTP 302. No complete receipt qualifies, and independent destination
verification does not run. The copy changes no production references and removes no objects or
versions. Partial objects remain preserved. This result does not establish the service cause or
prove the failed write's final object state.

Address uncertain content-addressed writes before another copy attempt. Keep the full version,
byte, privacy, and receipt checks. Every exact source version and destination body must qualify
before the Central copy gate closes. A successful copy does not qualify recurring coordinated
capture or an application restore from Central. Do not repeat the unchanged failed command.

The original report preflight's terminal evidence is published separately with complete byte
readback. Its inventory SHA-256 is
`a106c61d8eede6f7ac46d73b9194a559376acfee2d7404592483817cf21524d4`. The private archive is
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-east-report-readback-preflight-terminal`.
Central slice evidence, both review rounds, exact source, controls, and validation are retained
privately under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-cvat-central-read-retry`.

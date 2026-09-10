# ThingsBoard credential and transport review

## Required permissions

Storage verification needs telemetry reads and a trusted device identity. Retry writes already
use each device's token; they do not need the verifier's tenant-admin key. The current verifier
also reads device credentials and may resolve devices through the tenant device lookup
endpoint. Those implementation choices must be accommodated or replaced when restricting
access.

API keys inherit their user's permissions. In deployed Community Edition 4.3.1.3, a customer
account is not a strict read-only alternative: its entity permission checker allows credential
reads, RPC calls, device claims, writes, attribute writes and telemetry writes as well as
reads. All 29 current tenant devices share one customer assignment. A customer account would
restrict resource scope, but would not enforce read-only operations.

Use custom RBAC where supported or a narrow read service with explicit device and operation
allowlists for strict read-only verification. Do not label a tenant-admin or customer-user key
read-only merely because the current caller only issues GET requests. No replacement account or
credential was created during this change.

Sources: [API key permissions](https://thingsboard.io/docs/user-guide/security/api-keys/),
[version-specific customer permission implementation](https://github.com/thingsboard/thingsboard/blob/v4.3.1.3/application/src/main/java/org/thingsboard/server/service/security/permission/CustomerUserPermissions.java).

## Completed changes

- Deployed native gateway logging that omits paths, queries, headers and referrers. Suppressed
  device-route error logs because upstream failures can contain token-bearing request paths.
- Verified the real NGINX configuration before deployment; both gateway replicas are ready.
- Probed with a deliberately invalid synthetic token and query value. Both new replicas logged
  metadata-only requests, with zero request paths or probe-secret strings in the sampled logs.
- Verified HTTPS certificate validation and the expected tenant-user identity at
  `https://tb.nrp-nautilus.io`. Changed the local ThingsBoard credential file's origin to that
  HTTPS endpoint, preserving its dashboard path and mode 0600. The probe used the existing key
  and did not create a new credential or login session.
- Passed 20 native-manifest/public-transport tests, NGINX syntax validation and manifest
  formatting checks. No application image or database schema changed.

## Accepted shared HTTPS transport

The existing HTTPS endpoint terminates TLS at shared cluster ingress. Its logs are outside the
native gateway's control. Supported backend log-suppression annotations were tried on this
namespace's service and ingress, with a response marker to test configuration acceptance. The
marker did not appear. This does not establish whether the controller disabled snippets,
ignored them or uses another configuration path. The ineffective annotations were removed.
Cluster RBAC does not permit inspecting the ingress controller class; no broader privileges
were requested or used.

The user subsequently accepted shared ingress for HTTPS transport. Shared ingress logging is
not claimed to be suppressed. After certificate-verified storage reads from the production
replay container succeeded, all 27 archive sink snapshots were changed transactionally to
`https://tb.nrp-nautilus.io`. These include 26 configured device tokens. There were zero active
direct ThingsBoard integrations in ChirpStack. Tokens, payloads, other sinks and historical
cutover backups were preserved. Historical backups still contain the former HTTP destination;
do not restore that destination during a future integration rollback.

The live Weather.gov CronJob in `ihv-cenic` and its repository manifest now use HTTPS. The
PurpleAir connection secret's URL was updated without changing its tokens; its CronJob reads
that URL on the next run. Neither job was manually triggered. Scanning workload and ConfigMap
values in `nrp-thingsboard` and `ihv-cenic` found no remaining instances of the two former
public HTTP origins. This does not inventory arbitrary external clients or historical Jobs.

Fresh post-change packets passed exact source-storage verification over the configured HTTPS
route. Remaining sampled pending work was waiting for asynchronous storage, not certificate
failure. Eleven focused storage-verification and producer-deployment tests passed. No new API
key, account, password or device token was created.

## Exposure remains open

The previously created non-expiring tenant-admin key remains active. HTTPS and gateway logging
reduce future exposure but do not revoke credentials already exposed. Retained gateway logs
matched 27 currently valid device tokens; the tenant-admin key could retrieve all 29 tenant
devices' credentials. Coordinate key revocation, password/session invalidation and device-token
rotation with source archiving, replay and other producers. Preserve appropriate incident
evidence and restrict historical credential-bearing logs. No unauthorized use was established,
and available audit records cannot rule it out.

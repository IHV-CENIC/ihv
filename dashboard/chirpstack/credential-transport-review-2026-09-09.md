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

## Exposure scope and remaining limits

The exposed tenant-admin key is now disabled. Its replacement passed live storage checks. HTTPS
and gateway logging reduce future exposure but do not revoke exposed device tokens. Before
rotation, retained gateway logs matched 27 then-valid device tokens. The exposed tenant-admin
key could retrieve all 29 tenant devices' credentials. Device-token replacement is complete for
all 29 tenant devices. Preserve appropriate incident evidence and restrict historical
credential-bearing logs. No unauthorized use was established, and available audit records
cannot rule it out.

## Credential replacement on September 10

Disabled the exposed verifier key after replacing it in the archive environment and restarting
the replay worker. The old key returned HTTP 401. The replacement authenticated from the
running worker and verified stored measurements for SE0X-LS-3 and EM500-CO2-915M-3. The
replacement expires at `2026-10-10T15:25:32.157000+00:00`. Replace it before expiry to keep
storage verification running. It retains tenant-admin permissions required by the current
verifier. This does not provide strict read-only access.

No Kubernetes Secret in `ihv-cenic` or `nrp-thingsboard` contained the exposed verifier key.
The local administrative client uses password login. Key metadata and verification results are
in `tmp/task-credential-containment/`. All 29 device tokens are now replaced.

Changed the exposed administrator password and updated the local credential file with mode
`0600`. Fresh login succeeded. The old password, access token and refresh token each returned
HTTP 401. The replacement verifier key remained valid. No matching password occurred in the
scanned Secrets, ConfigMaps, Deployments or CronJobs in `ihv-cenic` and `nrp-thingsboard`. This
scan does not establish the absence of external clients.

The password-change endpoint publishes user credential invalidation in the deployed version.
The token validator checks each token against the user invalidation time. Live access and
refresh rejection confirms the tested sessions were invalidated. See the version-specific
[password-change implementation](https://github.com/thingsboard/thingsboard/blob/v4.3.1.3/application/src/main/java/org/thingsboard/server/controller/AuthController.java)
and
[token validator](https://github.com/thingsboard/thingsboard/blob/v4.3.1.3/application/src/main/java/org/thingsboard/server/service/security/auth/DefaultTokenOutdatingService.java).

Rotated 26 device tokens shared by ChirpStack and the archive. Replay was paused while the raw
archive remained active. Updated both database variable records for each device, then resumed
replay. The runtime role has read-only access to the ChirpStack device table. An initial lock
attempt failed before any token changed. The update used the existing PostgreSQL maintenance
credentials without changing runtime grants. All 26 old tokens returned HTTP 401, and all 26
replacements returned HTTP 200 for device attribute reads.

Rotated the Weather.gov and PurpleAir device tokens and updated their Kubernetes Secrets. Both
schedules were suspended with no active Jobs during replacement, then restored. Old-token
rejection and new-token acceptance passed for both devices. Started one verification Job for
each collector. Both completed. Weather.gov wrote 309 observations. PurpleAir wrote one
observation to ThingsBoard and one to InfluxDB.

Verified stored values for the same 25 archived frames after replay resumed. Seven samples
initially awaited storage during backlog recovery. The ledger showed their delivery progress,
and the repeat check passed for all 25. These cover all 25 active archive devices by DevEUI.
Apogee uses DevEUI `a8404117585fd05d`; its archived source label is `SDI-12-LS-US915-6`.
EM300-DI has authentication proof only. It has no recent sample and remains outside the
project's reconciliation and recovery scope. No new EM300-DI telemetry was written for this
check. The 14 focused transport and replay tests passed. Repository lint, Mypy and prose checks
also passed.

The user confirmed that RAK12027 is inactive and not deployed, pending future deployment. It
does not block tasks or active-fleet verification. Replaced its unused token without changing
producer configuration. The old token returned HTTP 401, and the replacement returned HTTP 200.
All 29 tenant device tokens are now replaced. The credential replacement task is complete.
Shared ingress logging and unknown external clients remain outside the verified scope. Retain
the key-renewal and permission-restriction follow-ups. Do not restore revoked credentials from
historical cutover backups.

After installing `promtool`, the full repository gate passed with 3,155 general tests and 120
Dagster tests, with no skips. Both previously skipped Prometheus checks executed. The RAK
replacement proof and final validation log are in `tmp/task-promtool/`.

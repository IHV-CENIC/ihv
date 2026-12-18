# Security audit

This repository records deployment configuration and operator setup for services reachable
through the NRP cluster. Private surfaces require application authorization or a Kubernetes
Secret-backed credential. Explicit public data needs no login. Workstation production runtimes
are prohibited except for documented foreground access intrinsic to an interactive desktop
client.

## October 30, 2026 hardening

Namespace members retain command access. Existing application login rules and approved
ThingsBoard, Map, and ChirpStack administrators remain unchanged. Public callers must not
receive infrastructure credentials or private file access. See [ADMIN.md](ADMIN.md) for active
setup procedures and the
[hardening record](tmp/tasks/security/access-hardening-2026-10-30/README.md) for dated evidence
and limits.

TiTiler serves approved public bucket prefixes without S3 credentials or a Kubernetes token.
Its guard rejects private sources and local files. Its input reader accepts only GeoTIFF. An
approved COG still returns metadata and PNG imagery without authentication.

Dagster uses a dedicated password-backed role with no server administrator attributes. It owns
its storage and map catalog objects. Authentication and private field-capture tables remain
outside that role. The initializer keeps the existing runtime password on repeated runs.

The existing CVAT owner `ordingj@sonoma.edu` is a server administrator. Coder's stored owner is
`ihvcenic@gmail.com`. Its built-in prebuild account has no owner role. Coder remains stopped.
Its deploy script initializes through a private Kubernetes tunnel before opening public
ingress.

Local credential-file candidates use mode `0600`. CVAT and Coder setup no longer put secret
values in command arguments. Protected GitLab `main` rejects force-push. CI still requires
registry/build credentials and trusts its production namespace operators. Separate build
execution is needed for stronger isolation from other production Secrets.

The shared-credential consumer inventory cannot identify every person who has copied a key.
GitLab confirms the personal operator email. Its shared owner profile exposes no email. NRP
member roles still permit credential access through infrastructure operations. This work does
not claim administrator credential isolation from trusted namespace members.

## 2026-07-12 audit

The live unauthenticated probes covered the following public endpoints:

| Surface                | Evidence                                                                                                   | Status     |
| ---------------------- | ---------------------------------------------------------------------------------------------------------- | ---------- |
| JupyterHub             | Root redirects to the CILogon flow. Checked-in values restrict IdPs and domains.                           | Protected  |
| CVAT                   | `/api/tasks` returns `401`. The public root and server metadata are login/version surfaces.                | Protected  |
| CephFS WebDAV          | Root returns `401`. The deployment reads Basic-auth credentials from a Secret.                             | Protected  |
| Dagster reports WebDAV | Root returns `401`. The deployment reads Basic-auth credentials from a Secret.                             | Protected  |
| InfluxDB               | `/api/v2/buckets` returns `401`. The root is the service login page.                                       | Protected  |
| ThingsBoard            | `/api/auth/user`, tenant-device, and customer-info API calls return `401`.                                 | Protected  |
| MCP                    | Unauthenticated `/health` and `/search` return `401`. The Secret-authenticated health check returns `200`. | Protected  |
| Nerfstudio viewer      | The viewer has no application authentication. No public routes remain and Services are ClusterIP-only.     | Local-only |

The GPU MCP Deployment now requires `ihv-mcp-api-key`. The audit applied the Secret and rollout
to the live `ihv-cenic` namespace. Its readiness and liveness checks use TCP so they do not
bypass the application API-key policy.

The audit deleted the stale Nerfstudio viewer ingress/HTTPRoute objects. The checked-in helper
no longer creates them.

## 2026-07-13 repeat sweep

The repeat sweep checked the map stack in the repository and against the live `ihv-cenic`
namespace:

| Surface               | Evidence                                                                                         | Status         |
| --------------------- | ------------------------------------------------------------------------------------------------ | -------------- |
| Map Dagster webserver | `ClusterIP` only. Scheduled in-cluster health checks own production proof.                       | Cluster-only   |
| Map STAC API          | The deployed frontend proxy serves the public read path. Direct service remains `ClusterIP`.     | Protected path |
| Map PostGIS/pgSTAC    | `ClusterIP` only. Secret-backed credentials. Production checks and repairs run as Jobs.          | Cluster-only   |
| Map reports WebDAV    | Public root returned `401`. The service reads credentials from `ihv-dagster-webdav-credentials`. | Protected      |
| Local map Compose     | PostGIS and STAC ports bind only to `127.0.0.1`. `POSTGRES_PASSWORD` is required.                | Local-only     |

The sweep found and fixed the Compose host binding: its database and STAC ports no longer bind
on all host interfaces. A regression test now protects that local-only contract.

## 2026-08-21 workstation runtime policy

Production database scans, backfills, reconciliations, credential generation, and service
supervisors run in Kubernetes. The policy change removed the map multi-service LaunchAgent and
the retired local MCP plus ngrok LaunchAgent. Heavy data-operation CLIs now reject execution
unless the Kubernetes service environment is present. The ChirpStack cross-store modules have
only one executable owner: the bounded in-cluster reconciliation Job.

[local-runtime-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/security/evidence/local-runtime-audit.json)
records the credential-free audit. Its exception list is deliberately narrow:

- Physically local storage/media.
- The off-cluster ChirpStack archive.
- Isolated development.
- Attached foreground tunnels intrinsic to QGIS, an unauthenticated Nerfstudio viewer, or the
  isolated ThingsBoard staging UI.

An exception does not permit a detached process, background supervisor, production database
scan, or production credential in a development stack.

Keep runtime credentials out of tracked files. This includes the map PostGIS Secret, Better
Auth secret, CILogon client secret, WebDAV Secret, dashboard credential files, and GitLab
token. We should rotate values previously exposed in repository history outside this
repository. Deleting them from the working tree does not revoke them.

Published HTTPS COG assets are intentionally anonymous-read data products, not interactive
portals. Keep the public-read policy limited to the two prefixes in the
[September 17 update](#s3-public-access-update-september-17-2026).

## 2026-08-21 least-privilege repeat audit

This historical audit predates the October 30 hardening below. The shared Influx notebook token
is now inactive, and TiTiler no longer receives S3 credentials.

The repeat audit checked the six named data surfaces against their live public routes, deployed
Secret references, and tracked documentation. No decoded live password, token, API key, or S3
access key matched a tracked repository file.

| Service        | Public-write evidence                                                                                                   | Deployed credential posture                                                                                                                                                                                                         |
| -------------- | ----------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ThingsBoard    | Invalid device-token telemetry and an unauthenticated API write both returned `401`.                                    | Anonymous dashboards use Public-customer read access without a reusable credential. Device ingestion still requires a per-device access token.                                                                                      |
| InfluxDB       | Unauthenticated write returned `401`. `/public/api/v2/write` and a write with the published query token returned `403`. | The checked-in notebook token queried successfully and has one bucket-read permission. Operator and ingestion writers remain runtime-only.                                                                                          |
| ChirpStack     | An unauthenticated integration-sink POST returned `401`.                                                                | The archive/replay path is intentionally a writer and keeps its Bearer token plus sink credentials outside source control. It has no end-user data credential. Direct Mac-host inspection was unavailable during this repeat audit. |
| PostGIS/pgSTAC | PostGIS and the STAC API remain `ClusterIP`. The public STAC proxy advertised `GET` only.                               | QGIS now uses `ihv_map_readonly` with read-only transactions and `SELECT` on `gis`. Stac-fastapi uses a separate login with the built-in `pgstac_read` role from pgSTAC.                                                            |
| MCP            | Unauthenticated search returned `401`. The authenticated API exposes search/fetch operations, not mutation routes.      | The API retains only its Secret-backed API key. Nightly reference sync now reads S3 with `s3-readonly-credentials`.                                                                                                                 |
| `ihv-cenic` S3 | Anonymous root listing, private-object GET, and PUT returned `403`. Listing/getting `IHV/PUBLISHED/` returned `200`.    | TiTiler and MCP reference sync use the write-denied read identity. The identity is currently bucket-wide read-only. The public bucket policy itself is limited to `IHV/PUBLISHED/`.                                                 |

The audit retains credential-free evidence in
[public-write-access-audit.json](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/security/evidence/public-write-access-audit.json).
The S3 policy helper now defaults to `IHV/PUBLISHED/` and will not restore the prior
whole-bucket anonymous-read policy. If Ceph identity policy supports per-prefix restriction,
further limit `s3-readonly-credentials` to `IHV_UPLOAD/_reference/` and `IHV/PUBLISHED/`. Its
current bucket-wide scope is read-only but broader than those two consumers need.

## S3 public access update: September 17, 2026

The bucket policy now allows anonymous listing and downloads under `IHV/` and
`IHV_UPLOAD/_unsorted/`, including future objects. This replaces the narrower public boundary
recorded in the historical audit above. The read identity remains bucket-wide read-only.
Bucket-root listing and other prefixes remain private. Anonymous writes and deletions are not
granted.

The applied policy is
[storage/config/ihv-public-read-policy.json](storage/config/ihv-public-read-policy.json). See
[ACCESS.md](ACCESS.md#read-only-object-storage) for anonymous client instructions.
[`verify_public_s3_boundary.sh`](storage/scripts/s3_admin/verify_public_s3_boundary.sh) checks
this boundary with unsigned requests.

## Anonymous sensor API: September 17, 2026

`/anonymous/v1/` on the Influx hostname serves approved numeric measurements from the standby.
The default response contains timestamps, generated sensor aliases, measurement aliases, and
numeric values. Since November 5, 2026, `include_metadata=true` also returns eleven approved
inventory fields, including device names, DevEUIs, and surveyed locations. Since December 4,
2026, `/anonymous/v1/sensors` gives the device name, block, and label once for each inventory
alias, without a standby query. It omits DevEUIs, descriptions, and locations. The API
constructs fixed Flux queries. Arbitrary query programs, raw payloads, and other source tags
remain excluded.

A dedicated standby authorization grants only read access to `ihv`. Network egress permits only
standby queries and DNS. There is no primary fallback. The existing authenticated Influx routes
retain their existing token requirements and data scope.

Status-only metrics support sustained throttling, query failure, and scrape failure alerts. See
the [public API guide](sensors/influxdb/public_api/README.md) for deployment and limits.

The shared raw Influx notebook authorization is now inactive. The old public raw-query route
returns 403. Public notebooks use only the sanitized anonymous API and export four fields:
time, stable sensor alias, approved measurement name, and numeric value by default. The Python
client can also export the approved inventory metadata. Raw-query notebooks require a personal
read token. Existing ingestion and operator tokens remain active.

Project NetworkPolicies restrict private control services to project workloads and exclude Hub
single-user Pods. Kafka and ZooKeeper accept only their own namespace's traffic. These
restrictions close direct cluster paths around application authorization. Public application
login and device-ingestion routes retain their existing behavior.

Ordinary notebook storage now includes only public `IHV` and `IHV_UPLOAD/_unsorted` subpaths.
The CVAT backend claim, its server signing key, private tasks, shared-volume root, and recovery
directories are excluded. No user notebook server was running at cutover. Removing prior mounts
cannot revoke historical copies; review signing-key and provider-token rotations with their
consumers before claiming that copied credentials are invalid.

The specifically exposed CVAT signing key has now been rotated. Running settings reject the old
key with no fallback; account passwords and stored annotation data are unchanged. The former
shared Hugging Face token had write scope and belonged to `joeording3@gmail.com`. It has been
revoked at the issuer, verified unauthorized, and removed from Kubernetes. Future gated model
downloads require personal credentials or a newly scoped operator token.

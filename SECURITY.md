# Security audit

This repository records deployment configuration and operator setup for services reachable
through the NRP cluster. Public surfaces must use an application login or a Kubernetes
Secret-backed credential. Workstation production runtimes are prohibited except for documented
foreground access intrinsic to an interactive desktop client.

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

[local-runtime-audit.json](tmp/tasks/security/evidence/local-runtime-audit.json) records the
credential-free audit. Its exception list is deliberately narrow:

- Physically local storage/media.
- The off-cluster ChirpStack archive.
- Isolated development.
- Attached foreground tunnels intrinsic to QGIS, an unauthenticated Nerfstudio viewer, or the
  isolated ThingsBoard staging UI.

An exception does not permit a detached process, background supervisor, production database
scan, or production credential in a development stack.

Keep runtime credentials out of tracked files. This includes the map PostGIS Secret, Better
Auth secret, CILogon client secret, WebDAV Secret, dashboard credential files, and GitLab
token. You should rotate values previously exposed in repository history outside this
repository. Deleting them from the working tree does not revoke them.

Published HTTPS COG assets are intentionally anonymous-read data products, not interactive
portals. Keep that public-read policy limited to the published prefix.

## 2026-08-21 least-privilege repeat audit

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
[public-write-access-audit.json](tmp/tasks/security/evidence/public-write-access-audit.json).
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
[storage/ihv-public-read-policy.json](storage/ihv-public-read-policy.json). See
[ACCESS.md](ACCESS.md#read-only-object-storage) for anonymous client instructions.

## Anonymous sensor API: September 17, 2026

`/anonymous/v1/` on the Influx hostname serves approved numeric measurements from the standby.
The API constructs fixed Flux queries and returns only timestamps, generated sensor aliases,
measurement aliases, and numeric values. It does not accept arbitrary query programs. Device
IDs, names, raw payloads, coordinates, and other source tags are excluded.

A dedicated standby authorization grants only read access to `ihv`. Network egress permits only
standby queries and DNS. There is no primary fallback. The existing authenticated Influx routes
retain their existing token requirements and data scope.

Status-only metrics support sustained throttling, query failure, and scrape failure alerts. See
the [public API guide](sensors/influxdb/public_api/README.md) for deployment and limits.

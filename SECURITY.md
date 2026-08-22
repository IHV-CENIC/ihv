# Security audit

This repository records deployment configuration and operator setup for services that are
reachable through the NRP cluster. Public surfaces must use an application login or a
Kubernetes Secret-backed credential. Workstation production runtimes are prohibited except for
documented foreground access intrinsic to an interactive desktop client.

## 2026-07-12 audit

The live unauthenticated probes covered the following public endpoints:

| Surface                | Evidence                                                                                                   | Status     |
| ---------------------- | ---------------------------------------------------------------------------------------------------------- | ---------- |
| JupyterHub             | Root redirects to the CILogon flow; checked-in values restrict IdPs and domains.                           | Protected  |
| CVAT                   | `/api/tasks` returns `401`; the public root and server metadata are login/version surfaces.                | Protected  |
| CephFS WebDAV          | Root returns `401`; the deployment reads Basic-auth credentials from a Secret.                             | Protected  |
| Dagster reports WebDAV | Root returns `401`; the deployment reads Basic-auth credentials from a Secret.                             | Protected  |
| InfluxDB               | `/api/v2/buckets` returns `401`; the root is the service login page.                                       | Protected  |
| ThingsBoard            | `/api/auth/user`, tenant-device, and customer-info API calls return `401`.                                 | Protected  |
| MCP                    | Unauthenticated `/health` and `/search` return `401`; the Secret-authenticated health check returns `200`. | Protected  |
| Nerfstudio viewer      | The viewer has no application authentication; no public routes remain and Services are ClusterIP-only.     | Local-only |

The GPU MCP Deployment now requires `ihv-mcp-api-key`; the Secret and rollout were applied to
the live `ihv-cenic` namespace. Its readiness and liveness checks use TCP so they do not bypass
the application API-key policy.

The stale Nerfstudio viewer ingress/HTTPRoute objects were deleted; the checked-in helper no
longer creates them.

## 2026-07-13 repeat sweep

The map stack was rechecked in the repository and against the live `ihv-cenic` namespace:

| Surface               | Evidence                                                                                     | Status         |
| --------------------- | -------------------------------------------------------------------------------------------- | -------------- |
| Map Dagster webserver | `ClusterIP` only; scheduled in-cluster health checks own production proof.                   | Cluster-only   |
| Map STAC API          | The deployed frontend proxy serves the public read path; direct service remains `ClusterIP`. | Protected path |
| Map PostGIS/pgSTAC    | `ClusterIP` only; Secret-backed credentials; production checks and repairs run as Jobs.      | Cluster-only   |
| Map reports WebDAV    | Public root returned `401`; credentials are read from `ihv-dagster-webdav-credentials`.      | Protected      |
| Local map Compose     | PostGIS and STAC ports are explicitly bound to `127.0.0.1`; `POSTGRES_PASSWORD` is required. | Local-only     |

The sweep found and fixed the Compose host binding: its database and STAC ports no longer bind
on all host interfaces. A regression test now protects that local-only contract.

## 2026-08-21 workstation runtime policy

Production database scans, backfills, reconciliations, credential generation, and service
supervisors run in Kubernetes. The map multi-service LaunchAgent and the retired local MCP plus
ngrok LaunchAgent were removed. Heavy data-operation CLIs now reject execution unless the
Kubernetes service environment is present, and the ChirpStack cross-store modules have only one
executable owner: the bounded in-cluster reconciliation Job.

The credential-free audit is recorded at `security/reconciliation/local-runtime-audit.json`.
Its exception list is deliberately narrow: physically local storage/media, the off-cluster
ChirpStack archive, isolated development, and attached foreground tunnels intrinsic to QGIS, an
unauthenticated Nerfstudio viewer, or the isolated ThingsBoard staging UI. An exception does
not permit a detached process, background supervisor, production database scan, or production
credential in a development stack.

The map PostGIS Secret, Better Auth secret, CILogon client secret, WebDAV Secret, dashboard
credential files, and GitLab token are runtime credentials and must not be populated in tracked
files. Values that were previously exposed in repository history should be rotated outside this
repository; deleting them from the working tree does not revoke them.

Published HTTPS COG assets are intentionally anonymous-read data products and are not treated
as interactive portals. Keep that public-read policy limited to the published prefix.

## 2026-08-21 least-privilege repeat audit

The six named data surfaces were rechecked against their live public routes, deployed Secret
references, and tracked documentation. No decoded live password, token, API key, or S3 access
key matched a tracked repository file.

| Service        | Public-write evidence                                                                                                    | Deployed credential posture                                                                                                                                                                                                         |
| -------------- | ------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ThingsBoard    | Invalid device-token telemetry and an unauthenticated API write both returned `401`.                                     | Anonymous dashboards use Public-customer read access without a reusable credential; device ingestion still requires a per-device access token.                                                                                      |
| InfluxDB       | Unauthenticated write returned `401`; `/public/api/v2/write` and a write using the published query token returned `403`. | The checked-in notebook token queried successfully and has one bucket-read permission; operator and ingestion writers remain runtime-only.                                                                                          |
| ChirpStack     | An unauthenticated integration-sink POST returned `401`.                                                                 | The archive/replay path is intentionally a writer and keeps its Bearer token plus sink credentials outside source control; it has no end-user data credential. Direct Mac-host inspection was unavailable during this repeat audit. |
| PostGIS/pgSTAC | PostGIS and the STAC API remain `ClusterIP`; the public STAC proxy advertised `GET` only.                                | QGIS now uses `ihv_map_readonly` with read-only transactions and `SELECT` on `gis`; stac-fastapi uses a separate login granted pgSTAC's built-in `pgstac_read` role.                                                                |
| MCP            | Unauthenticated search returned `401`; the authenticated API exposes search/fetch operations, not mutation routes.       | The API retains only its Secret-backed API key. Nightly reference sync now reads S3 with `s3-readonly-credentials`.                                                                                                                 |
| `ihv-cenic` S3 | Anonymous root listing, private-object GET, and PUT returned `403`; listing/getting `IHV/PUBLISHED/COG/` returned `200`. | TiTiler and MCP reference sync use the write-denied read identity. The identity is currently bucket-wide read-only; the public bucket policy itself is limited to `IHV/PUBLISHED/COG/`.                                             |

Credential-free evidence is retained in
[`security/reconciliation/public-write-access-audit.json`](security/reconciliation/public-write-access-audit.json).
The S3 policy helper now defaults to `IHV/PUBLISHED/COG/` and will not restore the prior
whole-bucket anonymous-read policy. If Ceph identity policy supports per-prefix restriction,
further limit `s3-readonly-credentials` to `IHV_UPLOAD/_reference/` and `IHV/PUBLISHED/COG/`;
its current bucket-wide scope is read-only but broader than those two consumers need.

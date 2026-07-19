# Security audit

This repository records deployment configuration and operator setup for services that are
reachable through the NRP cluster. Public surfaces must use an application login, a Kubernetes
Secret-backed credential, or a local-only port-forward.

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

| Surface               | Evidence                                                                                             | Status     |
| --------------------- | ---------------------------------------------------------------------------------------------------- | ---------- |
| Map Dagster webserver | `ClusterIP` only; no public Ingress or HTTPRoute; loopback port-forward returned `/server_info` 200. | Local-only |
| Map STAC API          | `ClusterIP` only; no public Ingress or HTTPRoute; loopback port-forward returned `/` 200.            | Local-only |
| Map PostGIS/pgSTAC    | `ClusterIP` only; Secret-backed credentials; loopback port-forward accepted TCP connections.         | Local-only |
| Map reports WebDAV    | Public root returned `401`; credentials are read from `ihv-dagster-webdav-credentials`.              | Protected  |
| Local map Compose     | PostGIS and STAC ports are explicitly bound to `127.0.0.1`; `POSTGRES_PASSWORD` is required.         | Local-only |

The sweep found and fixed the Compose host binding: its database and STAC ports no longer bind
on all host interfaces. A regression test now protects that local-only contract.

The map PostGIS Secret, Better Auth secret, CILogon client secret, WebDAV Secret, dashboard
credential files, and GitLab token are runtime credentials and must not be populated in tracked
files. Values that were previously exposed in repository history should be rotated outside this
repository; deleting them from the working tree does not revoke them.

Published HTTPS COG assets are intentionally anonymous-read data products and are not treated
as interactive portals. Keep that public-read policy limited to the published prefix.

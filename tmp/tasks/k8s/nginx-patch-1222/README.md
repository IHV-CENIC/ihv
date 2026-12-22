# nginx security patch, December 22

## Finding

On November 20 at 09:42 UTC, the NRP account `serverA/users/34552731` ran `kubectl set image`
on two Deployments in `nrp-thingsboard`. Our account is `serverE/users/415358`.

| Deployment                   | Before                | After November 20     | Repo before today     |
| ---------------------------- | --------------------- | --------------------- | --------------------- |
| `thingsboard-native-gateway` | `nginx:1.28.0-alpine` | `nginx:1.30.7-alpine` | `nginx:1.28.0-alpine` |
| `influx-read-proxy`          | `nginx:1.25-alpine`   | `nginx:1.31.9-alpine` | not in the repo       |

The change came two days after the nginx security release of November 18, which fixed 10 CVEs
in 1.30.7 and 1.31.9. It was not a PHP fix. No PHP container runs in `ihv-cenic` or
`nrp-thingsboard`.

The [nginx advisories](https://nginx.org/en/security_advisories.html) list two later releases:

- November 23: 1.30.8 and 1.31.10 fix CVE-2026-132779.
- December 9: 1.30.9 and 1.31.11 fix CVE-2026-137663, CVE-2026-141128, CVE-2026-141132,
  CVE-2026-141133, CVE-2026-141135, and CVE-2026-141138.

So both live images still had 7 open CVEs, and the repo pin of the gateway had 38.

## Change

Both services now run
`nginx:1.30.9-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`,
the newest stable build. The proxy moves from the mainline line to the stable line, so both
services follow one line.

- `sensors/thingsboard/k8s/native/04-application.yaml` holds the gateway pin.
- `sensors/influxdb/influx-read-proxy-west.patch.yaml` now holds the proxy image as well as its
  placement. The full proxy Deployment is still not in the repo.

## Qualification

The live ConfigMaps `thingsboard-native-gateway` and `influx-read-proxy` equal the repo copies.
Two Pods ran `nginx -t` on the new image with each live ConfigMap on
`exp-19-11.sdsc.optiputer.net`. Both passed: [gateway](nginx-t-gateway.log),
[proxy](nginx-t-proxy.log). We deleted the two Pods after we saved their
[gateway](nginx-t-gateway.yaml) and [proxy](nginx-t-proxy.yaml) specifications.

A server-side diff showed only the image change for each Deployment, with the NRP username
annotation: [gateway diff](gateway.diff), and `proxy-before.json` against
`proxy-after-dryrun.json` for the proxy.

## Rollout

| Deployment                   | Start (UTC) | Done (UTC) | Evidence                       |
| ---------------------------- | ----------- | ---------- | ------------------------------ |
| `thingsboard-native-gateway` | 20:18:50    | 20:19:03   | [apply log](gateway-apply.log) |
| `influx-read-proxy`          | 20:19:09    | 20:19:27   | [apply log](proxy-apply.log)   |

Both new Pods of each Deployment were Ready with no restart. The public paths answered as
before at 20:19 UTC: [health](health-2020.txt).

- `https://tb.nrp-nautilus.io/` and `http://thingsboard.nrp-nautilus.io:8080/` gave 200.
- A GET of the POST-only `/api/noauth/oauth2Clients` gave 405 on both hosts.
- `https://nrp-thingsboard-influxdb.nrp-nautilus.io/health` gave 200, and `/ping` gave 204.
- The new gateway Pods logged no error. Their access log is off.

For a rollback, run `kubectl -n nrp-thingsboard rollout undo deployment/<name>`.
`gateway-before.yaml` and `proxy-before.json` hold the earlier objects.

## Other nginx images

| Image                            | Where                                             | nginx  | Open CVEs |
| -------------------------------- | ------------------------------------------------- | ------ | --------- |
| `map-frontend`                   | `map-ihv-cenic.nrp-nautilus.io` and local compose | 1.30.4 | 22        |
| `splat-review`                   | `map-ihv-cenic.nrp-nautilus.io`                   | 1.30.4 | 22        |
| `cvat-frontend` (`cvat/ui` base) | `cvat-ihv-cenic.nrp-nautilus.io`                  | 1.31.7 | 17        |

The map frontend, the Splat review viewer, and the local compose frontend use
`nginxinc/nginx-unprivileged`. Docker Hub stopped that copy at 1.30.6 on October 19. The same
project now publishes `ghcr.io/nginx/nginx-unprivileged`, which has `1.30.9-alpine3.24` with
user 101 and port 8080, as before. The CVAT frontend gets nginx from the CVAT UI release.

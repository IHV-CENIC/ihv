# Version audit and admin change watch, December 22

## Requests

On December 22 we asked for three things:

1. A weekly scheduled audit of our packages and dependencies. We stay on the latest stable
   version of each one, unless we have a compelling reason to choose another version.
2. Monitoring and alerts for changes that NRP cluster admins make to our workloads. Admins can
   stop Pods that run vulnerable code. Use the records of the PHP vulnerability event of
   October or November, if we have any.
3. Later: watch the NRP admin email and Slack announcements.

## What we have now

- No scheduled audit exists. The GitLab project has no pipeline schedule, and no CronJob audits
  versions. `dev.tools.image_pins report` checks only that our own pins agree with each other.
  `dev.tools.check_exiftool_pin` checks one tool each quarter.
- The repo holds 8 `requirements.txt` files, `requirements-dev.txt`,
  `requirements-dagster.txt`, one `pyproject.toml`, 5 `package.json` files, and 54 Dockerfiles.
- The repo has no record of the PHP event. No PHP container runs in `ihv-cenic` or
  `nrp-thingsboard`. Prometheus keeps no sample from November 20, and the alert audit query
  reads only the newest 1,000 deliveries.

## Traces of the November 20 change

The admin change of November 20 left three traces on each Deployment. All three stayed for 32
days, until our apply on December 22 replaced the first two.

| Trace                        | Gateway and proxy on December 22, before our apply     |
| ---------------------------- | ------------------------------------------------------ |
| `nrp.ai/username` annotation | `http://cilogon.org/serverA/users/34552731`, not ours  |
| `managedFields` entry        | manager `kubectl-set`, `Update`, 2026-11-20T09:42:48Z  |
| ReplicaSet history           | a ReplicaSet created 09:42:48 with the new nginx image |

The NRP admission webhook writes the account of the last writer in `nrp.ai/username`. Our
account is `serverE/users/415358`. Our service accounts and the Kubernetes controllers also
appear there, with names that start with `system:`. On December 22 at 20:30 UTC, no object in
either namespace had another human account as its last writer.

The saved objects in [nginx-patch-1222](../nginx-patch-1222/README.md), `gateway-before.yaml`
and `proxy-before.json`, can serve as test fixtures.

A Pod delete with no object change leaves only Kubernetes events, which expire after about 1
hour. The ReplicaSet controller logs `SuccessfulDelete` when it removes a Pod for a rollout or
a scale-down. An eviction or a node drain has its own event. A `Killing` event with none of
these causes is the sign of a direct Pod delete.

## Version policy

Each dependency uses its latest stable release. A version that is not the latest stable needs a
hold with a reason and a review date. Examples of a compelling reason:

- An upstream release that we have not qualified yet, for a database major version.
- A vendor image that sets the version, such as the nginx in the CVAT UI image.
- A known fault in the latest release.

For nginx, the stable line is the even minor line, such as 1.30.

## Plan

1. **Weekly dependency audit.** A GitLab pipeline schedule runs one CI job each Monday at 15:00
   UTC. It reports these items against `dev/config/version-holds.json`:
   - Python: `pip-audit` for known vulnerabilities, and each pin that is behind the newest PyPI
     release.
   - npm: `npm audit` and `npm outdated` for each lock file.
   - Images: each third-party image pin whose registry has a newer stable tag of the same
     variant.
   - Install-script pins, such as ExifTool.

   The job fails when it finds an item that no hold covers, and GitLab emails the owner of the
   schedule about the failed pipeline. A Slack post from CI needs the IHV webhook in a masked
   CI variable. The report is a job artifact.

2. **Admin change watch.** A CronJob in `ihv-cenic` runs every 15 minutes with a read Role in
   both namespaces. It fails when it finds one of these:
   - A workload whose `nrp.ai/username` is a human account that the allow list does not name.
   - A `Killing` event on a Pod with no rollout, scale-down, eviction, or drain as its cause.
   - A maintained workload that is gone, or that has fewer replicas or another suspend state
     than its manifest. The consumer index of the node registry lists 86 maintained workloads.

   A failed run fires our CronJob failure alert, which sends email and posts to the IHV Slack.
   The finding clears when we apply our manifest again or acknowledge it in the watch
   ConfigMap.

3. **Weekly live parity report.** The same watch, once a week, lists each live workload image
   that differs from the repo, and each live workload with no repo manifest. The Influx read
   proxy is one such workload today.

4. **Later.** Read the NRP admin announcements from email and Slack, and link each one to the
   watch findings.

## First run

We ran `python3 -m dev.tools.dependency_audit` on our Mac at 21:00 UTC on December 22, with
`.venv` and `map/.venv` as the Python environments. Every lookup answered, and the run took
about 1 minute.

| Kind            | Open | Held |
| --------------- | ---- | ---- |
| `image`         | 43   | 0    |
| `image-major`   | 9    | 5    |
| `image-source`  | 0    | 0    |
| `pypi`          | 38   | 0    |
| `npm`           | 26   | 0    |
| `vulnerability` | 11   | 0    |
| `exiftool`      | 0    | 0    |

- The three holds keep the PostgreSQL and PostGIS major lines until March 22. The same images
  are behind in their own lines: ThingsBoard runs PostgreSQL 16.9, and 16.16 is out.
- `cvat/server` and `cvat/ui` v2.84.0 are behind v2.87.0, so the CVAT UI image is a finding and
  not a hold. Its nginx 1.31.7 with 17 open CVEs is in the
  [nginx patch record](../nginx-patch-1222/README.md#other-nginx-images).
- The source check finds the move of the unprivileged nginx copy. The Docker Hub copy stops at
  1.30.6 and nginx has 1.30.9.

Advisories in files that our images install:

| Package             | Version   | File                                        | Highest severity | Fixed in   |
| ------------------- | --------- | ------------------------------------------- | ---------------- | ---------- |
| `certifi`           | 2026.7.22 | `sensors/influxdb/runtime/requirements.txt` | Critical         | 2026.10.18 |
| `urllib3`           | 2.7.0     | `sensors/influxdb/runtime/requirements.txt` | High             | 2.8.0      |
| `hono`              | 4.13.14   | `map/better_auth/package-lock.json`         | Moderate (6)     | 4.13.26    |
| `@hono/node-server` | 2.1.5     | `map/better_auth/package-lock.json`         | Moderate (2)     | 2.1.6      |
| `better-auth`       | 1.7.14    | `map/better_auth/package-lock.json`         | High             | 1.7.16     |
| `vite`              | 8.3.5     | `map/frontend/package-lock.json`            | Critical         | 8.3.7      |

The certifi advisory covers emSign root certificates whose intermediate keys leaked. The vite
advisory affects only a development server that listens on the network. The other five
advisories are for distributions in our local environments: `django`, `filelock`, `pillow`,
`pypdf`, and `tornado`. The CI job checks the environments of the check image instead.

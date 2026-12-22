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

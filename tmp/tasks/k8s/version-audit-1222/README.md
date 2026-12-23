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

## Advisory fixes

| Image                 | Commit      | Change                                                                        |
| --------------------- | ----------- | ----------------------------------------------------------------------------- |
| `ihv-influx-runtime`  | `6ccb7f7ff` | `certifi` 2026.11.20 and `urllib3` 2.8.1                                      |
| `ihv-map-better-auth` | `7862e1b23` | `better-auth` 1.7.31, `hono` 4.13.28, `@hono/node-server` 2.1.13, `pg` 8.23.1 |
| `ihv-map-frontend`    | `cef9bc953` | `vite` 8.4.5 and the `better-auth` client 1.7.31                              |

Pipeline 99539 published the Influx runtime at 21:27 UTC on December 22 as
`ihv-influx-runtime@sha256:0e31506294b474f6e865388f4322d5df2efffa779d86942dfb3771ddd740d5cd`. A
verify Pod (UID `3c3109b3-5753-4fad-ab13-714c953ba2d2`) found `certifi` 2026.11.20, `urllib3`
2.8.1, and `influxdb-client` 1.50.0, and `pip check` passed. The new CA bundle has 113
certificates, against 121 before. It drops the emSign ECC Root CA C3 and G3 and the emSign Root
CA C1, and keeps the emSign Root CA G1. A server-side diff of each of the seven manifests in
`nrp-thingsboard` changes only the image: six CronJobs and the bridge Deployment.

npm audit finds no advisory in the auth service lock or the frontend lock. The auth Deployment
runs `node src/migrate.js` in an init container before each start. Between better-auth 1.7.14
and 1.7.31, the core table definitions and the schema files of our three plugins (`admin`,
`genericOAuth`, and `jwt`) are the same, so the migration has nothing to add. The Node suite
passed against PostgreSQL with no skips, which includes the fresh and legacy schema flows.

Pipeline 99541, the auth publish, was canceled when pipeline 99542 started, because a new
pipeline on `main` cancels the pending jobs of an older one. We retried its job as 213487 after
the frontend job of 99542 started. A later push canceled that retry too, so we retried it once
the frontend job ended, and it ran as job 213493.

Job 213493 published
`ihv-map-better-auth@sha256:6abe504c51557c7f76da55905f908b56c8d3489e8acae133cff06911aa66d0ef`
at 21:40 UTC. A verify Pod (UID `175756cf-f39b-4166-8c39-2ba5f87fd34f`) found `better-auth`
1.7.31, `@better-auth/core` 1.7.31, `hono` 4.13.28, `@hono/node-server` 2.1.13, and `pg`
8.23.1, and `node --check` passed on `server.js` and `migrate.js`. A server-side diff of
`map/k8s/better-auth.yaml` changes only the image of the init container and the main container.
Job 213486 published
`ihv-map-frontend@sha256:5f3f8e28f145b090763233f7bafa0c6ee9a37648b4ce6e0a9b40cdcb19f94ac4`.

## Open findings

We work through the open findings in batches. Each batch updates what we can test without a
rollout, or adds a hold with a reason that a file or an upstream release states.

### Batch 1: development tools

| Change                                                | Check                                                    |
| ----------------------------------------------------- | -------------------------------------------------------- |
| Prettier 3.9.6 to 3.10.3                              | Prettier changes no tracked file that `make lint` checks |
| markdownlint-cli2 0.24.1 to 0.25.0                    | 0 issues in 310 Markdown files                           |
| markdownlint 0.42.1 to 0.42.2                         | as above                                                 |
| `cryptography` bound `>=50.0.0,<51` to `>=51.0.1,<52` | 19 TLS probe tests pass in `.venv` and `map/.venv`       |

We installed the root npm tools with npm 12.0.2, and `npm audit` finds nothing. Commit
`8b339e428` added the old `cryptography` bound with no stated reason, and only the TLS probe
test imports the package.

New holds in `dev/config/version-holds.json`:

| Kind            | Name          | Reason                                                                 | Review     |
| --------------- | ------------- | ---------------------------------------------------------------------- | ---------- |
| `pypi`          | `jupyterhub`  | The newest stable JupyterHub chart, 4.5.0, ships JupyterHub 5.5.5      | 2027-03-22 |
| `pypi`          | `cvat-cli`    | The comment in `requirements-dev.txt` keeps the CLI on the CVAT server | 2027-03-22 |
| `pypi`          | `cvat-sdk`    | The SDK stays with the CLI and the server, v2.84.0                     | 2027-03-22 |
| `vulnerability` | `PyPI:pillow` | OSV lists no fixed release for GHSA-rr9w-vmjp-9cg9 (moderate)          | 2027-01-22 |

The CVAT server and UI image findings stay open, so the CVAT upgrade stays in the report.

The local advisories came from distributions that other packages require: `django` 6.1.3
through `django-stubs`, `filelock` 4.2.9 through `huggingface_hub`, and `tornado` 6.6 through
`jupyterhub` and `ipykernel`. `pypdf` 7.0.0 was a stray install in `.venv` that no requirement
names. We raised them in both local environments to `django` 6.1.4, `filelock` 4.3.0, `pypdf`
7.2.0, and `tornado` 6.6.1, and `pip check` passes.

| Kind            | Open before | Open after | Held after |
| --------------- | ----------- | ---------- | ---------- |
| `pypi`          | 38          | 32         | 3          |
| `npm`           | 26          | 19         | 0          |
| `vulnerability` | 11          | 0          | 1          |

The check image was built on December 19 and keeps the transitive versions of that day, because
`prepare_check_checkout.sh` leaves a satisfied requirement alone. We rebuild it so that the
weekly job sees the same fixes.

### Check image

Job 213520 of pipeline 99552 published
`ihv-ci-check@sha256:64d2c08fd06b9bdc4903bf671238d3b05f72ab9d94c557a01c6301bb7370b573` at 22:11
UTC on December 22. Its build installed `django` 6.1.4, `filelock` 4.7.0, `tornado` 6.6.2, and
`cryptography` 51.0.1. The Dagster environment keeps `kubernetes` 36.0.3, because `dagster-k8s`
0.29.18 requires a version below 37.

`k8s/ci/runner-values.yaml` lists the one check image digest that the runner allows. A pin in
`.gitlab-ci.yml` before the live runner allows the new digest would stop every check job. The
order is:

1. Add the new digest to `allowed_images` beside the old one.
2. Pause the runner, wait for the active jobs to stop, and run the Helm upgrade of
   [k8s/ci/README.md](../../../../k8s/ci/README.md#image-backed-runner-startup).
3. Change the check image of `.gitlab-ci.yml` to the new digest, and check that the next
   pipeline passes. `image_pins update` would also rewrite the old entry of `allowed_images`,
   so this step edits the one line.
4. Remove the old digest from `allowed_images`, and apply it with the next runner upgrade.

The runner upgrade waits for our approval.

### Batch 2: Dagster, Influx runtime, and sensor pins

| Change                                                                     | Where                                               | Check                                                                     |
| -------------------------------------------------------------------------- | --------------------------------------------------- | ------------------------------------------------------------------------- |
| `dagster` 1.13.18 to 1.13.35, libraries 0.29.18 to 0.29.35                 | `requirements-dagster.txt`                          | `make test-dagster`: 293 pass in `map/.venv`                              |
| SQLAlchemy 2.0.52 to 2.0.59                                                | `requirements-dagster.txt`                          | as above                                                                  |
| `rasterio` 1.5.1 to 1.5.2                                                  | `requirements-dev.txt`, `Dockerfile.dagster`        | as above, and `make test-main`                                            |
| `psycopg2-binary` 2.9.12 to 2.9.13, `python-dateutil` 2.9.0.post0 to 4.0.0 | `sensors/influxdb/runtime/requirements.txt`         | 159 runtime tests pass in a new venv, with deprecation warnings as errors |
| `reactivex` 5.1.0 to 6.1.2, `six` out, `tzdata` 2026.6 in                  | as above                                            | as above                                                                  |
| `paho-mqtt` 2.1.0 to 2.2.0, `psycopg2-binary` 2.9.12 to 2.9.13             | `sensors/chirpstack/local_archive/requirements.txt` | 144 archive tests pass                                                    |
| `numpy` 2.5.4 to 2.5.5                                                     | `sensors/reporting/requirements.txt`                | 650 reporting and InfluxDB tests pass                                     |
| `psycopg2-binary` 2.9.12 to 2.9.13                                         | `map/k8s/Dockerfile.postgres-tls`                   | the TLS probe tests pass                                                  |

Dagster 1.13.35 requires Protobuf below 8 and any `grpcio-health-checking` except 1.82.0, and
`dagster-k8s` 0.29.35 requires `kubernetes` below 38. The Dagster venv now has Protobuf 7.37.1,
`grpcio-health-checking` 1.86.1, and `kubernetes` 37.0.3, and `pip check` passes.

`dagster-postgres` 0.29.35 still requires psycopg2, and SQLAlchemy 2.1 selects psycopg 3 for
its driverless URL. A new hold keeps SQLAlchemy on 2.0 until March 22.

The Influx runtime test venv also wrote through the batching and synchronous write paths of
`influxdb-client` 1.50.0 and parsed three RFC 3339 times. The batching path runs on
`reactivex`. `python-dateutil` 4 requires `tzdata` and no longer requires `six`, which nothing
else in the image uses.

| Kind   | Open before | Open after | Held after |
| ------ | ----------- | ---------- | ---------- |
| `pypi` | 32          | 21         | 4          |

The 21 open PyPI findings are all in `vision/` requirement files. The audit does not read pins
in Dockerfiles, such as `rasterio` in `Dockerfile.dagster`, or the hashed
`map/k8s/postgis-archive-requirements.txt`. Each changed image goes live only with a rollout
that we approve: the Dagster image with the ODM pose recipe, the Influx runtime with its
CronJob change, the ChirpStack archive on the Mac Studio, and the TLS probe image.

### Requirement sources

The PyPI part of the audit read only files named `requirements*.txt`. It now reads each tracked
`.txt` file with `requirements` in its name and each versioned word of a `pip install` command
in a tracked Dockerfile. A hashed requirement keeps its pin without its `--hash` options. The
change adds 5 requirement files and 15 Dockerfiles. The PyPI count goes from 21 to 55 open: 34
new findings, and 5 findings that gain a file. 34 of the 55 are only in `vision/` files.

| Source                                                            | Findings that it adds or widens                                           |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `map/k8s/postgis-archive-requirements.txt`                        | `barman`, `boto3`, `botocore`, `python-dateutil`, `s3transfer`, `urllib3` |
| `storage/recovery/protection/alert-audit-backup-requirements.txt` | `s3transfer` 0.17.1, which its comment ties to the Alpine `boto3`         |
| `map/k8s/Dockerfile.field-capture-stt`                            | `huggingface-hub` 2, `nemo-toolkit`, `peft`, `pip`, `setuptools`          |
| `notebooks/images/Dockerfile.nerfstudio-jupyterhub`               | the JupyterLab and server packages, `ninja`, and `pip`                    |
| `splat/images/splat-trainer/Dockerfile`                           | OpenCV 5                                                                  |
| `splat/images/colmap-runner/Dockerfile` and the trainer           | `pyyaml` 6.0.5                                                            |
| `Dockerfile.s3-mirror` and two notebook files                     | `boto3` 1.45.7                                                            |
| `vision/` Dockerfiles                                             | 18 CUDA wheels of `Dockerfile.sam3-shim`                                  |

The existing `jupyterhub` hold also covers the pin of the Nerfstudio image. Each new finding
goes into the next batches, with a hold where a pin has a reason, such as the Alpine
`s3transfer`.

### Batch 3: PostGIS archive pins

`map/k8s/postgis-archive-requirements.txt` installs barman and its S3 client by hash into the
Map PostGIS image. The West writer archives with WAL-G, so the barman tools serve only a
restore from the older barman objects in East.

| Change                                                  | Check                                                      |
| ------------------------------------------------------- | ---------------------------------------------------------- |
| `barman` 3.20.1 to 3.21.0                               | each of the seven `barman-cloud` tools prints 3.21.0       |
| `boto3` and `botocore` 1.44.19 to 1.45.7                | `pip check` passes, with `python-dateutil` below 5         |
| `s3transfer` 0.19.3 to 0.19.5, `urllib3` 2.8.0 to 2.8.1 | as above                                                   |
| `python-dateutil` 2.9.0.post0 to 4.0.0                  | ISO times parse to UTC with deprecation warnings as errors |
| `six` out, `tzdata` 2026.6 in                           | `python-dateutil` 4 requires `tzdata` and no longer `six`  |

We resolved the set for CPython 3.14 on musl with pip and took each wheel hash from that
resolution. The checks ran in a new Python 3.15 venv with `psycopg2-binary` in place of the
Alpine `psycopg2`. The image check in `Dockerfile.postgis-archive` now expects 3.21.0.

| Kind   | Open before | Open after | Held after |
| ------ | ----------- | ---------- | ---------- |
| `pypi` | 55          | 54         | 4          |

Only the `barman` finding closes. `botocore`, `python-dateutil`, `urllib3`, and `s3transfer`
0.19.3 stay open in `vision/cvat/semantic_launcher/requirements.txt`, and `boto3` in that file,
two notebook files, and `Dockerfile.s3-mirror`. 38 of the 54 are only in `vision/` files.

Job 213614 of pipeline 99579 built and published
`ihv-map-postgis@sha256:105c29bfa5d02e0d5d6ccf9104454a2513639aedbf9103ccaa6ce3b22ed32c73` at
23:07 UTC on December 22. Its build ran `pip check` and the seven tool checks on Alpine.
CloudNativePG reads the PostgreSQL version from the tag text of `imageName`, and the node pulls
by the digest, as on December 17, when `18.6-ihv.1` named a new digest. So the manifests can
name `18.6-ihv.2@sha256:105c29bf…` without a registry tag. We keep them on the running digest
until we approve the switchovers, because an apply of a new `imageName` restarts each database
Pod.

### Batch 4: splat pins and two holds

| Finding                                               | Decision                                                |
| ----------------------------------------------------- | ------------------------------------------------------- |
| `pyyaml` 6.0.3 in the COLMAP runner and splat trainer | raised to 6.0.5, which has CPython 3.10 and 3.12 wheels |
| OpenCV 4.10.0.84 in the splat trainer                 | hold: Nerfstudio 1.1.5 requires that version            |
| `s3transfer` 0.17.1 in the alert-audit backup image   | hold: Alpine `py3-boto3` 1.43.6 requires 0.17           |

Nerfstudio 1.1.5 is the newest release on PyPI, and it requires `opencv-python-headless`
4.10.0.84. The trainer keeps `opencv-python` on the same version with NumPy 1.26. The two
OpenCV holds end with a Nerfstudio release that allows OpenCV 5. The `s3transfer` hold names
only `==0.17.1`, so the 0.19.3 pin in `vision/` stays open. Each hold has a review date of
March 22.

The splat images take `pyyaml` 6.0.5 at their next build. No splat image build or run started.

| Kind   | Open before | Open after | Held after |
| ------ | ----------- | ---------- | ---------- |
| `pypi` | 54          | 50         | 7          |

38 of the 50 are only in `vision/` files. The other 12 are in the speech image
`Dockerfile.field-capture-stt`, the Nerfstudio notebook image, two notebook requirement files,
and `Dockerfile.s3-mirror`, which another session is changing now.

### Batch 5: notebook boto3

The SAM3 and YOLO notebook images pin `boto3` 1.44.19 in their requirement files, and their
environment check Pods expect that version. Both now name 1.45.7. The constraint files
`dev/install/constraints/sam3.txt` and `yolo.txt` pin no `botocore`, `s3transfer`, `urllib3`,
`jmespath`, or `python-dateutil`, so `boto3` 1.45.7 takes `botocore` 1.45 freely. The notebook
and build context tests pass, 73 in all. The images take the new pin at their next build.

The `boto3` finding stays open in `storage/k8s/Dockerfile.s3-mirror`, whose image runs the seed
of the bucket mirror now, and in `vision/cvat/semantic_launcher/requirements.txt`. The audit
keeps 50 open PyPI findings and 7 held.

### Batch 6: map frontend packages

`map/frontend` had 14 of the 19 open npm findings. Each was a minor or patch release. We
installed the newest of each, and the type check and the 394 unit tests passed. The build
failed on our rule that each JavaScript output stays at or below 500 kB:

| Output                            | Before  | With the newest packages |
| --------------------------------- | ------- | ------------------------ |
| entry chunk `frontend-*.js`       | 485,828 | 528,706                  |
| upstream `maplibre-gl-worker.mjs` | 18,592  | 506,836                  |

React 19.3.1 alone takes the entry chunk to 514,995 bytes, and `radix-ui` 1.9.1 and
`lucide-react` 1.95.0 add about 11 kB more. A new Rolldown group puts React, React DOM, and
`scheduler` in their own chunk, as the `sensor-charts` and `maplibre` groups do.

The upstream MapLibre worker files grew past the limit in 6.9.0, and 6.13.0 replaced the shared
module with one worker file that we cannot split:

| MapLibre | `maplibre-gl-worker.mjs` | `maplibre-gl-shared.mjs` |
| -------- | ------------------------ | ------------------------ |
| 6.4.1    | 18,592                   | 482,036                  |
| 6.8.0    | 19,002                   | 493,279                  |
| 6.9.0    | 19,011                   | 513,245                  |
| 6.13.0   | 508,314                  | empty                    |
| 6.20.0   | 556,631                  | empty                    |
| 6.23.1   | 506,836                  | empty                    |

The map docs say that a dependency upgrade must keep the limit and not raise it. So MapLibre
moves from 6.4.1 to 6.8.0, the newest release that fits, and an npm hold keeps it there until
we decide whether the upstream worker gets its own limit. The hold has a review date of
January 22.

With MapLibre 6.8.0 and the React group, the largest outputs are `maplibre-gl-shared.mjs` at
493,279 bytes, a MapLibre chunk at 366,421, the entry chunk at 310,677, and the React chunk at
202,144. The type check, 394 unit tests, the build, and 66 repository tests that read
`map/frontend` pass.

| Kind  | Open before | Open after | Held after |
| ----- | ----------- | ---------- | ---------- |
| `npm` | 19          | 4          | 1          |

The 4 left are `hono` 5 and `nodemailer` 11 in the auth service, both majors, `three` in the
splat review page, and `@playcanvas/splat-transform` in the splat tools. The frontend image
goes live only with a rollout that we approve.

Job 213651 published the frontend as
`ihv-map-frontend@sha256:3db4bd298c8e96cddaff339e7e141b7f4aff52bbe1b3282c4d874c0b08370311`.
`map/k8s/map-frontend.yaml` and the live Deployment still name `5f3f8e28…` until we approve the
rollout.

### Batch 7: splat viewer and splat tools

| Change                                                          | Check                                                                              |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `three` 0.180.0 to 0.188.0 in `splat/review`                    | the five copied files exist, import only `three`, and load in Node as revision 188 |
| `@playcanvas/splat-transform` 3.11.1 to 3.13.1 in `splat/tools` | every imported name exists, and SPZ and composed PLY outputs are byte-identical    |

The viewer image copies `three.module.js`, `three.core.js`, `OrbitControls.js`, `PLYLoader.js`,
and `Pass.js`, and its import map names them. Spark 2.4.0, the newest release, accepts `three`
0.180.0 and later, and imports only `three` and `Pass.js`. The 12 viewer tests and 72
repository tests that read `splat/review` pass.

For the splat tools we made one synthetic SH3 PLY of 2,000 Gaussians. `spz_copy.mjs` wrote SPZ
version 3, the only version that the pipeline uses, and `compose_splats.mjs` composed two tiles
with a size cap. Both versions wrote the same 71,949-byte SPZ and the same 418,169-byte PLY,
with 1,680 Gaussians kept. The 17 compositor tests pass.

The viewer and compositor images take the new pins at their next build, and each goes live only
with a rollout that we approve. The npm audit has 2 open findings, `hono` 5 and `nodemailer` 11
in the auth service, and 1 held.

### Batch 8: auth service majors

`map/better_auth` moves `hono` from 4.13.28 to 5.0.5 and `nodemailer` from 10.3.1 to 11.1.0.
`@hono/node-server` 2.1.13 accepts `hono` 5. The syntax check passes, and
`tests/map/better_auth/test_node_suite.py` ran all 11 Node tests against a temporary PostgreSQL
with no skip. The 112 repository tests that read the auth service pass.

The service sends its password reset and verification mail with one SMTP transport. We sent the
same message with the same transport options through each `nodemailer` version to a local SMTP
sink. Both logged in, both were accepted, and both messages had the same headers, the same
`multipart/alternative` layout, and the same text and HTML parts.

The npm audit has no open finding and 1 held. The new auth image goes live with the pending
advisory rollout, after we approve it.

### Batch 9: speech image

`map/k8s/Dockerfile.field-capture-stt` moves `nemo_toolkit[asr]` from 3.0.0 to 3.1.0,
`huggingface-hub` from 1.28.0 to 2.8.0, `peft` from 0.20.0 to 0.22.0, `pip` to 26.3.1, and
`setuptools` to 84.2.1. Our STT code calls only `SALM.from_pretrained` of NeMo.

| Check                                                         | Result                                                                     |
| ------------------------------------------------------------- | -------------------------------------------------------------------------- |
| pip resolve in the Python 3.12 slim image with PyTorch 2.13.0 | 171 packages: `transformers` 5.27.1, `datasets` 5.2.0, `accelerate` 1.16.0 |
| install with CPU PyTorch 2.13.0, then `pip check`             | no broken requirements                                                     |
| import of `nemo.collections.speechlm2.models.SALM`            | passes with Hub 2.8.0, PEFT 0.22.0, Transformers 5.27.1, and NeMo 3.1.0    |
| `tests/map/test_field_capture_stt_dependencies.py`            | passes with the new versions                                               |

`transformers` 5.27.1 requires Hub 2.4 or later, and `datasets` 5.0.0 caps Hub below 2. The
offline resolver test now checks that pip keeps Hub 2.8.0 and takes `datasets` 5.2.0. We did
not load the 2.5B model, which needs a GPU. That check comes with the rollout of the new image,
after we approve it.

The PyPI audit has 46 open findings and 7 held. 38 are only in `vision/` files. The other 8 are
`boto3` in `Dockerfile.s3-mirror` and seven pins of the Nerfstudio notebook image.

Job 213666 published the speech image as
`ihv-map-field-capture-stt@sha256:a5945766f070ac0bad6fc24a002ac2570ea68f69c4d9c633bfcef46187fa6e92`.
`map/k8s/field-capture-stt.yaml` still names `1bb5db02…`, and the live Deployment runs no Pod.
The model load needs a GPU Pod of the new image, which we start only after we approve it.

### Batch 10: Nerfstudio notebook image and auth pin

The Nerfstudio notebook image runs on the Python 3.10 of the Nerfstudio 1.1.5 image, the newest
release. JupyterLab 4.7.0, Notebook 7.7.0, and Jupyter Builder 1.4.0 need Python 3.11. So the
image takes the newest releases for Python 3.10, and three versioned holds name them:

| Package             | Before | After  | Note                        |
| ------------------- | ------ | ------ | --------------------------- |
| `jupyterlab`        | 4.6.3  | 4.6.7  | hold: 4.7 needs Python 3.11 |
| `notebook`          | 7.6.2  | 7.6.6  | hold: 7.7 needs Python 3.11 |
| `jupyter_builder`   | 1.2.2  | 1.3.0  | hold: 1.4 needs Python 3.11 |
| `jupyter_server`    | 2.20.0 | 2.21.3 | newest                      |
| `jupyterlab_server` | 2.28.0 | 2.29.0 | newest                      |
| `ninja`             | 1.13.0 | 1.13.2 | newest                      |
| `pip`               | 26.2.1 | 26.3.1 | newest                      |

A pip resolve for CPython 3.10 on Linux gives 105 packages with JupyterHub 5.5.1. The
environment check Pod and `notebooks/README.md` name the new versions, and 73 notebook and
build context tests pass.

Job 213661 published the auth service of batch 8 as
`ihv-map-better-auth@sha256:fd1130d51afe5675591b3ef2b2675917037a507e51d94f8772925f781f10e3f1`.
`map/k8s/better-auth.yaml` now names it in place of `6abe504c…`, which no Pod ran. The live
Deployment still runs `d71eb1bd…` until we approve the rollout.

The PyPI audit has 39 open findings and 10 held. 38 are only in `vision/` files. The last one
is `boto3` 1.44.19 in `Dockerfile.s3-mirror`, whose image runs the mirror seed now.

### Vision findings

The 38 PyPI findings that are only in `vision/` files are in four files and one Dockerfile:

| File                                              | Findings | Examples                                               |
| ------------------------------------------------- | -------- | ------------------------------------------------------ |
| `vision/cvat/semantic_launcher/requirements.txt`  | 15       | `boto3`, `fastapi`, `starlette`, `uvicorn`, `pyyaml`   |
| `vision/cvat/yolo26_shim/requirements.txt`        | 8        | `fastapi` 0.168.4, `starlette`, `uvicorn` 0.58.0       |
| `vision/cvat/serverless_gateway/requirements.txt` | 7        | `fastapi`, `starlette`, `uvicorn`                      |
| `vision/sam3_shim/requirements.txt`               | 4        | `fastapi`, `kernels` 0.19.3, `torch` 2.16.0, `uvicorn` |
| `vision/k8s/Dockerfile.sam3-shim`                 | 18       | the CUDA wheels that `torch` 2.15.0 installs           |

The SAM3 shim, the YOLO26 shim, and the serverless gateway share one FastAPI stack, `fastapi`
0.165.2 and `uvicorn` 0.55.0, and the SAM3 image copies `cvat_shim.py` from `vision/cvat/`. An
update of the SAM3 shim alone would split that stack. Other sessions change `vision/cvat/`
often, so we keep those files out of our commits. The SAM3 shim also serves the Label Studio
backend that we annotate with, and `torch` 2.16.0 changes its CUDA wheels, so its rollout needs
a GPU check. These findings wait for one batch that updates all five files together.

### Image findings

The image part of the audit has 52 open findings and 5 held. An image update changes a manifest
or a Dockerfile, and each changed manifest goes live only with an apply that we approve. So the
findings wait for our choice of groups:

| Group         | Findings | Images                                                                                                                                                           |
| ------------- | -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Data services | 21       | ThingsBoard 4.4, InfluxDB 2.10, Qdrant 1.21, CVAT 2.87, PostgreSQL 16 patches, PostGIS 3.7, Spilo, ZooKeeper, Valkey, TiTiler, STAC API, GDAL, the GitLab runner |
| Job tools     | 8        | `rclone` 1.76.1 in 19 manifests, the AWS CLI 2.44.7 in 19, `alpine/k8s`, `busybox`, `curl`, `alpine/git`, `skopeo`, and `alpine`                                 |
| Build bases   | 23       | Python 3.15, Node.js, CUDA, PyTorch, Rust, Debian, Ubuntu, the Jupyter notebook bases, COLMAP, and FFmpeg                                                        |

The NRP API server runs v1.35.12, and `kubectl` supports one minor version on each side. So
`alpine/k8s` can move from 1.34.9 to 1.35.12 or 1.36, but not to the newest 1.38.0. The data
services need a planned upgrade each. The job tools change no stored data, but each of their
CronJobs takes a new image only when we apply it.

## Admin change watch

[`k8s/monitoring/admin_change_watch.py`](../../../../k8s/monitoring/admin_change_watch.py) has
the three checks of plan step 2 as pure functions over listed objects and events:

| Check      | Finding                                                                                                          |
| ---------- | ---------------------------------------------------------------------------------------------------------------- |
| `writer`   | a Deployment, StatefulSet, DaemonSet, or Job whose `nrp.ai/username` is a human account other than ours          |
| `kill`     | a `Killing` event of a Pod with no controller delete, eviction, preemption, deadline, or probe failure           |
| `workload` | a Deployment, StatefulSet, or CronJob of the node registry targets that is gone, smaller, or suspended otherwise |

A sample of December 22 shaped the checks:

- The NRP webhook writes `nrp.ai/username` only on Deployments, StatefulSets, and Jobs. Our 50
  CronJobs, 104 ConfigMaps, and 89 Services in `ihv-cenic` have none, so the writer check reads
  only those kinds and DaemonSets.
- In the hour before 22:31 UTC, 37 of the 39 Pods with a `Killing` event and no other cause
  were the job Pods of our GitLab runner, which deletes them directly. A name pattern in the
  config covers them.
- Jobs and DaemonSets are read as metadata only, which the writer check needs.

A dry run at 22:50 UTC with our read access found no writer finding in 1,150 objects, the 38
runner Pods in 3,402 events, and 1 of 79 workloads gone: `s3-bucket-mirror-east`, which another
session had added to the registry and not applied yet. The watch takes its expected workloads
from the committed registry, 78 at `42256ca78`.

### Watch manifest

[`k8s/monitoring/admin-change-watch.yaml`](../../../../k8s/monitoring/admin-change-watch.yaml)
runs the check every 15 minutes on `ihv-operations@sha256:127e8977…`, which job 213609
published at 23:03 UTC on December 22. It holds:

- the ServiceAccount `ihv-admin-change-watch` with a projected API token
- a read Role in `ihv-cenic` and `nrp-thingsboard` that lists DaemonSets, Deployments,
  StatefulSets, CronJobs, Jobs, and events, and nothing more
- the ConfigMap with `config.json` and the 80 expected workloads in `workloads.json`
- the CronJob, with the `monitoring` node exclusions and a preference for `us-west`, and CPU
  200m with no burst

The manifest is a registry target, so `make cluster-nodes-sync` writes its node exclusions, its
review Role name, its placement alert entry, and now its workload list. A test keeps that list
equal to the registry targets. An acknowledgement covers `s3-bucket-mirror-east` as gone until
January 12, because that CronJob is committed suspended and goes live after its seed Job.

The watch goes live when we approve the apply. Its failed runs page only after the alert
session adds it to `ihv-cronjob-alerts.yaml` and `MONITOR_COVERAGE.md`.

### Parity report

[`k8s/monitoring/image_parity.py`](../../../../k8s/monitoring/image_parity.py) has plan step 3.
It compares the image of each container of our live Deployments, StatefulSets, and CronJobs
with the repo manifests of the same workload. Its index reads the tracked YAML files of this
repo and of our `mcp` repo, and skips `tmp/`, `tests/`, and archive folders. A workload of a
Helm release or of the Spilo operator has another source, so the report counts it and gives no
finding. A placeholder image such as `__SPLAT_COMMENTS_IMAGE__` is filled in at apply time, so
the report does not compare it.

Both repos are public. With `--clone`, the report builds its index from a sparse clone of depth
1 of the newest commit of each repo, with only the YAML files. The clone of both repos took 7 s
and 8 MB. So a weekly Pod reads the repos as they are on that day and needs no index that can
go stale. In the current operations image, with a read-only root and a writable `/tmp`, the
report gave the same result as on our Mac, where the clone and the report took 24 s and 68 MB.

The first run compared the live objects of 23:55 UTC on December 22 with the repos at
`ceb785d68` and `mcp` `b45cc8dd5`:

| Result                  | Count | Workloads                                                                                                                                       |
| ----------------------- | ----- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| live workloads          | 146   | 122 repo manifest entries                                                                                                                       |
| Helm releases           | 21    | `cvat` 15, `cvat-nuclio` 2, `jhub` 2, `ihv-image-runner` 1, `nrp-thingsboard-influxdb` 1                                                        |
| Spilo clusters          | 3     | `thingsboard-timescaledb`, `-east`, and `-pacific`                                                                                              |
| image differs from repo | 11    | 7 Influx runtime workloads, 2 containers of `map-better-auth`, and the WebDAV Deployments `ihv-cephfs-webdav` and `ihv-dagster-webdav`          |
| no repo manifest        | 4     | CronJobs `ihv-reference-ingest-coordinator` and `ihv-sort-unsorted-nightly`, Deployment `influx-read-proxy`, and StatefulSet `influxdb-standby` |

The Influx runtime workloads run `ihv-influx-runtime@sha256:eab07485…`, and the repo names
`0e315062…`, because the Influx apply waits for our approval. `map-better-auth` runs
`d71eb1bd…`, and the repo names `fd1130d5…` until we approve the rollout. The two WebDAV
Deployments run `rclone/rclone:1.75.0` with no digest, and the repo pins the digest of that
tag. A script installs `ihv-sort-unsorted-nightly`, and the other three have no source in
either repo.

The CronJob `ihv-image-parity` in the watch manifest runs the report on Mondays at 16:30 UTC,
after the weekly node review. It uses the watch ServiceAccount, whose Roles already list the
three workload kinds in both namespaces. Its root stays read-only, so git clones into an
`emptyDir` at `/tmp`, with `HOME` set to `/tmp`. `parity.json` in the watch ConfigMap
acknowledges the 15 findings of the first run until January 12. Each acknowledgement then
expires and fails the run, so we review it. Job 213685 published the operations image with the
report as `ihv-operations@sha256:78798169…`, and both CronJobs of the manifest now name it. The
apply waits for our approval, with the watch.

The four workloads with no repo manifest have other sources. The Influx read proxy and standby
have only patch files, which `reconcile_influxdb_resources.sh`, the node registry, and tests
use. A `# parity-source: KIND NAMESPACE/NAME` comment in each patch file now names its
workload, and the report reads the images of the patch. The read proxy patch names the
`nginx:1.30.9-alpine` digest that runs live. Install scripts render the sorter CronJob in this
repo and the coordinator CronJob in `mcp`. The `rendered` list of `parity.json` names each
script, and the report counts the workload under it. So the four acknowledgements of these
workloads are gone, and the 11 image findings keep theirs. Job 213703 published the report with
these changes as `ihv-operations@sha256:09401caa…`, which both CronJobs now name. A run of that
image with the new config found 125 repo entries, 11 acknowledged findings, and no open
finding.

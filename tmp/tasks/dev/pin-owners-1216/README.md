# One owner for each dependency pin (December 16)

The ExifTool pin was in 3 Dockerfiles and 2 tests. We surveyed the tracked files for other pins
that an update must change in several places. On December 16 we approved items 1, 2, 3, and 5.
We chose option A for item 4.

## Survey

1. AWS CLI: the version and two SHA-256 values were `ARG` lines in 4 Dockerfiles. These are the
   Dagster, sorter, COLMAP runner, and Splat trainer files. The pin test had 4 more copies. npm
   12.0.2 was in the frontend and better-auth Dockerfiles. rclone was in the sorter Dockerfile.
2. Tests that repeat values: `tests/dev/test_container_dependency_pins.py` repeated 63 values
   from 24 files. `tests/vision/test_cvat_runtime_image_pins.py` repeats the vision pins.
3. Third-party images in many files: `python:3.14.7-slim-trixie` is in 14 files.
   `alpine/k8s:1.34.9` is in 12 files: 8 pull from Docker Hub and 4 from our registry copy.
   PostGIS and Python Alpine are in 7 files each, and Node is in 5.
4. Our own image digests: the failure runtime is in 41 places. We use 7 digests of
   `ihv-operations` and 4 of `ihv-s3-mirror`.
5. Python packages: boto3 has 4 pins in 9 files. pandas and numpy differ between the sensor
   reporting requirements and the sensor JupyterHub image.

We left out the SAM3 trial Jobs (our December 9 decision). We also left out the vision shim
lock files, because each image makes its own.

## Item 4 decision: option A

Our image digests stay written in each manifest. An update command rewrites one image in every
file. A drift report lists images with more than one digest in use. The report does not fail,
because a manifest can stay on the build that we qualified it with.

At first, Dagster and the sorter kept `ingestion/deploy/runtime-images.env`. The Dagster
context named whole `ingestion/` folders, with `dagster.yaml` and the sorter manifests. A
digest in those files would change the input hash of the image itself and start a rebuild loop.

No image reads those files at run time. From November 16 to December 16, 62 of 187 ingestion
commits changed only such files, and each one changed the Dagster input hash. So later on
December 16 we chose to move the deploy files to `ingestion/deploy/` and to leave Markdown out
of the Dagster context. After that move, Dagster and the sorter also use option A.

## Item 5 decisions

On December 16 we chose two things for the Python packages:

- Three pairs of images must run one version of some packages. The YOLO notebook trains the
  models that the YOLO26 shim serves. The SAM3 notebook runs the semantic launcher's GPU Jobs,
  and the SAM3 shim runs the same model. The sensor notebook and the InfluxDB runtime read the
  same InfluxDB. Each pair shares a constraints file that both images install with `pip -c`.
- Where files differ, we move to the newer version. s3-mirror gets boto3 1.44.19, and the
  sensor reporting venv gets pandas 3.1.2 and polars 2.2.0. NumPy stays as it is in each file,
  because the notebook base supplies its own.

## Slices

- Slice 1 (installer pins): each installer in `dev/install/` holds its pin and refuses
  arguments. The COLMAP runner now uses the shared AWS CLI installer, not its inline copy. The
  Splat trainer builds from its own folder, so it repeats the AWS CLI pin. A contract test
  keeps that copy equal. A local Docker run installed AWS CLI 2.36.25, rclone 1.75.0, and npm
  12.0.2. A second AWS CLI run over the first passed, as on the COLMAP base.

- Slice 2 (deploy files out of the build contexts): the `dev.tools.move_paths` map moved the
  Dagster and sorter `k8s/` and `scripts/` folders, the two build scripts, the sorter logging
  patch, and `ingestion/scripts/` to `ingestion/deploy/`. We fixed by hand three script root
  paths that the tool does not follow, one source list entry, and two folder lists. The
  rendered Dagster manifest kept the same objects. Only the paths in 4 comment lines changed.
  The Dagster context now holds 530 files: Python, JSON, 4 runtime shell scripts, the
  requirements file, the C source, and its Dockerfile. A new contract test exports both real
  contexts. It checks that no deploy file, document, or digest of the image itself is in them.
- Slice 3 (literal Dagster and sorter digests): `dagster.yaml` names the Dagster digest in the
  run launcher `job_image` and in both Deployments, so `kubectl apply -f` works on it. The
  sorter digest is `SORT_UNSORTED_DEFAULT_IMAGE` in `sort_unsorted_common.sh`, and a caller
  `SORTER_IMAGE` still wins. The pin file, its reader, and the render script are gone. We
  replaced each digest with a dummy value and exported both contexts again. The input hashes
  stayed `6e61e1cf` for Dagster and `5a0d3e8e` for the sorter. The alert release tool now
  rewrites the three digests in `dagster.yaml`.
- Slice 4 (image rules and the update command): `python3 -m dev.tools.image_pins` reports drift
  and rewrites one image in every tracked deploy file. The scan reads YAML `image:` and
  `*IMAGE:` values, Dockerfile `FROM` and `ARG *IMAGE=` lines, and image values in Python,
  shell, and `.env` files. On December 16 it found 360 references to 102 images. 7 of our
  images had more than one digest in use, and no third-party tag had two digests. 6 third-party
  images had more than one tag. 34 tag-only references had a digest in another file. Pinning
  them is a deploy choice, so the report only lists them. Two rules replace the image values in
  the pin test: each of our images names a digest, and each third-party image names a digest or
  a tag other than `latest`. A third rule allows one digest for each third-party tag. In 10
  other test files, 14 lines repeated a digest. These now check the image name, a version
  family, and a digest with `tests/support/image_pin_support.py`. A test that compares two
  files, such as a check Pod and its profile, still compares them directly. The pin test keeps
  its package, tool, chart, and placeholder values for item 5.
- Slice 5 (pair constraints): `dev/install/constraints/` holds `yolo.txt`, `sam3.txt`, and
  `influxdb.txt`. Each of the six images copies its file through its source list and installs
  with `-c`. Its requirements file names the shared packages with no version. The three
  notebook images install from new requirements files, and the SAM3 notebook got a source list.
  The SAM3 shim reads its torch version from its own requirements file. A pip dry run gave the
  same package set as before for the InfluxDB runtime and the YOLO26 shim. No version changed,
  so the check Pods still match their images. A new test checks each pair: the source list
  stages the file, the install uses it, and no requirements file pins a shared package again.
- Slice 6 (newer versions): s3-mirror installs boto3 1.44.19. A pip dry run for its Alpine
  Python 3.14 base resolved botocore 1.44.23 and s3transfer 0.19.4. The image does not lock
  those, as before. In a venv with boto3 1.44.19, the 566 mirror and recovery tests that need
  no psycopg2 passed. The sensor reporting venv pins pandas 3.1.2 and polars 2.2.0, as the
  sensor JupyterHub image does, and keeps NumPy 2.5.4. In a new venv from that file,
  `pip check` passed and the 14 reporting tests passed on Python 3.14.8.
- Slice 7 (package rules): `tests/support/python_pin_support.py` now reads each `pip install`
  command of a tracked Dockerfile, manifest, shell script, or Python file. It reads a command
  only at the start of a line or after `&&` or `;`, so a sentence about pip does not count. It
  fills `${NAME}` from `ARG` defaults and joins copied requirements and constraints files. On
  December 16 it read 227 requirements in 28 of 1,887 files. Only the two SAM3 trial Jobs
  installed a package with no version. A new rule requires `==` or `>=` on each package and
  leaves out tests, `tmp/`, and the trial Jobs. Notebook cells install into a person's own
  kernel, so the rule does not read `.ipynb` files. Small rules check the `ARG` versions,
  commits, and SHA-256 values, the kubectl copies, the JupyterHub chart, and the SAM3 model
  commit. The pin test and 11 other test files now check package names or rules, such as one
  pypgstac pin in Compose and the cluster. Each of 21 mutations to an owner file or to the
  reader failed a test.

## Follow-ups

Our December 16 decisions: deploy the rebuilt images and verify them, pin a digest on each
tag-only reference, use one zstandard version for the semantic launcher, and delete
`k8s/images/update_failure_runtime_image.py`. The s3-mirror image can keep its unlocked boto3
dependencies while `pip check` passes.

- Slice 8 (one update command): `k8s/images/update_failure_runtime_image.py` is gone.
  `python3 -m dev.tools.image_pins update` releases the failure runtime, and the runtime test
  counts its 41 references.
- Slice 9 (one zstandard version): the semantic launcher GPU Jobs install zstandard 0.26.0, as
  the launcher image does. A test requires the launcher's version in the Jobs.
- Slice 10 (tag-only digests): 18 third-party images had a tag-only reference. Each one now
  names the digest that its tag had on December 16, or the digest that another file of ours
  already used. The `postgis/postgis:18-3.6-alpine` tag now points to `c53a483fc274`, and we
  kept `ffcf0c4b904e`, which our other PostGIS manifests already named. The running TiTiler,
  Qdrant, ODM, kaniko, and AWS CLI Pods had the same digests that we pinned.
  `image_pins update` now also reads a `${NAME:-image}` shell default. A rule requires a digest
  on each image that our files set. Two cases keep a tag: a Compose service that builds its
  image on the host, and the SAM3 trial Jobs. 23 tests copied a tag-only value. They now check
  the image by rule with `assert_pinned`, and two fixtures no longer hold an image value.
  `GPU_IMAGE` in `vision/semantic_launcher/jobs.py` is now one string, so the report reads it.

The two sensor images keep their digests in `sensors/config/runtime-images.env`, and a `sed`
step writes them into four manifests at apply time. Our December 16 decision for our own images
(option A) puts each digest in its manifest, with no render at apply time. Two findings change
the work for the sensor images:

- The sensor source list stages all of `ingestion/sensors/`, so it stages
  `ingestion/sensors/k8s/sensor-ingestion.yaml` and `sensor-schema-migration.yaml`. In a probe
  on December 16, a one-line edit to the first manifest changed the sensor image input hash
  from `ac0f3fdda4b9` to `6c784f0a1744`. A digest in that manifest would start the rebuild loop
  that the Dagster move ended. The two manifests must move out of the context first. The two
  reconciliation Job manifests are outside their image context, and the same probe left that
  hash unchanged.
- `map/scripts/deploy_map_stack.sh` fills six images from variables at apply time: the sensor
  image and five map images (frontend, Better Auth, and the field capture API, STT, and
  worker). Git has no record of the map digests that run. The field capture source list does
  not stage `map/k8s/`. The frontend and Better Auth contexts need the same probe before we
  write their digests.

Open item: `tests/splat/images/test_gsplat_extension.py` repeats the gsplat extension SHA-256.
That is an extension hash, not a package version, so slice 7 left it.

Our December 16 choice: the whole map stack. Two slices carried it out.

- The two sensor ingestion manifests moved to `ingestion/deploy/sensors/k8s/`. The move changed
  the sensor input hash once. After it, a probe edit to a moved manifest left the hash
  unchanged.
- The sensor ingestion, sensor reconciliation, frontend, Better Auth, and field capture API and
  STT manifests now name the running digests. `map/scripts/deploy_map_stack.sh` applies the
  checked-in files. `sensors/config/runtime-images.env` is gone. The old render step put one
  image into the API, the media worker, and the schema Job. `map/scripts/map_stack_images.py`
  now keeps that rule. Before any cluster change, its `check` refuses a tag and a group on two
  images. The groups are the API, worker, and schema Job, the sensor API, schema check, and
  migration, and the Better Auth app and its init migration. After the rollouts, its `verify`
  compares each Deployment with its manifest. `kubectl diff` of the five stack manifests shows
  no change. The input hashes of five images did not change. The frontend hash changed once,
  because its build script, a recipe input, got a new usage comment.

## Deploy of pipeline 98265

Pipeline 98265 built each image from commit 881ea3f5 on December 16. We deployed each build
whose sources changed since its running build, and we checked each one.

| Image                        | Build                          | Check                                                                                                                                                                                         |
| ---------------------------- | ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| s3-mirror                    | `b2b294c63075`                 | `pip check` finds no broken requirements. boto3 is 1.44.19.                                                                                                                                   |
| Influx runtime               | `eab07485eb13`                 | The bridge runs forward cycles with no gaps in 168 hours.                                                                                                                                     |
| Influx public API            | `139a23b8c363`                 | 2 of 2 replicas are ready.                                                                                                                                                                    |
| operations                   | `5cb177484e4b`                 | 2 autoscaler runs pass, and TiTiler rolled out.                                                                                                                                               |
| Dagster                      | `4296609dcaa2`                 | The verifier Job passes, and the webserver answers 200.                                                                                                                                       |
| collectors                   | `b260a2566bbd`                 | A PurpleAir cycle passes. The Weather.gov image passes its entry check.                                                                                                                       |
| CVAT launcher                | `85dca999567d`                 | It answers 200 and has zstandard 0.26.0.                                                                                                                                                      |
| CVAT SAM3 and YOLO26 shims   | `b8297f16472d`, `d38447de7320` | They keep 0 replicas with new templates.                                                                                                                                                      |
| sensor notebook              | `bc7b24e1b4f0`                 | Hub revision 64 answers 200.                                                                                                                                                                  |
| field capture API and worker | `d9dc9ad2568d`                 | The schema Job passes, and `/healthz` answers 200. The worker keeps 0 replicas.                                                                                                               |
| field capture STT            | `1bb5db0272ad`                 | Its server module imports. It keeps 0 replicas.                                                                                                                                               |
| sensor ingestion             | `f34d1773fbdd`                 | The migration passes, and both Pods accept ChirpStack uplinks.                                                                                                                                |
| alert audit API              | `f34d1773fbdd`                 | Its schema check passes, and `/readyz` answers 200.                                                                                                                                           |
| sorter                       | `add6150d354e`                 | The image has ExifTool 13.68, AWS CLI 2.36.25, and rclone 1.75.0. Its first scheduled run, at 01:00 PT on December 17, passed. It reused all 102 sets, so no new media went through ExifTool. |

The sensor reconciliation build `d66b04b37cc4` is in its Job manifests. Both Job modules
import.

Better Auth and the map frontend keep their running builds. Since those builds, their only
input change moves the npm 12.0.2 pin into `dev/install/install_npm.sh`. The 11 Better Auth
source files in the running Pod match our files, and the Pod has npm 12.0.2.

We did not deploy the builds below. Their source changes do not reach the image, or the
workload is a database or our CI runner. We rolled them out on December 17, in the
[rollout](#rollout-of-the-held-builds-december-17) below.

- No change: alert-audit-backup, failure-runtime, and the CVAT gateway.
- Folder rename only: the CVAT server, semantic frontend, and CVAT Postgres images.
- Source list order only: postgres-tls and influx-restore.
- Databases: alert-audit-postgres, map-postgis, and timescaledb-spilo.
- CI: gitlab-runner.
- Stateful consumers of the operations image: the ThingsBoard ZooKeeper StatefulSet and the
  CVAT ClickHouse and Redis release.
- No workload: splat-compositor and both COLMAP runners.

Notes:

- The first cvat-sam3 build failed on a registry blob upload. The retry passed.
- The JupyterHub upgrade took over one init image field from an earlier `kubectl patch`. It
  uses `--force-conflicts`, as `vision/scripts/deploy_cvat.sh` does.
- We checked the Weather.gov image after we applied its CronJob, then added its fixture entry.
- The map deploy also applied the December 12 `ry-gpu-06` node exclusion to Better Auth and the
  field capture API.
- The last step of `map/scripts/deploy_map_stack.sh` checks the CILogon callback. It fails, as
  before, because CILogon has not registered the map callback. `map/TODO.md` tracks it.

## Rollout of the held builds (December 17)

On December 17 we rolled out the held builds above and checked each one. A peer session asked
us to add a Dagster build, so that the first splat approval takes effect. Times are UTC.

| Image                | Build          | Rollout                                                                                                   | Check                                                                                                                                                   |
| -------------------- | -------------- | --------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| failure-runtime      | `0421e1c4c6b2` | 39 CronJobs and the sorter installer at 15:38, the two MCP restart CronJobs by guarded patch              | The [qualification](../failure-runtime-qualify-1217/README.md) passed.                                                                                  |
| alert-audit-backup   | `64c15abd184f` | Its CronJobs at 15:38                                                                                     | The backups at 16:11, 16:21, and 16:31 and the WAL receipt checks passed.                                                                               |
| CVAT gateway         | `db6b5f2ff5b4` | Deployment at 15:38                                                                                       | `/healthz` answers, and the CVAT check passes.                                                                                                          |
| Better Auth          | `d71eb1bd4df5` | Deployment at 15:38                                                                                       | `/api/auth/ok` answers 200, and the stack check matches.                                                                                                |
| operations           | `5cb177484e4b` | ZooKeeper init image by guarded patch at 15:49, CVAT ClickHouse and Redis init images in Helm revision 43 | The quorum came back with the same zxid `0x5b0000000e`. ClickHouse and Redis are ready.                                                                 |
| CVAT server          | `28924c28a28a` | Helm revision 43 at 15:57                                                                                 | The migration Job passed. The CVAT check passes, and the public API answers 200.                                                                        |
| CVAT Postgres        | `c3e146f25431` | Helm revision 44 at 16:02, the East and Pacific replicas by guarded patch at 16:05 and 16:11              | The database is ready, and both replicas stream.                                                                                                        |
| postgres-tls         | `acab97cefb66` | The CVAT database sidecar in revision 44, the map and CVAT TLS health CronJobs                            | Manual and scheduled TLS health runs pass.                                                                                                              |
| influx-restore       | `a31c39278050` | The restore drill CronJobs at 15:38                                                                       | A manual run of each drill passed at 15:58. Each restored 1 org, 3 users, 6 tokens, and 4 buckets.                                                      |
| alert-audit-postgres | `74479a54f347` | Guarded patch, East at 16:12 and West at 16:17                                                            | The West primary archives WAL, and the East replica streams.                                                                                            |
| map-postgis          | `bb47baad633c` | Guarded patch, West from 16:17 to 16:23, East at 16:24                                                    | CloudNativePG switched the primary from instance 3 to instance 1. It archives WAL, and 3 replicas stream. The map site, API, auth, and STAC answer 200. |
| timescaledb-spilo    | `15d8de56cb6e` | Guarded patch, East at 16:25 and Pacific at 16:26                                                         | Both standbys stream.                                                                                                                                   |
| frontend             | `c9633e22aac0` | Pipeline 98380 built it from `427c2e72`. Applied at 16:36.                                                | The page and its script bundles answer 200, and the stack check matches.                                                                                |
| Dagster              | `8d22c8f57176` | Pipeline 98382 built it from `f19a11ed`. Applied at 16:41.                                                | The run Pod health check passes. The image holds the approval record.                                                                                   |
| gitlab-runner        | `096424f91582` | Helm revision 7 at 16:43, with the runner paused                                                          | The runner came back online. In pipeline 98383, job 211197 ran on it and reused `0421e1c4c6b2` for the unchanged failure runtime input `29e3ff7c51be`.  |

We did not roll out these builds:

- The semantic frontend has no CI build. The in-cluster builder makes it, and no new build
  exists.
- No manifest names splat-compositor.
- The seed fill commit `404b3e98` changed both COLMAP runner inputs after pipeline 98265. The
  peer session that owns that change builds them.

Notes:

- Of the 45 CronJobs on the new images, 17 passed after the apply. 4 are suspended. The other
  24 run daily, every two days, or weekly.
- `map-dagster-run-pod-health` failed once at 16:30, because Dagster GraphQL returned HTTP 500.
  That was 8 minutes after the map switchover. The runs at 16:40 and 16:42 passed.
- `cvat-opa` restarted once during revision 43. Its `/health` answered 500 while the backend
  that serves its policy bundle restarted.
- Revision 43 also applied repository changes that were not live: West-only placement and the
  `ry-gpu-06` exclusion for the CVAT workers, kvrocks, ClickHouse, and Redis. The
  quality-reports worker moved from East to West.
  [Release diff](rollout-1217/cvat-r43-vs-r42.txt)
- The Helm record listed three ConfigMaps that the cluster no longer had, so revision 43
  removed nothing live.
- The pin tool does not read the split `repository` and `tag` fields of the Bitnami values in
  `vision/k8s/cvat-postgres-regional-source-values.yaml`. We moved that tag by hand.
- We patched only the image field of each database. The node exclusion lists of the live
  clusters differ from our manifests in both directions, so a full apply would also move those
  lists.
- The live runner ran `caf2e752f1d4`, which no tracked file named. The README pin
  `99f86e8b536f` was older.
- Logs: [CVAT revision 43](rollout-1217/cvat-deploy-r43.log),
  [CVAT revision 44](rollout-1217/cvat-deploy-r44.log), and
  [runner revision 7](rollout-1217/runner-upgrade-r7.log)

## Node exclusion lists of the databases (December 17)

`k8s/config/cluster-node-exclusions.json` is the one source of each node exclusion list.
`python3 -m k8s.nodes.cluster_node_exclusions sync` writes each list into the manifest lines
that end in `# node-exclusions: <profile>`, and `check` passes on `main`. The 6 live database
clusters held the list from before December 3, the day we released the Cisco nodes and held the
UC Merced node. Nothing applied the database manifests after that change, because each apply
restarts the database.

Our choice: the manifests. Before the apply, no database Pod was on a node that the new lists
exclude. We applied the manifests from `main` one at a time. Times are UTC.

| Cluster                                                                       | Restart        | Check                                                                                                                                     |
| ----------------------------------------------------------------------------- | -------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `cvat-postgres18-east`, `cvat-postgres18-pacific`                             | 17:21 to 17:22 | Both stream.                                                                                                                              |
| `map-postgis-east-recovery-20261116`, `map-postgis-pacific-recovery-20261116` | 17:22 to 17:23 | Both stream.                                                                                                                              |
| `ihv-alert-audit-postgres`                                                    | 17:23 to 17:27 | It archives WAL, and the East replica streams. Its Certificate kept its December 2 issue.                                                 |
| `map-postgis-west-recovery-20261002`                                          | 17:27 to 17:32 | The primary switched from instance 1 to instance 3. It archives WAL, and 3 replicas stream. The map site, API, auth, and STAC answer 200. |

After the apply, `kubectl diff` of the four manifests shows no change.

The run Pod health check failed at 17:32, because Dagster GraphQL returned HTTP 500. The check
at 17:34 passed. It is the second such failure after a map switchover on this day.

Our decisions for the list:

1. Dagster reads the list from a ConfigMap, so a list change needs no Dagster build. The ODM
   batch Jobs and the COLMAP recovery read the list when they start a Pod. Today the list is in
   the Dagster image, so each list edit changes the image input hash.
2. A drift report compares the node rules of each live consumer with the list, in the weekly
   node review Job. The scheduler reads node rules only from a Pod spec, so the manifests keep
   their written lists.

## Node exclusion registry in a ConfigMap (December 17)

Decision 1 is live. Times are UTC.

- 6220168ea gives Dagster the registry from ConfigMap `ihv-node-exclusions`. The daemon, the
  webserver, and each run and step Pod mount it without `subPath`, and
  `IHV_NODE_EXCLUSIONS_PATH` names the file. `load_manifest` reads that file, or the repository
  file in a checkout, and it reads a `.gz` path as gzip. The Dagster image no longer carries
  the registry. The weekly review reads the same ConfigMap.
- At 18:08, `make cluster-nodes-deploy` published the ConfigMap in `ihv-cenic` and
  `nrp-thingsboard`. Each copy holds 8,967 gzip bytes, and each unpacks to the repository file
  (SHA-256 `663c433e22d7`). The review CronJob now names `ihv-node-exclusions`. A standalone
  review Job at 18:10 succeeded with 0 due records.
- A push without a build carried 6220168ea to `main`, so 74065a882 started the build. Pipeline
  98399 built `ihv-map-dagster@sha256:3285c4b79184`. It also carries the 60 s webserver
  connection recycle of 71ad589bd. 557d9197f moved the 3 Dagster pins.
- The live diff of `dagster.yaml` held only the images, the variable, the mounts, and the
  recycle. The daemon and the webserver rolled out from 18:23:52 to 18:24:28, with no run
  active.
- In the new daemon, the image has no registry copy, and the mounted file links to
  `..data/cluster-node-exclusions.json.gz`. `load_manifest()` reads 36 profiles and 62 nodes,
  and a placed Job excludes the 15 `dagster-runs` hosts. The run launcher carries the variable,
  the mount, and the volume. A manual `map-dagster-run-pod-health` Job passed at 18:25.

The old ConfigMap `ihv-cluster-node-review-registry-gzip` in `nrp-thingsboard` has no user. Its
removal waits for our OK.

a0a61da50 is a separate repair. The scan for unmarked hostname lists read the Pod records of
the December 17 qualification under `tmp/`, and it skips `tmp/` now.

## Live drift report (December 17)

Decision 2 is live. Times are UTC.

- 9a6995675 adds `k8s/nodes/live_drift.py`. Its `index` command reads the registry targets and
  writes one entry for each live consumer: the API version, kind, namespace, name, and
  profiles. Its `report` command reads each consumer through the Kubernetes API and compares
  each hostname list with the registry. Pipeline 98403 built the first operations image with
  it.
- 972825a66 adds the `drift` container to the review CronJob, a ServiceAccount, and a read-only
  Role in `ihv-cenic` and in `nrp-thingsboard`. The Roles allow only the kinds that the index
  names. Pipeline 98405 built `ihv-operations@sha256:238dd53c3f59`, and 37301eb7c moved the
  review CronJob to it.
- At 18:46, `make cluster-nodes-deploy` published both keys of `ihv-node-exclusions` in both
  namespaces. It created the ServiceAccount, the 2 Roles, and the 2 RoleBindings. Each copy of
  `cluster-node-consumers.json.gz` holds 1,399 gzip bytes and unpacks to the output of
  `python3 -m k8s.nodes.live_drift index` (SHA-256 `27332730511f`). The registry key did not
  change.
- Diagnostic Job `ihv-node-review-diagnostic-20261217-1848` ran both containers in 27 s. Its
  `drift` command printed the exit status and did not fail the Job. The review found 0 due
  records. The report checked 57 consumers, found 0 absent, and listed 15 unchecked targets. It
  exited 1, because 7 consumers differ from the registry.

| Consumer                                                                               | Profile         | Missing hosts                                                      | Extra hosts | Live state                                         |
| -------------------------------------------------------------------------------------- | --------------- | ------------------------------------------------------------------ | ----------- | -------------------------------------------------- |
| StatefulSet `nrp-thingsboard/thingsboard-native-valkey-v3`                             | `core-services` | `ry-gpu-06.sdsc.optiputer.net`                                     | none        | 1 Pod, on `knuron.calit2.optiputer.net`            |
| StatefulSet `ihv-cenic/map-postgis`                                                    | `monitoring`    | `ucm-fiona01.ucmerced.edu`                                         | 6           | 0 replicas                                         |
| Clusters `map-postgis-east`, `map-postgis-pacific`                                     | `monitoring`    | `gdc-mren-dtn.scidmz.northwestern.edu`, `ucm-fiona01.ucmerced.edu` | 10          | Unrecoverable, 0 ready                             |
| Clusters `map-postgis-east-recovery-20261012`, `map-postgis-pacific-recovery-20261012` | `monitoring`    | The same 2 hosts                                                   | 10          | 0 ready                                            |
| Cluster `map-postgis-west`                                                             | `monitoring`    | The same 2 hosts                                                   | 10          | Unable to create required cluster objects, 0 ready |

The extra hosts come from the list before December 3, such as the 2 `gpn-cisco` nodes. The 5
Clusters and the StatefulSet come from `map/k8s/postgis-pgstac.yaml`,
`map/k8s/postgis-regional-replicas.yaml`, `map/k8s/postgis-regional-recovery-20261012.yaml`,
and `map/k8s/postgis-west-replica.yaml`. The `-recovery-20261116` Clusters and
`map-postgis-west-recovery-20261002` replace them. The valkey manifest is
`sensors/thingsboard/k8s/native/01-coordination.yaml`.

The first weekly report runs on Monday December 21 at 16:00. It fails until each of the 7
consumers matches the registry or leaves the targets.

The unchecked targets are 4 Helm values files and 11 one-off Jobs. The Job of
`k8s/monitoring/alert-audit-schema.yaml` shows as `ihv-cenic/None`, because it has only a
`generateName`.

## Old map database objects retired (December 18)

Our December 17 decisions for the 7 drifted consumers: apply the valkey StatefulSet, delete the
6 old map database objects, and delete the old review ConfigMap. Three of those Clusters owned
claims, so their delete also removes 6 claims and their volumes. Our second decision: archive
those claims to S3 first. Times are UTC on December 18.

- At 00:34 we deleted ConfigMap `ihv-cluster-node-review-registry-gzip` in `nrp-thingsboard`.
  No object in the namespace or the repository named it.
- At 00:34 we applied `sensors/thingsboard/k8s/native/01-coordination.yaml`. The only change
  was `ry-gpu-06.sdsc.optiputer.net` in the valkey list. The valkey Pod restarted from 00:34:13
  to 00:35:13 and is ready on `patternlab.calit2.optiputer.net`. ZooKeeper kept its revision
  and 3 ready Pods.
- At 00:57:47 we deleted StatefulSet `map-postgis` and Clusters `map-postgis-east` and
  `map-postgis-pacific`. They owned no claim. Claims `map-postgis-data`, `map-postgis-east-1`,
  `map-postgis-east-1-wal`, `map-postgis-pacific-1`, and `map-postgis-pacific-1-wal` kept their
  UIDs and stay bound.
- At 02:17:45 we deleted Clusters `map-postgis-west` and `map-postgis-east-recovery-20261012`,
  after their 4 archives passed. Their claims stayed in `Terminating` until 02:22:27. The
  `kubernetes.io/pvc-protection` finalizer waited for the finished archive Pods, which still
  named the claims. We deleted those Jobs after we saved their logs.
- At 06:31:36 we deleted Cluster `map-postgis-pacific-recovery-20261012`, after its 2 archives
  passed both checks. We first deleted its finished archive Job, so its claims, Services, and
  Pod were gone at 06:31:41.

### Archive method

[`claim_archive.py`](claim-archive/claim_archive.py) runs in one Job for each Cluster. The Job
mounts the 2 claims read-only and runs as UID and GID 70 with all capabilities dropped.
Gatekeeper rule `psp-capabilities` refused `DAC_OVERRIDE`, so the archive runs without root and
leaves out the root-only `lost+found`. For each claim, the script:

1. Streams `tar` of the top-level members (`pgdata` or `pg_wal`) through `age` to a multipart
   upload in the West S3 bucket `ihv-cenic`, under `_backups/map-postgis-retained-claims/`. It
   refuses to write over an object or a receipt.
2. Encrypts to the recovery recipient in ConfigMap `ihv-alert-audit-backup-recipient`, and to a
   one-time readback key that exists only in the Pod memory.
3. Downloads the object, decrypts it with the one-time key, and lists the tar. It compares the
   ciphertext size and SHA-256, the tar size and SHA-256, and the entry count.
4. Writes a receipt `<claim>-<stamp>.json` next to the object.

A restore needs the recovery identity:
`age -d -i <identity> <claim>-<stamp>.tar.age | tar -xf -`. The Jobs were
[West](claim-archive/west.yaml), [East](claim-archive/east-r2.yaml), and
[Pacific](claim-archive/pacific.yaml). The receipts are in
[`receipts.jsonl`](claim-archive/receipts.jsonl).

| Claim                                         | UID        | Entries | File bytes     | Object bytes   | Object SHA-256 | Stamp              |
| --------------------------------------------- | ---------- | ------- | -------------- | -------------- | -------------- | ------------------ |
| `map-postgis-west-1`                          | `c75824f8` | 2,487   | 11,838,842,144 | 11,843,019,466 | `9f3eb0fe9414` | `20261218T005601Z` |
| `map-postgis-west-1-wal`                      | `796667e2` | 268     | 2,231,369,855  | 2,232,054,090  | `74906a420978` | `20261218T005601Z` |
| `map-postgis-east-recovery-20261012-1`        | `84b5b985` | 2,504   | 14,062,494,963 | 14,067,222,890 | `8fdf9012d6a8` | `20261218T011328Z` |
| `map-postgis-east-recovery-20261012-1-wal`    | `1b78efd4` | 273     | 2,214,594,032  | 2,215,276,874  | `1092821bc44c` | `20261218T011328Z` |
| `map-postgis-pacific-recovery-20261012-1`     | `ec046893` | 2,506   | 14,062,686,439 | 14,067,415,450 | `78b879d816cc` | `20261218T005902Z` |
| `map-postgis-pacific-recovery-20261012-1-wal` | `b2f92393` | 274     | 2,231,371,248  | 2,232,058,698  | `6d13e95c6e1e` | `20261218T005902Z` |

All 5 checks passed for each claim. The 6 claims hold 46,641,358,681 file bytes.

The first East Job ran on `jax-ps.jsu.edu`. That node went NotReady at about 01:08, and the Job
failed with exit 255. The retry excluded that node and ran on `mmc-ps.mmc.edu`. The first run
left an unfinished upload of 26 parts and 1,744,830,464 bytes, stamp `20261218T005704Z`.
[`list-multipart.yaml`](claim-archive/list-multipart.yaml) lists unfinished uploads and objects
under the prefix.

[`recovery_check.py`](claim-archive/recovery_check.py) then proved each object with the
recovery identity itself. Its [Job](claim-archive/recovery-check.yaml) reads the bucket with
`s3-readonly-credentials` and mounts Secret `chirpstack-backup-recovery-identity`. For each
receipt, it decrypts the whole object and compares the same 5 values. At 03:58, it passed for
all 4 West and East objects in 265 s. At 06:31, it passed for the 2 Pacific objects in 222 s.
That run used the same Job with the name suffix `-pacific` and `PREFIX` set to the Pacific
folder. Its results are in [`recovery-checks.jsonl`](claim-archive/recovery-checks.jsonl). The
first try of this check started at 03:06. Its node went NotReady at about 03:44, and the Pod
was evicted with no log. At 17:18:24 UTC on December 18, a peer session asked us to delete that
Failed Job, UID `0359eb57`. We saved its YAML and deleted it.

From about 02:58 to 03:06, the NRP API refused each write with
`etcdserver: mvcc: database space exceeded`. Reads and the running Pods continued.

The Pacific Job ran on `yge-nrp-01.kreonet.net`. Its upload ran at about 0.9 MB/s, so at 02:29
we extended the Job deadline from 6 to 18 hours. The Job finished at 06:25. The data claim took
16,368 s to upload and the WAL claim took 3,035 s.

### Live state after the delete

At 06:32, the West writer has 2 of 2 instances ready, and both November 16 copies stream from
it. The `map-postgis` Service selects `map-postgis-west-recovery-20261002-3`. Services
`map-postgis-east-rw` and `map-postgis-pacific-rw` belong to the November 16 copies, so the
writer's `replica.source` entry `map-postgis-east` still resolves to a live copy. Only the
`map-postgis-west` entry in `externalClusters` names a missing Service. No Cluster uses it as a
source.

The repository change removes `map/k8s/postgis-regional-replicas.yaml`,
`map/k8s/postgis-regional-recovery-20261012.yaml`, `map/k8s/postgis-west-replica.yaml`, and the
StatefulSet from `map/k8s/postgis-pgstac.yaml`. Service `map-postgis-west-metrics` moves to
`map/k8s/postgis-regional-monitoring.yaml`, because it selects the live writer. The registry
loses those 4 targets, the `map-postgis-existing` profile, and the `gp-engine.usd.edu` record.
The `ihv-cenic` drift Role no longer reads StatefulSets.

At 06:43 we published the index again from commit `ce094677a` and applied the narrower Role.
Diagnostic Job `ihv-node-review-diagnostic-20261218-0640` then checked 51 consumers and found
no drift and no missing object. Its deadline check exited 1 for the 14 records due December 18,
which the node review item in `TODO.md` tracks. At 17:18:24 UTC, a peer session asked us to
delete that Failed Job, UID `91aabe6e`. We saved its YAML and deleted it.

Certificate `map-postgis-west-regional-server` and its Secret stay live until we approve their
delete. Only the deleted `map-postgis-west` Cluster used them. On December 18 we chose to keep
both objects for now. On December 20 we approved the delete, and we deleted both at 07:01 UTC.
We kept the Certificate and the Secret metadata, without the key.
[Delete](../west-cert-delete-1220/)

## Retained claims without a database (December 18)

Five claims stayed bound after the delete, because no deleted object owned them. They are
`map-postgis-data` of the native StatefulSet and the data and WAL claims of the original East
and Pacific copies. Our December 17 archive decision named only the 6 claims of the 3 Clusters.
On December 18 we chose to archive these 5 claims too, and to delete each one after our OK for
that claim. We also approved the abort of the unfinished East upload.

At 15:39 UTC, [`abort-east-upload.yaml`](claim-archive/abort-east-upload.yaml) aborted the
upload with stamp `20261218T005704Z`. The Pod aborts only an upload with the same key, start
time, part count, and byte count. After the abort, the prefix had no unfinished upload.

Before the Jobs started, no Pod mounted any of the 5 claims. At 15:40 UTC, three Jobs started
with the same script and the same checks. Their S3 folders use the names of the original
owners. All 3 old setups ran PostgreSQL as UID 70, the user of the archive Job.

| Job                                            | S3 folder             | Claims                                               | Region    |
| ---------------------------------------------- | --------------------- | ---------------------------------------------------- | --------- |
| [Native](claim-archive/retained-native.yaml)   | `map-postgis`         | `map-postgis-data`                                   | `us-west` |
| [East](claim-archive/retained-east.yaml)       | `map-postgis-east`    | `map-postgis-east-1`, `map-postgis-east-1-wal`       | `us-east` |
| [Pacific](claim-archive/retained-pacific.yaml) | `map-postgis-pacific` | `map-postgis-pacific-1`, `map-postgis-pacific-1-wal` | `pacific` |

The Pacific Job has an 18-hour deadline, because the first Pacific upload ran at about 0.9
MB/s.

On December 18 we gave the OK to delete all 5 claims, each after its archive passes the
readback check and the recovery identity check.

The Native Job finished at 15:47 UTC on `ry-gpu-06.sdsc.optiputer.net`, and the East Job at
16:16 UTC on `sl-um-es2.slateci.io`. All 5 readback checks passed for each claim. The receipts
are in [`receipts.jsonl`](claim-archive/receipts.jsonl).

| Claim                    | UID        | Entries | File bytes     | Object bytes   | Object SHA-256 | Stamp              |
| ------------------------ | ---------- | ------- | -------------- | -------------- | -------------- | ------------------ |
| `map-postgis-data`       | `b94b804a` | 2,456   | 11,183,016,608 | 11,187,015,498 | `1a2a45115d72` | `20261218T154033Z` |
| `map-postgis-east-1`     | `5378adb5` | 2,499   | 12,307,662,579 | 12,311,959,514 | `19008a246fb2` | `20261218T154046Z` |
| `map-postgis-east-1-wal` | `56ff2aff` | 284     | 2,382,365,316  | 2,383,095,626  | `6e4ab260798f` | `20261218T154046Z` |

At 16:52 UTC, two copies of the recovery check Job started, with the name suffixes
`-retained-native` and `-retained-east`. Each set `PREFIX` to its own folder with a trailing
slash, because `map-postgis` is also the start of the other folder names. The Native check
passed 1 of 1 objects in 88 s, and the East check passed 2 of 2 in 149 s. The results are in
[`recovery-checks.jsonl`](claim-archive/recovery-checks.jsonl).

We saved the Job logs and deleted the finished Jobs. Then no Pod used the 3 claims. We deleted
`map-postgis-data` at 16:54:45 UTC and the East pair at 16:55:19 UTC, and all 3 were gone 15 s
later. The West writer and its replica stayed ready, the `map-postgis` endpoint stayed on the
writer, and the East copy stayed ready. The commit also removes the `map-postgis-data` claim
from `map/k8s/postgis-pgstac.yaml`, so an apply cannot create an empty claim with that name.

The disk alert `IHVMapPostgresVolumeSpaceLow` matched `map-postgis-data`, the original
`map-postgis-<region>-<n>` claims, and the West writer claims. It did not match the claims of
the live East and Pacific copies, because their names have `-recovery-20261116`. The rule now
matches each claim of a CNPG Cluster named `map-postgis-<region>-recovery-<date>`, so it covers
the 8 live database claims and the retained West pair `map-postgis-west-recovery-20261002-2`.
Each live claim had at least 70% free space, so the new rule did not fire. We applied it at
16:56:46 UTC.

### Pacific pair

The Pacific Job ran on `dtn-gpu2.kreonet.net` and finished at about 20:25 UTC. The data claim
took 14,042 s to upload, and the WAL claim took 2,652 s. All 5 readback checks passed for each
claim.

| Claim                       | UID        | Entries | File bytes     | Object bytes   | Object SHA-256 | Stamp              |
| --------------------------- | ---------- | ------- | -------------- | -------------- | -------------- | ------------------ |
| `map-postgis-pacific-1`     | `e465c63c` | 2,498   | 12,307,657,692 | 12,311,953,882 | `cf0ce546a6b5` | `20261218T154324Z` |
| `map-postgis-pacific-1-wal` | `b4165615` | 284     | 2,382,365,316  | 2,383,095,626  | `2b83834949ca` | `20261218T154324Z` |

At 21:04 UTC, a copy of the recovery check Job started with the name suffix `-retained-pacific`
and `PREFIX` set to the `map-postgis-pacific/` folder. It passed 2 of 2 objects in 142 s.

We saved the Job logs. At 21:08:26 UTC we deleted the archive Job, this check Job, and the two
finished check Jobs of the October 12 archives, with the suffixes `-r2` and `-pacific`. Then no
Pod used the 2 claims. We deleted them at 21:08:42 UTC. All 5 claims are now gone. The Pacific
copy `map-postgis-pacific-recovery-20261116` stayed in recovery and streamed from the West
writer with 0 s of replay lag.

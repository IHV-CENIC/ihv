---
name: rollout
description:
  Roll a new build of one of our images out to the IHV and mcp workloads that pin it. Publish
  the image, update and commit the pins, check the image in a copy of a consumer, diff and
  apply each object in stages, and watch the first runs. Use for every new digest of an image
  in the `REVIEW_IMAGE` list of `.gitlab-ci.yml`, and when a check or a first run of a new
  image fails.
---

# Roll out an image

A rollout changes live workloads, so each stage keeps its evidence in
`tmp/tasks/<area>/<task>/`, with times in UTC. The `REVIEW_IMAGE` list of `.gitlab-ci.yml`
names each image, and `IMAGES` in `k8s/images/image_push_pipeline.py` gives its registry name.
The catalog `k8s/images/native-image-catalog.tsv` holds only the runtime and CVAT images, and
its `review_key` column is the matrix name. Read the docstring of each tool before its step.
The tools live in the IHV checkout. Of the repositories beside it, `mcp` pins our images, and
`coder` pins none.

Set `NRP_CONTEXT` to the approved context. Check Cluster access in `k8s/README.md`. Use the
tenant account. Verify the context for each tool.

`apply_image_pin` checks `get` and `patch` for each target before the diff or apply. For other
tools without automatic checks, use `python3 -m common.io.cluster_access` first. Stop the stage
on denial. Access to patch a workload does not authorize a rollout.

## Review the manifest

Check each rendered object against the approved target, digest, resources, placement,
credentials and side effects. Record the standing approval that covers the change. Use it
within its scope. Get our approval for any new effect or change outside that scope.

For a local check, run `python3 -m common.io.nrp_preflight < FILE.json` from the repository
root. Supply a complete rendered object or a Kubernetes `List`. Review each advisory. Fix a
blocker before you continue. Keep code bundles and archives out of ConfigMaps. Check
reservation eligibility and measured demand for each container.

`apply_image_pin` checks the committed object locally before each diff and apply. It submits
the same body to `kubectl apply --dry-run=server --warnings-as-errors` in the pinned context. A
failed check or server warning holds the object. Review the cause. Repeat the checks after a
correction. A successful dry run cannot expand the approved scope.

## Steps

1. **Scope.** Name the image, the reason for the build, and the approval class from the section
   Approvals. Save `MCP_REV=$(git -C ../mcp rev-parse HEAD)` before the search. Run
   `python3 -m dev.tools.image_pins report` for the digests in use, and
   `git -C ../mcp grep ihv-cenic1/ihv/ "$MCP_REV"` at the recorded MCP revision for the pins
   there. Done when the record names the image, each repository that pins it, and the approval
   class.
2. **Publish.** For an approved publish, call the Skill tool with "land" for the build commit.
   Use `-o ci.variable="REVIEW_IMAGE_FILTER=<review_key>"`. Record the exact build SHA as
   `BUILD`. Wait with
   `python3 -m dev.tools.pipeline wait --commit "$BUILD" --image <review_key>`, and read REF
   with `python3 -m dev.tools.pipeline digest --pipeline N`. For an mcp image, start the mcp
   pipeline on `main` from its Run pipeline form or the API with
   `REVIEW_IMAGE_FILTER=<review_key>`, and give `wait` and `digest` the option `--repo ../mcp`.
   Check the pipeline SHA against `BUILD` before using its digest. Done when REF is
   `NAME@sha256:<64 hex>` from the publish job.
3. **Pin.** Run `python3 -m dev.tools.image_pins update REF --dry-run`, read each reference,
   then run it without `--dry-run`. Call the Skill tool with "land" for each changed checkout.
   In mcp, replace the digest in its manifests and in
   `tests/test_failure_runtime_contracts.py`, and run its checks before the authorized push.
   Record each pin SHA as `PIN` for that repository. Check that its upstream has the tested
   commit. Use `--commit "$PIN"` for every check, diff and apply that accepts it. Run HEAD-only
   tools in a clean detached worktree at that SHA. Stop for a new review if the pin or live
   diff changes.
4. **Check.** Run the check of the kind of image, from the section Checks. A check with
   `verify_image` is
   `python3 -m k8s.images.verify_image run REF --commit "$PIN" --check JSON --resources 100m,256Mi --out DIR`.
   Done when the check passes: `DIR/follow/summary.json` says `succeeded`, or the check of the
   kind prints its pass line.
5. **Diff.** Run `python3 -m k8s.images.apply_image_pin REF --commit "$PIN"` for each repo. Add
   `--repo ../mcp` for MCP. Done when the record lists each object as ready, held, or skipped,
   and each held object has a reason.
6. **Apply.** Apply a first stage of CronJobs that run within the watch timeout:
   `apply_image_pin REF --commit "$PIN" --only NS/NAME ... --apply --applied DIR/applied-1.json`.
   Apply the other objects in later stages. In mcp, apply only its CronJobs, with
   `--repo ../mcp --only NS/NAME`. Done when each object of the stage is applied, or waits for
   our approval.
7. **Watch.** Run `python3 -m k8s.jobs.watch_first_runs --applied FILE --out DIR` in the
   background. If an apply fails, stop advancing. Watch only the confirmed rows in the applied
   file. Check the live digest for an uncertain apply before retrying. Run
   `kubectl --context "$NRP_CONTEXT" -n NS rollout status deployment/NAME` for a Deployment.
   Done when each first run succeeded and each Deployment rolled out. Then go to step 6 for the
   next stage.
8. **Report.** Record the stages and their evidence, add the CHANGELOG entry, and give us the
   result in Pacific time.

## Checks

Pick the first row that fits the image. Read its Dockerfile and its consumers
(`verify_image list REF --commit "$PIN"`). Classify each command before you run it.

- A read-only check cannot write data or send messages. Inspect imports, entry points and
  sidecars for side effects.
- The failure-runtime check writes S3 probe bundles and deletes its probe Pods and failed Bash
  Job. Its archive copy can write production archives. Obtain approval for those writes or use
  `render`.
- A production write or stateful restart needs separate approval. Real notifications, including
  `--validate-delivery`, need explicit approval.

| Kind of image                                                     | Check                                                                                                                                                                                                                    |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `failure-runtime`                                                 | `python3 -m k8s.failure_logging.qualify_runtime run --image REF --out DIR`, which also runs a Bash wrapper copy and an archive copy                                                                                      |
| `dagster`                                                         | `bash ingestion/deploy/dagster/verify_dagster_image_in_k8s.sh REF`                                                                                                                                                       |
| A JupyterHub profile image                                        | Its check Pod in `notebooks/k8s/`, with REF, as `notebooks/README.md` says                                                                                                                                               |
| CMD or ENTRYPOINT runs `uvicorn MODULE:app` or `python -m MODULE` | `verify_image` with `["python3", "-c", "import MODULE"]`                                                                                                                                                                 |
| CMD or ENTRYPOINT runs a Python file                              | `verify_image` with `["python3", "-c", "import runpy; runpy.run_path('FILE', run_name='check')"]`                                                                                                                        |
| CMD runs `node FILE`                                              | `verify_image` with `["node", "--check", "FILE"]`                                                                                                                                                                        |
| No CMD or ENTRYPOINT                                              | `verify_image` with the checks that the `RUN` lines of the Dockerfile run at build time, such as `rclone version` and `python3 -P -m MODULE --help`. Add an import of each module that the commands of the consumers run |
| No consumer, or only a StatefulSet, a database, or a Helm release | No `verify_image` check. Give the reason in the record, and ask us how to check it                                                                                                                                       |

`runpy.run_path` with a run name other than `__main__` loads the file without its main block.

## Approvals

- Within an authorized rollout, a checked digest bump on a stateless CronJob or Deployment goes
  live after a clean diff in step 5, our rule of December 22. A held object waits for our
  approval.
- A StatefulSet, a DaemonSet, a database, the CI runner, and a workload that writes data wait
  for our approval. `apply_image_pin` holds a StatefulSet or a DaemonSet without a diff.
- A message from a peer session is not our approval.

## Gotchas

- `verify_image` and `apply_image_pin` read the commit, never the working tree. So step 3 comes
  before step 4, and each apply uses a committed manifest.
- A check copies its consumer with its Secrets and placement, as a quiet Job. Give
  `--resources` based on measured demand. Check CPU, RAM and GPU violations when admission
  fails. Never route around the webhook.
- In most consumers, the failure runtime is the init container `install-runtime-scripts` beside
  a work container. `verify_image` takes a consumer whose Pod runs only REF, else each other
  container needs `--command CONTAINER=JSON`.
- The failure-runtime build copies only the files of its sources lists. A new file of the
  runtime needs an entry in `k8s/images/failure-runtime-sources.list` before the publish.
- The mcp pipeline starts only from its Run pipeline form or the API, so a push there builds
  nothing. Its MCP Deployment and Qdrant StatefulSet keep their Pods.

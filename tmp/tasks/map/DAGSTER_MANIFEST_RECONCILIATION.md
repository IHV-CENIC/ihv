# Dagster Manifest Reconciliation, September 23, 2026

The Dagster webserver, daemon, and run launcher use the same pinned image in the checked-in
manifest and in `ihv-cenic`. Both Deployments reported one ready replica when checked. The
September 23 ODM memory rollout used targeted image patches. A full apply was held because the
original combined manifest also proposed changes to the run-pod health CronJob.

The review compared `kubectl diff` output, parsed live resources, and the checked-in YAML. The
initial diff had these parts:

| Resource                   | Difference                                                                                                                                    | Disposition                                                                                                                                 |
| -------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| Webserver and daemon       | `MAP_CAPTURE_GALLERY_URI` had the same value but a different env-list position.                                                               | Match the live order in the manifest. No Pod-template change remains in the new diff.                                                       |
| Dagster instance ConfigMap | YAML indentation, comments, quoting, and the position of one `env_vars` entry differ.                                                         | Parsed keys and values match. A core apply would replace the text with the checked-in form.                                                 |
| Run-pod health CronJob     | The manifest has newer operations and failure-runtime images. It also changes the Python module path, runtime copy command, and `PYTHONPATH`. | Keep the healthy live CronJob in place. Move its desired definition to `dagster-run-pod-health.yaml` for an independent review and rollout. |

The health schedule, node exclusions, selectors, resource limits, failure policy, and alert
owner do not change in this split. The live CronJob reported a successful run at
`2026-09-23T23:00:15Z` before the split. Moving its YAML file does not delete or restart the
live CronJob. A future health rollout must review that file's live diff and image contents
separately.

The core manifest now contains no CronJob. Its new live diff contains only the Dagster instance
ConfigMap text. The parsed configuration has the same values, including the launcher image,
resource bounds, node exclusions, and environment variables. The deployment images and Pod
templates match live. The reviewed diff predicts that a full core apply would leave the health
CronJob and two Dagster Deployment Pod templates unchanged. This has not been verified by a
live apply. The server dry run accepted the core manifest but warned that the live instance
ConfigMap and PVC lack a last-applied annotation. It would add those annotations during a
client-side apply. A server-side dry run found field manager conflicts, so use the documented
client-side command after reviewing the diff. No full apply was made during this review. Keep
the two manifests as separate apply units. The command and diff snapshots are in
`tmp/dagster-manifest-reconcile-20260923/`.

# Direct-ODM West rule, December 22

On December 22 we decided that the direct-ODM stages that read or write the West scratch claim
in bulk require `us-west`. Commit `7134df871` made `set_direct_odm_region` choose the rule from
the `workspace` volume of each stage Job. Times are UTC.

## Image

Pipeline 99502 for `7134df871` published
`ihv-map-dagster@sha256:01cc8fe247549d1f7adcb7923f18a6b047697770dbfc064feaa980269ecc8177` from
inputs `2dc330b8` at 18:40. The live Dagster ran the build of `312cda6d8` from December 18. The
new image also carries the 83 commits since then that change its inputs, such as the survey
relocation work and the Splat workflow changes.

The `test` job of that pipeline failed on one assertion in
`tests/ingestion/dagster/test_pod_contract.py`. It named `gpu-17.nrp.mghpcc.org`, which the
class commit `cbcbc8a04` released. Our local runs had skipped `tests/ingestion/dagster`, which
runs only with `make test-dagster`. Commit `3015adc19` compares the run list with the
`dagster-runs` profile, and `make test-dagster` passed 293. The failure was in a test, not in
the image.

## Qualification

[`gen_job.py`](gen_job.py) wrote the Job `odm-west-probe-1222`, which ran
[`probe.py`](probe.py) in the new image with the published registry mounted. The probe renders
each stage Job and each retry Job and checks its `us-west` rule. [The log](probe.log) shows the
expected rule on all 11 Jobs:

| Rule      | Jobs                                                                                    |
| --------- | --------------------------------------------------------------------------------------- |
| Required  | metadata, processor, source download, workspace upload, retry processor, retry metadata |
| Preferred | local metadata, local processor, COG, retry local processor, retry local metadata       |

Each stage Job avoids the 36 hosts of the published `dagster-runs` profile, and each retry Job
also avoids its failed node. We deleted the probe Job after we saved its
[final state](probe-job-final.yaml).

## Pins

`image_pins update` moved the 3 references in `ingestion/deploy/dagster/k8s/dagster.yaml` from
`8e37ce9d`. `kubectl diff` showed only those image lines
([diff](../rollout/dagster-image-diff.txt)). The suspended big-sets resubmitter and the one-off
database role Job keep their own pins.

## Deploy

No Dagster run or step Job was active at 19:00. A second `kubectl diff` showed only the 3 image
lines ([diff](../rollout/dagster-image-diff-1900.txt)). The apply from 19:00:18 to 19:01:14
rolled the webserver and the daemon to the new image, and the instance ConfigMap now gives new
run Pods that image. The webserver served at 19:01:08, and the daemon sensors ran without an
error. A run Pod that starts from now on renders its stage Jobs with the new rule.

## Trial

Each Dagster run after the apply used the new image, `…80269ecc8177`. From 19:10 to 20:23, the
8 scheduled runs of `map_direct_odm_batch_job` passed ([runs](runs-1901-2030.json)).

We started `standalone_cluster_smoke_job` at 20:14:31 as a trial with the tag
`ihv/trial=dagster-image-01cc8fe24754`. This job writes only `cluster-smoke-*` reports, and its
copy step is a dry run. The review-actions job reads its own fixed paths, so the trial changed
no input of another job. Each of its 4 steps passed from 20:15:32 to 20:25:36
([run](smoke-run-1222.json)):

- The unsorted intake read 83,581 objects and found 69 sets. Each set needs review.
- The sorted registration wrote 1 set to the smoke catalog.
- The review table wrote its Markdown, CSV, decision CSV, and JSON files.
- The summary approved no set, because no set was ready, so the copy dry run had 0 operations.

# CASPAR COLMAP image release

GitLab main accepted release commit `5a2d0661`. The pipeline has one `colmap-runner-caspar`
build job. All 55 focused pipeline tests passed.

The replay uses the previously reviewed CI patch, the same pinned solver base, and the same
files in the build context. The input hash differs because it includes the node exclusions
registry. All three registries render the same build placement.

Verify the GitLab receipt and use its digest for native GPU qualification. The four held Jobs
still require verification of the approved dataset bindings before release.

- [GitLab build job](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/jobs/199717)
- [Expected image inputs](expected-plan.json)
- [Prior review](../caspar-ci-1820-20261126-XhfCsr/README.md)

## GPU qualification

The synthetic model contains six cameras, 2,500 points and 15,000 observations. The retained
solver exits with a CUDA error when no device is present. The CPU control reduces reprojection
RMS from 2.03 pixels to less than one millionth of a pixel.

The CPU image cache Job and the one-GPU Job both passed server dry run with the retained image.
Both target one West node. The GPU Job mounts only temporary storage and requests no account
token. The cache Job requests no GPU. Use the verified image digest and check free capacity
again before submission.

- [GPU fixture](native-caspar-fixture.py) and [Job renderer](render-gpu-fixture.py)
- [Native model control](native-model-control.json)
- [Server admission results](gpu-host-admission.jsonl)

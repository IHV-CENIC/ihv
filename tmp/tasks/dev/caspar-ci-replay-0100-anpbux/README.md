# CASPAR COLMAP image release

GitLab main accepted release commit `5a2d0661`. The pipeline has one `colmap-runner-caspar`
build job. All 55 focused pipeline tests passed.

The replay uses the previously reviewed CI patch, the same pinned solver base, and the same
files in the build context. The input hash differs because it includes the node exclusions
registry. All three registries render the same build placement.

GitLab job 199717 completed and published the dedicated image. Its receipt matches the exact
release commit and build inputs. The CPU cache Job verified the solver executable and package
import with the immutable digest. The four held Jobs still require verification of their
approved dataset bindings. See the [publication proof](publication-proof.json) and
[cache proof](gpu-cache-qualified.json).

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

The pinned image completed the synthetic fixture at 02:05:37 UTC on November 28 with one
RTX 2080 Ti. With CUDA enabled, CASPAR reduced reprojection RMS from 2.0293 pixels to
0.0000374 pixels. Hiding CUDA caused the control to fail before it wrote a model. The
qualification observer confirmed that all four held Job specifications still match the
originals. See the [native GPU proof](gpu-native-qualified.json).

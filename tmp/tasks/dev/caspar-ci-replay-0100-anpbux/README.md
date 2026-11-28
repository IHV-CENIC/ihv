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

# InfluxDB reverse reconciliation release

The replay of the reviewed fix changes `bridge.py` and its regression test. The image input
SHA-256 matches the reviewed plan. Ruff and all three focused tests passed.

GitLab main accepted release commit `b7111e4c`. The pipeline contains one job,
`publish-review-image: [influx-runtime]`. The receipt observer checks the commit, image name
and input hash before it accepts a digest.

The current Deployment has one ready replica and uses the `Recreate` strategy. A read-only
database check found two target watermarks and no repair checkpoints. The live logs still show
intermittent reverse HTTP 400 errors. After rollout, verify both forward watermarks and the
reverse cycle.

- [GitLab build job](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/jobs/199714)
- [Reviewed fix](../influx-reverse-0605-sfCu1lR8/README.md)

# InfluxDB reverse reconciliation release

The replay changes `bridge.py` and its regression test. The image input hash matches the
reviewed plan. Ruff and all three focused tests passed. GitLab job 199714 published the digest
from release commit `b7111e4c`.

The Deployment and its new Pod use the verified digest. The installed source hash matches the
reviewed file. Both forward watermarks advanced after rollout. Two complete scans found no gaps
across 168 hours in the `ihv` bucket. The `ihv-lsn50` bucket had no eligible reverse hours. The
installed same-second check issued a bounded Flux read and returned no error.

The Deployment change replaced only the image pin. The repair window, attempt limit, hourly cap
and point budget match the baseline. No repair checkpoints changed.

- [GitLab build job](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/jobs/199714)
- [Verified image receipt](validated-receipt.json)
- [Live verification](live-qualification.json)
- [Reviewed fix](../influx-reverse-0605-sfCu1lR8/README.md)

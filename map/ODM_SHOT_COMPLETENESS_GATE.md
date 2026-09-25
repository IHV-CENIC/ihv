# ODM shot completeness screen

The repository controller now checks shot retention before a COG Job and again before catalog
registration. It applies the check to RGB and multispectral ODM products. A product must keep
at least 90% of its initial camera shots in one reconstruction component. Missing or invalid
counts fail the review. A temporary S3 read error leaves the job at its current state for a
later tick. The review saves the report hash, counts, ratio, and decision.

This is a hold trigger, not a quality certificate. A complete camera count can still produce
warped rows, gaps, or poor band alignment. The existing multispectral GPS error limits remain 5
m average and 10 m CE90. RGB jobs get the shot check, but this change does not add a GPS error
limit for RGB or a GCP accuracy test.

## Retained report check

On September 25, a read-only S3 check found these ODM reports. Each June reconstruction has one
component and no GCPs. Their camera-to-GPS metrics also pass the existing multispectral screen.

| Report        | Initial shots | Kept shots | Kept share | Report SHA-256                                                     |
| ------------- | ------------: | ---------: | ---------: | ------------------------------------------------------------------ |
| June 1 Big 1  |           561 |        560 |     99.82% | `8d6b3f29d93c6f5718ddac19d94ca0b6bd9e490b1bf1efb9e21f39c3f0b6e30f` |
| June 1 Big 2  |         1,387 |      1,384 |     99.78% | `1e3130f62829e64840f66b5ece9ec6fdaeba0d799cee1d43f5d8d7bf18ac36a4` |
| June 8 Big 2  |         1,258 |      1,257 |     99.92% | `181a9f0c75fd9777c27f1a792502093ae2c0e63f1efb6c4cfc54d1f42503033d` |
| June 17 Big 2 |         1,288 |      1,288 |    100.00% | `cbfdca3117cabbec5f9fb0ec701433def41a27686be3edd731b19d213d4bfc31` |

The exact source keys, parsed metrics, and read script are in
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/odm-shot-quality-20260925/evidence.tgz`.
Its SHA-256 is `4ed53f9082a36e92a33c6fa066508596d5e88f4e18ac121eeffca3133837f0b6`. S3 readback
matched the local archive. The June 1 Big 1 report is under its capture prefix. The other three
are under their dated Big 2 mission prefixes. Each has `derivatives/odm/odm_report/stats.json`
below `IHV/PUBLISHED/UGCS/`.

The held July 27 H4 control kept 59 of 67 shots, or 88.06%, in one component. It would fail
this screen. A separate higher-feature trial kept 62 of 67, or 92.54%, but still did not yield
a publishable image. See `tmp/h4-quality-tests-20260919/evidence/` and `ODM_QUALITY.md`.

## Rollout status

Focused tests cover the 90% boundary, disconnected components, malformed counts, both image
classes, and RGB COG blocking. Kubernetes access recovered on September 25. The registry later
recovered and image `sha256:f34695bad7da3888b0e8c34469d1e909e16f935614b01dc64a1159eca4341d6d`
passed registry readback and a fresh in-cluster pull/import check. The West v2 daemon,
webserver, and run launcher now use it. Keep the quality-policy TODO open. A new eligible RGB
job and a multispectral job must exercise the deployed gate before this result counts as live
validation. Valid-pixel coverage, row shape, cross-band alignment, and RTK/GCP evidence still
need their own checks.

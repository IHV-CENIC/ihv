# September acceptance live raster screen

On September 27, the terminal September approval on the scratch PVC matched its S3 copy at
SHA-256 `14d7769c26b4425d2cf04b066b58bbfbfa32cfa90f88a375b154033346f78854`. It records 50
completed entries. Each had one planned COG URL. A fresh public HTTP HEAD returned 200 for all
50 COGs. This establishes current object access at those URLs, including COGs whose catalog
items are held or retired.

The public STAC API returned 49 of the 50 derived raster items. Forty-seven items had a `data`
asset at the planned COG URL. Two items still existed but had no data asset and retained their
quality holds: March 25 F `derived-odm-f-202603251213-005` and the July 27 combined Big 1–4
item. The standalone August 11 Big 4 item `derived-odm-202608111232-006` returned 404 after its
reviewed retirement in [AUG11_DUPLICATE_PRODUCT_REVIEW.md](AUG11_DUPLICATE_PRODUCT_REVIEW.md).
Its old COG still returned 200; it is not a second public product.

TiTiler `/cog/statistics` returned HTTP 200 and more than zero valid band-1 pixels for all 47
items with public data assets. Each request used `max_size=128`, so these are small raster
samples. They do not measure native valid pixels inside the assigned boundary, row gaps,
spectral alignment, or ground accuracy. The 50 completed approval states and this delivery
screen cannot close those quality reviews or the 21 held source sets.

The
[live screen evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/ortho-completion-20260918/live-screen-20260927.tgz)
has SHA-256 `3e86ef09c851b3ad4d9d9accc3e888d608074bad429fa18c34c910f7ada35d01`; S3 readback
matched. It contains the approval snapshot, extracted product list, request scripts, live STAC
and COG responses, sampled pixel results, and a count summary. The screen finished by
2026-09-27 14:45 UTC. Recheck live state before using it for publication or move decisions.

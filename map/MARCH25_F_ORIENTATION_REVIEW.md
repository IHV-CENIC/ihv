# March 25 F RGB orthomosaic review

## Source and product

The historical completed ODM run for `DJI_202603251213_005` selected all 141 native RGB photos.
An ETag-bound header read found one nadir photo and 140 photos near −45° gimbal pitch. The
current 10° nadir admission rule rejects this mixed set for a new ODM processor run. ExifTool
agreed with the header parser on one nadir and one oblique sample. The source audit has no
missing pitch or model.

`ingestion/direct_odm_metadata_job.py` records the versioned all-image review and fails its Job
when any parsed photo has unknown or non-nadir pitch. Normal admission in
`ingestion/direct_odm_batch_transitions.py` and explicit retries in
`ingestion/direct_odm_batch_retries.py` require that successful versioned Job. The historical
catalog hold records the quality decision; it is not the processor admission check.

The registered product is `derived-odm-f-202603251213-005`. Before this review, its live
dataset record and public STAC item both said `published`; the STAC item exposed one GeoTIFF
data asset. A fresh public range request returned 206 for the 253,169,117-byte COG. GDAL read
it as a 12,321 by 11,578-pixel COG with about 1.63 cm pixels.

## Optical review

The full preview shows continuous vineyard rows in the center. A center crop retains row
structure. The east crop has severe warped and smeared texture, and the full preview also shows
distortion near its other edges. This visual check does not measure georegistration or
plant-level accuracy. The source pitch and visible edge damage are enough to reject the product
as a nadir orthomosaic for quantitative use.

## Catalog hold

The live dataset record now has `processing_state=needs_review` and an orientation review
reason. The STAC item now has `ihv:processing_state=needs_review`, `ihv:quality_hold=true`, and
no raster data asset. The public STAC search still returns the item and its review reason. The
public map therefore does not offer it as an imagery layer. A fresh browser load and reload
showed 91 other imagery layers and no March 25 F layer.

This hold preserves the source files, the historical ODM product, the COG, and its object
version. All 141 source JPG keys retained their reviewed ETags and sizes. The COG still returns
the same ETag `"ae054ed6074a3f4ce00c7d9d090b15f5-31"` and version
`vVtk2PWfO5cdEvVEIizfUjtaJJOCE.P`. Direct access to the COG remains possible through its URL.
Do not treat that access as approval for nadir measurement.

The catalog writes used the existing audited dataset and pgSTAC upsert paths. Before and after
records, the 141-image header audit, and the three review images were uploaded and read back at
`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/orientation-march25-f-review-20260924/`.
The local hash manifest is `tmp/orientation-20260924/march25-f-durable-evidence.json`. The
historical plan and COG bytes were not rewritten.

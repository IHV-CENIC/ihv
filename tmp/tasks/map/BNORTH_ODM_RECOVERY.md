# July 24 B-North ODM recovery

The retry of `DJI_202607241209_014` resumed on September 22, 2026. The original failed ODM Job
remains in Kubernetes as `map-local-odm-drone-multispectral-20260724-b-north-dji-588a6c88` (UID
`8fb1a582-2828-4361-8140-7875d45593a9`). Its Pod was evicted after a node taint and a node API
connectivity timeout. These events do not establish why the node failed.

The retry Job, `map-odm-retry-drone-multispectral-20260724-b-north-dji-222f457b`, excludes
`gp-engine.usd.edu` through required node affinity. Kubernetes resumed it at 06:09:33 UTC and
marked it complete at 07:17:36 UTC on September 22. The Job used a fresh download init
container, an ODM 3.6.2 process init container, and an upload container. Kubernetes recorded
one successful Pod.

The full-resolution COG Job `map-cog-drone-multispectral-20260724-b-north-dji-20260-588a6c88`
ran from 07:19:00 to 07:27:18 UTC and completed. The live catalog published
`derived-odm-b north-202607241209-014` at 07:29 UTC. Its source is the registered July 24
B-North capture. The public STAC search returns one item with the expected data asset:

`https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/BLOCKS/B-North/2026-07-24/m3m/DJI_202607241209_014/odm_orthophoto.cog.tif`

On September 25, an anonymous HTTP request returned 200 with a 10,352,515,559-byte TIFF. The
endpoint accepted a byte-range request and returned the BigTIFF header. GDAL opened the public
file as a 21,801 by 32,689 pixel, five-band UTM zone 10N raster with six overviews per band. A
rendered overview showed the B-North field and scan rows. This verifies reconstruction and
public delivery. It does not prove the underlying node failure cause or final optical quality.
The original eviction evidence remains in `tmp/odm-recovery-20260922/`.

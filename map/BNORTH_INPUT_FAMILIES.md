# June 26 B North input families

The source set `DJI_202606261337_008` has 2,040 direct objects. Of these, 2,032 are images:
1,440 spectral TIFFs and 592 RGB JPEGs. The saved completed ODM `images.json` contains exactly
the same 1,440 TIFF names as the current source listing. It has 360 capture UUIDs, each with
one Green, Red, RedEdge, and NIR image. This verifies the spectral-only recovery input, not the
optical quality of its orthomosaic.

| Source images                                 | Count | Multispectral recovery status  | Separate RGB status            |
| --------------------------------------------- | ----: | ------------------------------ | ------------------------------ |
| Complete four-band spectral families          | 1,440 | Selected in saved ODM metadata | Not applicable                 |
| Nadir D-camera RGB paired by capture sequence |   360 | Not selected                   | Preserved for separate RGB use |
| Oblique D-camera RGB without spectral family  |   230 | Not selected                   | Separate RGB review required   |
| Alternate F-camera JPEGs                      |     2 | Not selected                   | Optical role not reviewed      |

The 590 D-camera JPEG object identities still match the September 24 header audit. All 230
oblique names in that audit are the D-camera files without spectral partners. The two F-camera
JPEGs share spectral sequence numbers but were outside that header audit; this report does not
assign them a camera pitch or a processing approval. All 592 JPEG source objects remain at
their sorted source keys. No RGB mosaic is claimed for them.

The per-JPEG status report records each current S3 key, size, ETag, modification time, family
role, and processing status. Its readback matched the uploaded bytes:

`s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/input-family-audit-20260924/bnorth-20260626-rgb-status.json`

SHA-256: `db4abfd01db9a30eeb4862331adb68abf9f44060a06c55e20939fbd7b4892b9c`. The source
listing, saved ODM `images.json`, prior RGB header audit, and local comparison remain under
`tmp/input-family-20260924/` and `tmp/orientation-20260924/`.

The new direct-ODM metadata check uses ODM's parsed capture UUID and band name. It admits a
multispectral workspace only when every selected capture has exactly the four spectral bands
and no RGB image. It writes `odm-input-family-review.json` and holds a workspace with paired or
RGB-only images, incomplete spectral families, duplicate bands, or unknown family metadata. The
report marks RGB-only images for separate review. This prevents a future full-source retry from
silently combining RGB captures with the spectral mosaic. The historical 1,440-image recovery
remains intact.

The direct-ODM guard was published as image tag `20260924-odm-families-41f3a86` at immutable
digest `sha256:68f55a8d11bc983d18e43ab656d8344d0ecf9dd275a565ae0c207267afa3c853`. The isolated
published-image Job `verify-map-dagster-hmw78` passed. The live Dagster daemon, webserver, and
run launcher use that digest. Both Deployments are ready, and the webserver returned HTTP 200.
A fixture run inside the deployed daemon admitted a four-band spectral set and held the same
set with a paired RGB image. No new B North ODM processing was triggered by this guard rollout.

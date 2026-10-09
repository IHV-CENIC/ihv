# Historical orthomosaic source links

The September 21 pre-migration snapshot identified 12 missing `derived_from` IDs on ten
orthomosaic products. The September 24 live catalog still had those gaps. Seven source records
for processing groups pointed to empty S3 prefixes. The actual capture folders were present at
the `source_inputs[].set_prefix` paths recorded on the products.

The seven group records described exactly the sum of the named captures' JPG and TIFF files:

| Processing group  | Images |    Image bytes |
| ----------------- | -----: | -------------: |
| June 26 B North   |  2,032 | 18,568,454,144 |
| July 3 B North    |  1,770 | 17,910,005,760 |
| June 22 Big 2     |  3,845 | 38,248,038,400 |
| May 27 Big 4      |  3,840 | 38,251,798,528 |
| June 26 C High PG |  2,940 | 29,427,548,160 |
| July 3 C High PG  |  2,940 | 29,423,652,864 |
| July 3 F          |  1,865 | 18,831,831,040 |

Exact S3 names assigned every saved ODM `images.json` photo to one physical capture. None was
unmatched or ambiguous. B North's June 26 ODM cache selected 1,440 spectral photos from its
2,032 source images. The separate RGB status is in
[BNORTH_INPUT_FAMILIES.md](BNORTH_INPUT_FAMILIES.md). For the other six products, the saved ODM
photo count equals the group image count. The source records use the image count and image
bytes. Sidecars and video files remain in their physical folders and are included in the
separate S3 identity checks.

All five July 3 `DJI_202607031255_005` ODM photos have GPS points inside block I. The September
24 repair created an I source record but left its URI at the F sorted path and held it in
`needs_review`. The F product retained this input in its lineage because ODM parsed the five
photos. Each new source STAC item used the median geotagged ODM input location as a point. The
point did not claim a capture or raster footprint.

The September 27 file-level review found that the one photo family and its MRK observation are
in I. Video 0002 has all sampled subtitle GPS in F. Video 0003 spends most sampled time in F,
then crosses I and leaves both fields. Video 0004 is stationary outside F and I. Moving the
whole physical mission folder to I would misfile the videos. The guarded split moved five
photos and the MRK, 51,097,730 bytes total, to the I sorted path. Versioned delete markers hide
their old F keys after full target-byte verification. The F path now holds 15 video and
mission-log objects totalling 14,688,126,195 bytes. No current source object was duplicated.

The I source record and public STAC asset now point to its I prefix and have `sorted` state;
the path-mismatch review row was retired with audit history. The F product still links to that
I source, has the same COG asset, and names its corrected source input path. Its historical F
coverage estimate had used mixed-route video GPS even though the ODM input from this set was
the I photo family. That estimate was withdrawn from the live record and public STAC item, with
its digest retained for audit. This change does not claim revised F valid-pixel coverage. The
video routes are cataloged separately below.

The
[media partition evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july3-005-media-partition-20260927/evidence.tgz)
has SHA-256 `b322b9dc6fc10200a0fd962c0494ee77b97dc7b8a1b588fee8e29651d1e8a419`. It contains the
SRT and photo location report, exact S3 identities, the guarded move plan, rollback simulation,
catalog before and after states, public STAC readbacks, and final inventories. S3 readback
matched the local archive.

All six remaining MP4 streams passed a direct probe and first-frame extraction. Their lengths
agree with the matching SRT intervals. Three paired video source records now hold their exact
down/front MP4 and SRT assets and timed aircraft paths:

| Clip | UTC capture interval | Route from down-camera SRT    | Catalog state               |
| ---- | -------------------- | ----------------------------- | --------------------------- |
| 0002 | 20:08:29–20:15:30    | 12,622 samples in F           | Registered F                |
| 0003 | 20:15:30–20:22:31    | 8,406 F, 264 I, 3,951 outside | Registered reviewed mixed   |
| 0004 | 20:22:31–20:23:10    | 1,149 outside F and I         | Registered reviewed outside |

The 0003 path has separate timed segments for F, transit, I, and transit. Its single-block
field is empty. The near-stationary 0004 clip has a point display location outside both fields
and a short capture path. Both initially entered review. The deployed policy now accepts an
evidenced mixed or outside-block video scope without assigning a false block ID. A guarded
rollback simulation passed before the two records changed to `registered` and their review rows
were retired with audit history. Live catalog and public STAC readbacks match the planned
geometry, assets, scope markers, and empty block IDs. An F bounding-box search returned 0002
and 0003, but not 0004. These paths describe aircraft positions, not viewed-ground coverage or
proof of a usable orthophoto.

The
[video geography evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july3-005-video-geography-20260927/evidence.tgz)
has SHA-256 `d934c76d89acf6daa8b41b4de24ce63bd9349feb53feb6ec27ecba6e744b7e49`. It contains the
six extracted frames and hashes, source object identities, SRT route summary, guarded catalog
plan, live readback, and public STAC search results. S3 readback matched the local archive.

The
[video scope review evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july3-005-video-scope-review-20260927/evidence.tgz)
has SHA-256 `4285a79968ab22960465ca7aaa7d66182fc05dcc26b8c768eea310e8ebcd4746`. It contains the
guarded plan, rollback script, before and after catalog states, and public STAC item and search
readbacks. S3 readback matched the local archive. Dagster build Job
`build-ihv-map-dagster-20260927-video-route-re-1277394840-051236` and verification Job
`verify-map-dagster-r72zm` completed. The daemon, webserver, and run launcher use image digest
`sha256:6a9e4adce0594075a8128f76f1fb4259f678c43d4f189d8b69b31473554d41fd`; the live daemon
returned no review reasons for both evidenced routes before the catalog update.

The guarded catalog transaction added nine physical source records, retired the seven empty
group aliases and their STAC/footprint rows, and changed four product records. Three of the
four replaced old `m3m-capture` links with existing records at the same physical prefixes. The
fourth replaced the F alias for the five-photo capture with the block I source ID. All ten
orthomosaic product IDs, creation times, COG URIs, and STAC asset maps stayed the same. The
group `source_set_id` values still name processing plans. `derived_from` names cataloged
physical inputs.

The exact catalog plan includes before and after states, S3 object identity digests, and ODM
cache ETags. We verified its readback from the
[S3 plan](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/source-link-reconciliation-20260924/catalog-plan.json)
(SHA-256 `218662ef761561c36f4dd931886752d32170efa4a12ea64ca07c560c5a0c4cf5`). A full rollback
simulation passed before apply. The applied transaction checked all ten physical prefixes
again. Public STAC GET requests then found all nine new sources and ten unchanged product IDs,
and returned 404 for all seven retired aliases. The
[public readback](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/source-link-reconciliation-20260924/public-readback.json)
has SHA-256 `40ec237dd40bc06b15bd887514f912de9150e5c44db6c7b1b977a1378fc874a4`. Local analysis
and guarded scripts remain in `tmp/source-links-20260924/`.

A whole-catalog check after this repair found 31 other products with 48 unique unresolved
source IDs. Twenty-five of those IDs named populated physical source records under older
`m3m-capture` names. Their exact S3 paths matched 25 existing source records. A fresh listing
checked 54,158 objects under those paths. A guarded transaction updated the lineage of 23
products to use the existing source IDs. It did not change product IDs, COG URIs, or public
asset maps. A rollback simulation passed before the transaction. Public STAC readback confirmed
all 23 links and asset maps after the transaction.

The
[alias-link plan](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/source-link-reconciliation-20260924/existing-alias-plan.json)
has SHA-256 `76a4283e0cf41c5b90d38db1b4ed45e08637b5f5ef4a3bf89985fc19ed8f7aae`. The
[public readback](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/source-link-reconciliation-20260924/existing-alias-public-readback.json)
has SHA-256 `4c0b75112e5ecbb64ed89476d1b1f3e16117e4cd4ea7d769dc20da622953fadb`. A fresh
whole-catalog check then found nine products with 23 unique unresolved source IDs. Their nine
group source records pointed to empty S3 prefixes. The 22 distinct physical capture folders
were present, including four under `IHV_UPLOAD/_unsorted/M3M/`. Saved ODM caches assigned all
74,430 input photos to one physical folder each. No photo name was unmatched or ambiguous. The
August 4 mission used 3,075 images from its final capture; that folder holds 3,099 images. The
new source record counts all 3,099 physical images and records the 3,075 photos that ODM used.

A guarded transaction registered 21 physical source records, reused one existing record,
retired nine empty group aliases, and fixed the nine product lineages. Two June 17 products
share two physical captures and now use the same source IDs for them. The new IDs use the
capture date and DJI folder name without an unverified route label. Their STAC geometry is the
median geotagged ODM photo location. Their `needs_review` state retains the need for spatial
classification. The four unsorted folders stayed in place.

Six retired group aliases had review queue rows for a missing block ID. Those rows described
the empty virtual group records. The transaction retired the rows with audit history. A
rollback simulation passed first, including S3 object identity, ODM cache ETag, and review row
checks. Public STAC readback found all 21 new sources and all nine product IDs, with the prior
asset maps intact. It returned 404 for all nine retired aliases. The
[remaining-source plan](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/source-link-reconciliation-20260924/remaining-source-plan.json)
has SHA-256 `71c0735aea4625529df84bbe4c1bc3871d86e784ed44fbc70d603bf57b5edaa7`. The
[public readback](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/source-link-reconciliation-20260924/remaining-public-readback.json)
has SHA-256 `fc848c5d59a98c425ee7cd49a8abca336fe07608622899c33dc9c07e51d48c29`. A fresh
whole-catalog query found 206 records and zero unresolved `derived_from` IDs. The source-link
TODO stayed open until the registration path prevented empty group aliases on reruns.

The direct ODM registration path now checks whether a planned set names a physical capture. It
skips catalog registration for a virtual group set. Before it writes a public COG product, it
resolves every input to exactly one catalog source at that input's S3 prefix. It corrects an
old input ID when the physical source has a different catalog ID. It rejects missing,
duplicate, or repeated physical sources. A direct single-capture product must link to its
registered source at the same sorted path. This guard prevents a plan rerun from restoring the
empty group aliases or publishing a product with unresolved lineage.

The guard was published as image tag `20260924-odm-source-links-94def5b` at immutable digest
`sha256:b7240483658060cc97f3de99c25da15defd4b0670b9d2bbfe7538237f83a9d7f`. The isolated
published-image Job `verify-map-dagster-82hqw` passed. The live daemon, webserver, and run
launcher use that digest. Both Deployments are ready, and the webserver returned HTTP 200. A
read-only check inside the deployed daemon rejected all nine virtual groups and resolved the
nine historical product lineages against the live catalog. That catalog had 206 records and
zero unresolved source links.

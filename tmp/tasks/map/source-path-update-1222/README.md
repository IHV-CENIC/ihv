# Source path update for moved and split sets

On December 22 we decided that no set that feeds a map moves until a path-update step exists
([decision 1](../catalog-quality-1222/sorting-review.md#decisions-of-december-22)). The step
runs after the copy passes its check and before the delete of the original. It changes the old
path to the new one in four places: the catalog source record, the survey journal, the
provenance of each map, and the survey policy. It runs only when the file lists match, with a
dry run first.

This note lists what a move breaks today and the design choice that the step needs.

## What a move breaks today

1. **Duplicate maps.** The survey skips a candidate only when its version is already in the
   journal (`ingestion/odm/survey/area_pipeline.py:258-260`). The version hash covers
   `source_inputs` with each `set_prefix` and the selected object keys
   (`area_planning.py:120-131`). A moved set gives a new version, so the survey queues a second
   map of the same captures.
2. **Identity collision.** `_physical_id` finds the source record by `storage_uri`, and else
   falls back to an ID from the date and set name only (`area_pipeline.py:86-109`). That ID is
   the old record, whose URI differs, so registration stops with "Physical source identity
   collides with another URI" (`:124-127`).
3. **A 2-hour hold.** The journal keys each source by prefix, and its inventory hash covers the
   full keys (`source_inventory.py:23-54`). A moved set is new and pending, and a pending
   source holds its whole day (`source_collection.py:83-131`).
4. **Split pieces conflict.** Discovery groups sources by capture name
   (`area_discovery.py:83-124`). Two route pieces of one flight share the name, so both are
   held as `conflicting_capture_identity`.
5. **Policy bindings.** `launch_exclusions` and `source_selections` bind an exact prefix and
   inventory hash (`area_discovery.py:39-44`, `:343-351`). A move turns them into mismatch
   holds.
6. **No set-level pause.** The review move deletes each object right after its own verified
   copy (`ingestion/review/actions/copy_execution.py:143-151`). There is no point where a whole
   set is copied and checked but nothing is deleted. The sorted-mismatch executor has that
   point (`ingestion/sorting/mismatch/execution.py:93-94`), but it writes only `BLOCKS/`.
7. **Unfinished maps.** An admitted product keeps its frozen admission and downloads from its
   `set_prefix` (`batch_transfer_jobs.py:278-279`). A set that an unfinished product reads must
   not move.

Published map IDs and COG paths do not change in any option, because the COGs live under
`IHV/PUBLISHED/`.

## Options for the duplicate-map problem

On December 22 we chose option A.

**A. Capture identity (recommended).** A relocation ledger in the journal maps each new object
key to the key where the survey first saw it. Discovery joins the pieces of a split flight back
into one capture, and planning hashes the version with the first-seen keys. A moved or split
capture keeps its version, so the survey sees the existing map and skips it. The catalog, the
provenance, and the transfer Jobs use the new paths.

One module owns the ledger: `record(old prefix, pieces)` and `resolve(key)`. It also fixes the
identity collision and the split conflict. This is the largest change, and later moves need no
new code.

**B. Version aliases.** The step runs a dry survey tick with the new paths. It adds each new
version to the journal as an alias of the existing map. This is smaller, but the step must
predict the planner exactly, and split pieces still conflict in discovery.

**C. Freeze moved captures.** Moved captures leave the survey. Their maps stay, and the step
changes only the paths that people read. Smallest, but those captures can feed a new map only
after a manual policy change, for example at the next processing revision.

## Plan for option A

1. Done: the ledger module with tests. It records a move and a split, resolves keys, and
   refuses a change of size or ETag.
2. Done: the survey works in first-seen space. A test shows that a moved capture keeps the
   version of its map. See [slice 2](#slice-2-the-survey-works-in-first-seen-space).
3. The path-update step: a dry run that compares the old and new file lists by relative name,
   size, and ETag. Then, under the survey lock, it writes the ledger and the catalog source and
   product records with their STAC items. It writes a receipt with each value before and after.
4. The move executors call the step after all copies of a set pass and before any delete. The
   review move first copies and checks a whole set, then deletes.
5. The step refuses a set that an unfinished product reads.

## Slice 2: the survey works in first-seen space

The journal, the policy, and the version hash keep the first-seen prefix and keys of each
capture. Only the reads from S3 use the current keys. This makes the step smaller than our
first plan. The journal and the policy are identity records, so the step does not change them.

- `ingestion/odm/survey/relocations.py` holds the ledger. The survey reads it from
  `survey-areas/relocations.json`. Each current key maps to its first-seen key and ETag, with
  the size and ETag of the copy. `current_keys` gives the reverse lookup for downloads.
- Collection lists the current folders of a relocated capture. It maps each object back to its
  first-seen key and ETag (`first_seen_inventory`). The digest does not change, so the capture
  keeps its qualified report, its policy bindings, and its map version.
- The crawl does not add a piece folder as a source. Collection also removes a piece that a
  crawl recorded during the copy.
- A relocated capture does not enter native review again, because the review reads the
  first-seen keys. A capture that changed after the move is held with reason
  `relocated_source_changed`. A capture with an incomplete review is held with reason
  `relocated_source_review_incomplete`.
- A new admission names the current key of each relocated image in `source_locations`. The
  download Job copies each image from its current folder. A current key must keep the image
  name, the capture folder name, and the capture date. The ODM preflight still checks each
  image against its first-seen ETag, so a bad copy stops the Job.
- Tests: 18 in `test_relocations.py`, 5 in `test_relocated_sources.py`, 1 admission test in
  `test_area_pipeline.py`, and 5 download tests in `test_selection_download.py`. One download
  test runs real rclone.

Without a ledger file, the survey and the download Jobs work as before.

## Splits, combines, and later passes

On December 22 we decided how splits and combines work.

- A split moves files into route or block folders. The ledger keeps the original folder and
  each new folder. Its `history` lists every relocation with its time, its original folders,
  and its new folders.
- A combine does not copy files. It is a processing group: its members are set folders, and the
  download Job reads each member's files from the folder that holds them now. Direct-ODM groups
  already work this way through `source_inputs`, and the survey groups same-day captures the
  same way.
- A folder holds the files of one capture. The ledger refuses a piece with files of two
  captures and names a processing group as the alternative.
- Relocations can stack. A later pass can move a piece again or put the pieces of one flight
  back in one folder, and each file still resolves to its first-seen key.
- Sorting runs again after each batch, because a split can create pieces that only a later pass
  sees. Each pass has the same dry run, copy check, path update, and OK before any delete. The
  passes stop when a pass finds no new move, split, or group.

## Rules for the step and the executors

- A destination folder must not exist before the copy. Collection removes each piece from the
  journal. If a piece were a capture folder of its own, a map that reads it would lose its
  source record.
- The journal must show the capture as settled: qualified, held, or absent.
- No unfinished product may read the capture.
- A change of the qualification rules does not review a relocated capture again.

## Sidecar files stay with their media

On December 22 we added rules so that a move, split, or regroup keeps each sidecar file with
its media. We counted the files in 209 real capture folders.

- All files of one DJI capture share a name `DJI_<14 digits>_<4 digits>` and move as one unit.
  The unit includes the bands, SRT, THM, SCR, `.TIF.aux.xml`, `_point#` and rebuilt clips, and
  hidden `.trinf` files. The ledger refuses a split that puts one capture in two pieces.
- Folder sidecars name no capture. Examples are the flight `_Timestamp.MRK`, the PPK `.nav`,
  `.obs`, and `.bin` files, and notes. 158 of the 209 folders have flight sidecars. Each piece
  must hold an identical copy, and the ledger reads the copies back as one first-seen file. A
  regroup refuses copies that differ.
- The step lists 0-byte files too, because three real SRT files are empty.
- The other cameras in the bucket follow the same rule. An Insta360 capture is
  `<date>_<time>_<number>`, with both lens streams, the LRV preview, `.pb` and thumbnail files,
  split parts, and MP4 exports. A Meta glasses photo or video keeps its XMP. An iPhone image
  keeps its Live Photo MOV, edited copy, and XMP. A Sony ARW keeps its HIF.
- A file that no rule names counts as a folder sidecar. A split must copy it into every piece,
  so the ledger refuses a split that would leave it behind. Two hand-named Insta360 exports are
  such files now.
- The step refuses a folder with subfolders, because the inventory lists only direct files. One
  Big-3 capture of 2026-05-25 (`DJI_202605251334_004`) has a `_frames/` subfolder. It is the
  only capture folder with a subfolder in `IHV/SORTED/` and `IHV_UPLOAD/`.
- In that folder, four items are generated, not flown. On May 27, two days after the flight,
  someone made them on the Mac from the clip `DJI_20260525133707_0001_F_point0.MP4`: every
  frame as a TIF (12,632 frames, 67.7 GB), an ExifTool 13.55 dump `all_metadata.json` (2.1 GB),
  and the DJI data tracks `dji_meta.djmd` and `dji_debug.dbgi`. No pipeline reads them. Both
  local sorted trees (`ihv-studio-ext` and `ihv-cenic-nvme`) hold them, and the nightly upload
  sent them to S3 on September 21. A move in S3 alone would come back, because that upload only
  adds files.
- On December 22 we moved those four items to
  `IHV/EXPERIMENTS/video-frames-20260527/UGCS/Big-3/2026-05-25/m3m/DJI_202605251334_004/DJI_20260525133707_0001_F_point0/`,
  with the frames in `frames/`. The order kept a checked copy at each step:
  1. A Job (`frames_move.py copy`) copied the 12,635 objects (69,852,206,401 bytes) on the S3
     server and checked each key, size, and one-part ETag.
  2. Same-volume renames moved them on both Mac Studio drives. Each drive then held all 12,635
     files with the same sizes, and none stayed in `SORTED`.
  3. A server-side rename moved the Nextcloud copy, so the daily push sees no change. A sample
     of frames kept its sizes and times.
  4. A Job (`frames_move.py delete`) checked the new keys again, then sent plain deletes for
     the old keys. S3 keeps their last versions behind delete markers.
- The West shared-media CephFS claim and its East and Pacific copies still hold the old paths,
  because those copies only add files. They do not copy `IHV/EXPERIMENTS/`.
- Some companions are in other folders of a card upload, such as the Insta360 `.pb` files in
  `MISC/Camera01/` and the DJI THM and SCR files in `MISC/THM/<flight>/`. The sorter must put
  them in the capture folder before the path update.

## Deletes and S3 versioning

On December 22 we read the bucket settings. Versioning is on, no lifecycle rule expires old
versions, and there is no object lock. A plain delete adds a delete marker, and we can restore
the last version. A delete that names a version ID removes that version for good. The executors
must never send a version ID. Versioning does not protect against a loss of the Ceph cluster,
so a delete still needs a verified copy and the OK for each folder. On December 22 we decided
that no executor sends a delete with a version ID.

Copies outside the West Ceph cluster, as of December 22:

- No other S3 region holds media. The regional S3 Jobs copy only compute logs, state archives,
  and the Dagster reports to the Central and East buckets.
- The nightly Job copies `IHV_UPLOAD/` and `IHV/SORTED/` into the West shared-media CephFS
  claim. The East and Pacific shared-media copies read that claim every day and keep the files
  that the source deletes. East last passed at 04:53 PT on December 22. Pacific had no success
  yet after its restart that day. `IHV/PUBLISHED/` is in neither copy.
- Nextcloud is the NRP service, and NRP says it stores files on CephFS. Its region is not
  documented. It holds the Mac Studio trees, not the files that pipelines write.
- NRP also offers an HA S3 pool that replicates each bucket to all three main Ceph sites.

On December 22 we chose to mirror the whole bucket outside the West cluster. Facts for that
choice:

- The bucket holds 21.0 TiB in 2,072,183 current objects. The largest prefixes are
  `IHV/PUBLISHED/` (11.4 TiB), `IHV/SORTED/` (5.6 TiB), and `IHV_UPLOAD/_unsorted/` (1.5 TiB).
  Older versions add to this.
- The NRP portal does not issue HA pool keys. The admins create them. The NRP admin page says
  that the pool is for mission-critical services, that each byte costs about 5 times its size
  in raw disk, and that the smallest site had about 127 TiB free in September 2026. A full
  mirror needs about 105 TiB of raw disk.
- Our keys already reach a bucket named `ihv-cenic` on the Central and East endpoints. That
  bucket holds keys that only East writes, such as the ThingsBoard WAL archive, so a full
  mirror needs its own bucket.

The Nextcloud push caps one sync of a share at 2,000 held server files (`--max-moves`, passed
to rclone as `--max-delete`). This is our cap, not a Nextcloud limit. A sync that reaches it
blocks the share until we clear it. Before December 22, rclone saw a move on the Mac as an
upload plus a removal, so we renamed the clip folder on the server by hand. Since then the push
runs rclone with `--track-renames`. A moved file that keeps its name, size, and time is renamed
on the server, and a rename does not count toward the cap. A real-rclone test moved 5 files
with a cap of 1 and renamed all 5.

## Slice 3: the path-update step

`ingestion/odm/survey/path_update.py` has `update_capture_paths` and `deletion_ready`.

- A dry run lists the original folders and the pieces, with 0-byte files. It runs the ledger
  checks with the sidecar rules. It checks that the survey journal has settled each capture and
  that no unfinished map reads an original folder. It lists each catalog change with its value
  before and after, and it writes nothing.
- An applied run writes the ledger first. Then it saves each changed record through
  `update_dataset_record`, which refreshes the STAC item and writes a `dataset_relocated` audit
  event. Last, it writes a receipt under `survey-areas/path-updates/`. A refused apply also
  keeps a receipt. A rerun finds its ledger step and changes nothing more.
- A source record keeps its ID. `storage_uri` names the piece with the most files of the old
  main folder. `relocation.original_folders` keeps the folders of the first move, and
  `relocation.current_folders` lists each folder that holds files now. A map input in
  `source_metadata.source_inputs` gets the same fields. STAC items show `ihv:relocation`.
- `ingestion/catalog/source_folders.py` names every folder of a record. The survey matchers,
  the sorted ODM registration, and the sorted scan use it. A map registered from a moved folder
  gets the current paths through `relocated_input`.
- Each survey tick writes the digest of its ledger as `relocations_sha256`. `deletion_ready`
  returns reasons until a tick has used the new ledger and no unfinished map reads an original
  folder.
- Tests: 32 in `test_relocations.py`, 9 in `test_path_update.py`, 3 in
  `test_source_folders.py`, and new cases in `test_area_pipeline.py`, `test_sources.py`, and
  `test_sorted_datasets.py`.

## Open after slice 3

- Slice 4: the executors call the step after all copies pass and before any delete. They wait
  for `deletion_ready` and check that bucket versioning is on. The review move copies and
  checks a whole set first.
- An executor that moves a folder on the Mac Studio keeps each file name and time, so the push
  renames the files on the server. An executor that renames files must also rename them on the
  Nextcloud server, or the push holds the old names.
- The sorter needs route and segment splits and the `TOURS/` folder. It copies folder sidecars
  into every piece.
- Combines need processing groups.
- Folders outside the survey roots, such as I360 and video, need a catalog-only path update.
  The step refuses them now, because the survey journal does not list them.
- The sorted scan cannot parse `UGCS/<route>/` paths. This limit was there before slice 3.
- A change of the qualification rules does not review a relocated capture again.

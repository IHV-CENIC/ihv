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

## Rules for the step and the executors

- A destination folder must not exist before the copy. Collection removes each piece from the
  journal. If a piece were a capture folder of its own, a map that reads it would lose its
  source record.
- The journal must show the capture as settled: qualified, held, or absent.
- No unfinished product may read the capture.
- A change of the qualification rules does not review a relocated capture again.

## Open for slice 3

- A split capture has one catalog source record with one `storage_uri`. We must choose how that
  record shows two folders.
- `_physical_id` and `_register_sources` must compare catalog URIs through the ledger. A new
  source record must get the current URI.
- A new map keeps the first-seen prefix in `source_inputs[].set_prefix`. Its catalog record
  must show the current folders.

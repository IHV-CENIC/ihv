# Deferred M3M move reconciliation

The September 17 approval and September 18 deferred queue are historical. The later
[`m3m-applied-20260918.zip`](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/m3m-applied-20260918.zip)
contains an applied queue that supersedes them. The archive SHA-256 is
`65b5f93dd8d2a8976785b510d2b757104a6d05a9810d75ed632433a2d5b7f95f`, matching its
[S3 verification record](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/m3m-applied-20260918-verification.json).
Its final approval digest is
`06ec76ddf8f9c076ee3f7dc305c46c07ba930b5aa94fc351215ab17282d7e3f2`. The cloud completion
reports 35 applied assignments, 46,385 files, and 711,838,501,493 bytes. It records destination
tag readback before source deletion. The publication report records a guarded S3 and WebDAV
readback. These are the retained execution receipts, not a new move approval.

A September 27 live S3 listing compared every final-approval destination key and size.
Thirty-two set prefixes contain exactly their planned objects and have no current source
objects. Two more sets have all their 15 planned objects at their destinations; each old source
prefix retains one excluded 1 GiB Nextcloud upload fragment. Those fragments match the held
keys, sizes, and ETags in the original queue and are not complete videos.

The remaining July 3 `DJI_202607031255_005` mission was moved, then reviewed at file level. Its
15 video and mission-log objects remain under F (14,688,126,195 bytes). The one five-image
family and its MRK observation are now under I (six files, 51,097,730 bytes), with no current
object at the old unsorted prefix. See [the source-link audit](ORTHO_SOURCE_LINKS.md) for the
guarded split and catalog readback. Thus the current planned destinations contain 46,379
objects and 711,787,403,763 bytes; adding the six I objects reconciles all 46,385 approved
files and 711,838,501,493 bytes. The only current objects under the 35 old source prefixes are
the two held fragments. This live listing checks names and sizes; the September 18 execution
receipt is the copy-verification evidence. No repeat move or cleanup is due for this queue.

The scheduled intake still needs to regenerate individual and same-day union coverage for
future batches under the current 85% policy. The September 18 applied status tags remain a
historical decision under that run's 90% threshold; do not rewrite them as a new measurement.
The March 25 missing-video holds and May 29 Cb frame-extraction hold remain separate.

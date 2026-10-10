# Task records

These files preserve task plans, investigations, trials, and execution evidence. They are not
current setup guides. Their dates, limitations, and open gates remain part of each record. Use
the owner's maintained guide for supported behavior and the owner's TODO for task status.

Existing records retain their filenames. Start new notes under `tmp/tasks/<owner>/<task>/`. See
the [document lifecycle](../README.md#task-documents).

## Documentation maintenance

- [October 9 documentation cleanup](documentation-cleanup-2026-10-09.md)
- [October 10 evidence cleanup](documentation-evidence-cleanup-2026-10-10/README.md)

## Retained evidence

Keep reviewed task data in the task's `evidence/` directory. These files retain their captured
bytes. The
[relocation manifest](documentation-evidence-cleanup-2026-10-10/evidence/relocations.json) maps
original paths and hashes to current paths.

- [Sensor reconciliation](sensors/chirpstack/evidence/)
- [ThingsBoard rollout and dashboard checks](sensors/thingsboard/evidence/)
- [PurpleAir checks](sensors/purpleair/evidence/)
- [Gateway research collection](sensors/dragino-gateway/collection-2026-09-18.md)
- [Security audits](security/evidence/)
- [Monitoring incident evidence](k8s/monitoring/evidence/)
- [Storage checksum audit](storage/evidence/checksum-audit-2026-09-27-evidence.json)
- [Storage verification](storage/recovery/evidence/task-status-verification-2026-10-09.json)
- [Vision acceptance](yolo/evidence/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.json)

## Map

Maintained guide: [project documentation](../../map/README.md).

- [August 11 Big 4 product overlap](map/AUG11_DUPLICATE_PRODUCT_REVIEW.md)
- [August 4 nested capture gallery refresh](map/AUG4_NESTED_GALLERY_REFRESH.md)
- [June 26 B North coverage check](map/BNORTH_COVERAGE_PROVENANCE.md)
- [June 26 B North input families](map/BNORTH_INPUT_FAMILIES.md)
- [July 24 B-North ODM recovery](map/BNORTH_ODM_RECOVERY.md)
- [Cd and H5 `images/` source cleanup](map/CD_H5_IMAGES_RECONCILIATION.md)
- [Combined mission raster coverage audit](map/COMBINED_MISSION_RASTER_AUDIT.md)
- [Dagster Manifest Reconciliation, September 23, 2026](map/DAGSTER_MANIFEST_RECONCILIATION.md)
- [Dagster run-pod health CronJob rollout](map/DAGSTER_RUN_POD_HEALTH_ROLLOUT.md)
- [Dagster startup stall on the Fullerton node](map/DAGSTER_STARTUP_STALL.md)
- [December 16 H4 COG recovery check](map/DEC16_H4_COG_RECONCILIATION.md)
- [Deferred M3M move reconciliation](map/DEFERRED_M3M_MOVE_RECONCILIATION.md)
- [Frontend image pull recheck](map/FRONTEND_IMAGE_PULL_RECHECK.md)
- [January 17 Cd Companion Orientation Review](map/JAN17_COMPANION_ORIENTATION.md)
- [January 7 and December 13 Source Audit](map/JAN7_DEC13_SOURCE_AUDIT.md)
- [July 24 F ODM recovery](map/JULY24_F_RECOVERY.md)
- [July 27 Big-route geometry review](map/JULY27_COMBINED_GEOMETRY_REVIEW.md)
- [July 27 H4 flight-settings review](map/JULY27_H4_FLIGHT_SETTINGS.md)
- [July 3 P ODM geometry hold](map/JULY3_P_RECOVERY.md)
- [June 17 Big 2 Relative Registration](map/JUNE17_BIG2_COMPARISON.md)
- [M3M processing-hold source paths](map/M3M_PROCESSING_HOLD_SOURCE_AUDIT.md)
- [March 25 F RGB orthomosaic review](map/MARCH25_F_ORIENTATION_REVIEW.md)
- [March 25 video counterpart recovery audit](map/MARCH25_VIDEO_RECOVERY_AUDIT.md)
- [March 3 G+N raster coverage hold](map/MARCH3_GN_NATIVE_COVERAGE_HOLD.md)
- [May 25 Big 3 video-frame export audit](map/MAY25_BIG3_FRAME_EXPORT_AUDIT.md)
- [May 29 Cb video follow-up](map/MAY29_CB_VIDEO_FOLLOWUP.md)
- [May 29 secondary H4 video review](map/MAY29_H4_VIDEO_REVIEW.md)
- [Same-day M3M mission-continuation review](map/MISSION_CONTINUATION_REVIEW.md)
- [June multispectral band alignment screen](map/ODM_BAND_ALIGNMENT_REVIEW.md)
- [ODM COG boundary coverage screen](map/ODM_COG_COVERAGE_GATE.md)
- [ODM delay review](map/ODM_DELAY_REVIEW.md)
- [ODM position evidence audit](map/ODM_RTK_GCP_AUDIT.md)
- [ODM shot completeness screen](map/ODM_SHOT_COMPLETENESS_GATE.md)
- [Orientation screen for failed and active ODM sources](map/ORIENTATION_SOURCE_AUDIT.md)
- [Historical orthomosaic source links](map/ORTHO_SOURCE_LINKS.md)
- [Reviewed scan coverage](map/RETURN_FLIGHT_COVERAGE.md)
- [September acceptance live raster screen](map/SEPTEMBER_ACCEPTANCE_LIVE_SCREEN.md)
- [Sorted set audit, September 25, 2026](map/SORTED_SET_CONTAMINATION_AUDIT_2026-09-25.md)
- [Sorted set scan rollout, September 25, 2026](map/SORTED_SET_DETECTOR_ROLLOUT.md)

## Storage

Maintained guide: [project documentation](../../storage/README.md).

- [First scheduled checksum audit](storage/CHECKSUM_AUDIT_20260927.md)
- [Dagster service startup isolation](storage/dagster-startup-isolation.md)
- [West Influx full-backup restore drill: September 28, 2026](storage/influx-full-backup-restore-2026-09-28.md)
- [IHV Storage Cutover Runbook - local → S3 → CephFS](storage/local-s3-cephfs-cutover-runbook.md)
- [Migration Plan: local → S3 → CephFS (completed cutover)](storage/local-s3-cephfs-migration-plan.md)
- [Controlled Map production cutover](storage/map-postgis-controlled-cutover.md)
- [West-primary operational status](storage/operational-status-2026-09-15.md)
- [October 8 CephFS WebDAV mount recovery](storage/recovery/cephfs-webdav-recovery-2026-10-08.md)
- [Isolated ChirpStack application recovery from East backups](storage/recovery/chirpstack-application-recovery-2026-09-29.md)
- [Direct-ODM approval and catalog reconciliation](storage/recovery/odm-catalog-reconciliation-2026-10-07.md)
- [Regional S3 client outage test](storage/recovery/regional-s3-read-drill-2026-10-09.md)
- [October 9 task status verification](storage/recovery/task-status-verification-2026-10-09.md)
- [Regional recovery inventory](storage/regional-workload-inventory.md)
- [Isolated ThingsBoard database recovery qualification](storage/thingsboard-isolated-recovery-2026-10-07.md)
- [West preference for remaining normal jobs](storage/west-compute-preference-2026-10-01.md)
- [West primary file migration](storage/west-primary-file-migration.md)

## Sensor integrations

Maintained guide: [project documentation](../../sensors/dashboard/README.md).

- [ThingsBoard credential and transport review](sensors/chirpstack/credential-transport-review-2026-09-09.md)
- [DLOS8N and DLOS8NR firmware and hardware research](sensors/chirpstack/dlos8n-dlos8nr-hardware-research-2026-09-18.md)
- [Packet processing defects, September 9, 2026](sensors/chirpstack/packet-processing-defects-2026-09-09.md)
- [Sensor packet loss, September 9, 2026](sensors/chirpstack/sensor-rf-summary-2026-09-09.md)

## Vision

Maintained guide: [project documentation](../../yolo/README.md).

- [CropMind meeting briefing - October 9, 2026](yolo/CROPMIND_MEETING_2026-10-09.md)
- [CropMind methodology and SOP evidence - October 9, 2026](yolo/CROPMIND_METHODOLOGY_2026-10-09.md)
- [SAM3 label text prompts: October 9 deployment](yolo/SAM3_TEXT_PROMPT_ACCEPTANCE_2026-10-09.md)

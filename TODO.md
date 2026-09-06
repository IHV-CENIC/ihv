# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Notes

- Make Dragino replay timestamp-safe for the seven already-configured nodes. Update the SDI-12
  and SE01 FPort 3 codecs to preserve embedded observation timestamps and canonical measurement
  keys. Add idempotent reconciliation into both ThingsBoard and InfluxDB, with duplicate and
  conflict rejection. Do not issue 0x31 history requests until this is complete; the current
  risk is recording recovered observations as new data. See
  [CHIRPSTACK.md (line 482)](/Users/josephording/Downloads/ihv/CHIRPSTACK.md:482).

- Upgrade SDI-12-LS-US915-1, -2, and -3 from firmware 1.2.0 to at least 1.3.0. Use the genuine
  Dragino LA66 US915 adapter with OTA_DONGLE V1.1 and OTA_Tool, upgrading one device at a time
  with configuration backup and rollback readiness.

- Configure those three upgraded SDI nodes. Enable synchronized datalog, status reporting, and
  PNACKMD=1; verify device ACKs, status packets, confirmed uplinks, empty queues, and a recent
  locally stored record.

- `EM300-DI` is a device outside the IHV project scope. Retain its existing audit evidence and
  tooling until it is retired, but do not schedule further source reconciliation or recovery
  work. Remove the device and its remaining integration and inventory entries in a future
  legacy-device retirement.

- Resolve the four SE0X-LS devices. Their deployed 1.0.0 firmware has no documented history
  protocol. Obtain a vendor-supported firmware/protocol and validate it. Undocumented Dragino
  commands should not be tried on the live fleet.

- Resolve the two SenseCAP S2103 devices. The S2107 offline 0x7f protocol does not apply to
  S2103. Obtain an explicit supported firmware/storage contract from Seeed or replace both
  devices with models offering persistent offline buffering.

- Decide the RAK seismic prototype’s status. If it remains part of the fleet, make it join
  successfully and implement a persistent firmware ring buffer containing original timestamps,
  sequence IDs, payloads, bounded replay, and acknowledgement-based deletion. Otherwise remove
  it from the production inventory.

- Add gateway-level protection for devices that cannot buffer. Commission a second,
  independently powered and connected gateway with overlapping RF coverage.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

## Pending Tasks

- [x] Decompose `record_delivery` in `scripts/k8s_failure_alert_audit.py`. It drops to 24 code
      lines at two levels, with the new `_send_audit_record` owning one attempt and its
      accepted status. No first-party function above thirty code lines now runs deeper than
      three levels. Outcomes, attempts, and sleeps stay identical on 21 response sequences.

- [x] Decompose `apply_publish_report` in `map/ingestion/publish_service.py`. The body drops
      from 46 code lines to 25, and the new `_retain_catalog_only` and `_publish_selected` own
      the two modes. Reports and store calls stay identical on 96 combinations.

- [x] Decompose `assign_folder_media_set` in `scripts/ihv_sorter/gps_assignment_sets.py`. It
      drops from 58 code lines to 27, and the sidecar and metadata-only paths now end the
      function separately. The new `_sampled_metadata_assignments` and `_improves_sidecar` own
      the sampled read and the replacement rule. Assignments, file reads, and the progress
      sequence stay identical on 96 combinations.

- [x] Decompose `apply_numeric_history` in `dashboard/influxdb/dragino_numeric_mutation.py`. It
      drops from 59 code lines to 34. The new `_delete_measurements` and `_delete_from_replica`
      own the destructive loop and its acceptance guard. Results and request order stay
      identical on 32 generated applies.

- [x] Decompose `parse_topic_descriptions` in
      `dashboard/thingsboard/kafka_topic_durability_plan.py`. It drops from 71 code lines
      to 11. The new `_scanned_descriptions`, `_require_matching_inventories`, and
      `_topic_state` own the scan, the cross-check, and the projection. Records are unchanged
      on 35 generated descriptions.

- [x] Bring `audit_sensor_store_parity` onto the shared ThingsBoard source index.
      `ThingsBoardSourceIndex` now has both a reporting `find` and a requiring `match`, so an
      audit and a reconciler share one owner. The boundary test now covers the audit too.

- [x] Decompose `read_thingsboard_payload_values` in
      `dashboard/chirpstack/sensor_store_payload_reads.py`. It drops from 76 code lines to 17.
      The statement is now `_CANONICAL_VALUE_STATEMENT`, and the new
      `_selected_payload_key_ids` and `_collected_payload_values` own the surrounding reads.
      The query text is unchanged apart from indentation, at 185 tokens on both sides.

- [x] Decompose `main` in `mcp/src/ihv/chunk_pages.py`. It drops from 77 code lines to 19. The
      new `_parse_args`, `_pages_by_source`, and `_document_chunks` own the three jobs, and
      they record why a document is grouped and sorted before chunking. Output records and the
      printed counts are unchanged on eight generated page sets.

- [x] Extract the Job branch of `status_details` in `scripts/dev/audit_cluster_summary.py`. The
      new `_job_details` names the rule. No first-party function now runs deeper than three
      levels of nesting. Details text is unchanged on 192 generated resources.

- [x] Decompose `_request_transcript` in `map/field_capture/worker.py`. It drops from 42 code
      lines at four levels of nesting to 16 at two. The new `_transcript_or_retry_reason` names
      what each status class means, and `_post_media` owns the request. Outcomes and request
      counts are unchanged on all 81 two-step response sequences.

- [x] Share the season backfill command-line options. The repository's own audit reported the
      two `_parse_args` functions at 0.878 similarity, a regression this maintenance pass
      introduced. `dashboard.thingsboard.gdd_cli_dates` now owns `add_credentials_argument`,
      `add_season_window_arguments`, and `validate_season_window`. Both commands print the same
      usage as before. Added three tests for the shared guard and the boundary. The audit now
      reports one similarity candidate, which predates this pass.

- [x] Close the last forty-one production docstring gaps, across seventeen modules in
      `dashboard`, `scripts`, `map/field_capture`, `storage`, and `GIS`. No first-party
      definition outside the test suite is now undocumented. The diff adds only documentation
      lines.

- [x] Document the `yolo` and `sage` modules. All thirty-four missing docstrings now exist,
      which closes every gap in both. They record why the model shims load lazily, why the
      YOLO26 shim refuses a checkpoint without provenance, and why the Sage forwarder keeps a
      durable session with manual acknowledgements. The diff adds only documentation lines.

- [x] Decompose `upsert_embedded_chunks` and `refresh_bm25_index` in `mcp/src/ihv`. The first
      drops from 58 lines at four levels of nesting to 20 at two, with `_prepare_collection`
      and `_batch_points` owning the lazy setup and the batch. The second drops from 52 lines
      at four levels to 20 at one, with `_scrolled_docs` owning the paged scroll.

- [x] Document the `map/ingestion` modules. All thirty-six missing docstrings now exist, which
      closes every gap in the package. The spatial helpers record their trimming and best-fit
      rules, and the lineage helpers record what separates an intentional split from a true
      duplicate. The diff adds only documentation lines. Mypy is unchanged.

- [x] Document the remaining `dashboard/chirpstack` modules. All twenty-seven missing
      docstrings now exist, which closes every gap in the package. They name the sentinel each
      telemetry sanitizer removes, and the safety reason behind each reconciliation-job
      setting. Only documentation lines changed, apart from five protocol stubs whose `...`
      body became a docstring. Mypy still reports its 58 earlier errors.

- [x] Decompose `_apply_postgres_payload_repairs` in
      `dashboard/chirpstack/reconcile_thingsboard_payload_fields.py`. It drops from 59 lines at
      four levels of nesting to 27 at three. The statement is now `_REPAIR_STATEMENT`, and the
      new `_apply_repair_batch` owns one batch and its short-result guard. `_validated_scalar`
      and `_plan_selected_repairs` gained docstrings. The query text is unchanged apart from
      indentation.

- [x] Document the `dashboard/chirpstack/local_archive` package. All thirty-one missing
      docstrings now exist, across eleven modules. They record the reasons behind the safety
      choices, such as the withheld MQTT acknowledgement and the restarted stability clock. The
      diff adds only documentation lines. Mypy still reports its six earlier errors.

- [x] Document the `map/sensor_ingestion` package. All thirty-three missing docstrings now
      exist. They cover `api.py`, `contracts.py`, `influx_history.py`, `backfill_reports.py`,
      `event_records.py`, and `repository.py`. The diff adds only documentation lines. Mypy
      still reports its six earlier errors and no new ones.

- [x] Decompose `main` and `_readback_mismatches` in
      `dashboard/thingsboard/backfill_ksts_daily_summary_gaps.py`. The command drops from 91
      lines at three levels of nesting to 32 at one. The readback check drops from 47 lines at
      four levels to 40 at two, with `_value_matches` naming the comparison rule. Added
      `tests/test_ksts_daily_summary_gap_command.py` with seven tests, where the module had
      none. Mismatch lists are unchanged on 258 generated readbacks.

- [x] Decompose `synchronize` in `dashboard/chirpstack/sync_postgres_http_integration.py`. It
      drops from 92 lines at three levels of nesting to 40 at one. The new
      `_apply_integrations` owns the mutation, verification, and rollback. The two duplicated
      kind projections became `_integration_kinds` and `_non_http_kinds`. Results and mutation
      calls are unchanged across 65 combinations.

- [x] Decompose `prepare_profiles` in `dashboard/chirpstack/sync_dragino_codec_safety.py`. It
      drops from 101 lines at three levels of nesting to 33 at one. The new `_plan_profile`,
      `_write_original_snapshot`, and `_apply_hardened_profiles` own the three phases. The
      `_sha256` helper gained a docstring. Added five tests for the guards that had none.

- [x] Decompose `backfill_window` in `map/sensor_ingestion/backfill_windows.py`. It drops from
      106 lines at three levels of nesting to 46 at two. The new `_existing_window`,
      `_read_verified_window`, and `_persist_verified_window` own the three steps. The reuse
      proof is now a `reusable_count` field, which removed the unreachable
      `source_count is     None` guard. Outcomes and repository calls are unchanged across all
      324 combinations.

- [x] Decompose `main` in `dashboard/thingsboard/backfill_block_gdd.py`. It drops from 108
      lines at three levels of nesting to 62 at one. The failure triad appeared four times and
      is now the single `_fail`. The new `_parse_args`, `_write_plan_records`, and
      `_verify_written_plan` own the other three jobs. Added `tests/test_block_gdd_command.py`
      with six tests, where none reached the command before.

- [x] Decompose `execute_fleet_backfill` in `dashboard/influxdb/fleet_backfill_execution.py`.
      It drops from 112 lines at three levels of nesting to 62 at one. The new `_plan_backfill`
      holds every read needing the open connection. The new `_selected_targets` and
      `_apply_planned_points` own device selection and the verified write. The existing
      boundary test still keeps this module off `fleet_backfill_packets`.

- [x] Decompose `audit_nextcloud_temp_files` in
      `dashboard/chirpstack/local_archive/nextcloud_temp_audit.py`. It drops from 119 lines at
      three levels of nesting to 48 at one. Seven loose accumulators became one
      `_TempFileScan`. The new `_scan_temporary_files`, `_temporary_files`, and
      `_candidate_record` own the walk, the chunk discovery, and the record. Output is
      unchanged on 404 generated trees.

- [x] Decompose `classify_sensor_store_payload_mismatches` in
      `dashboard/chirpstack/classify_sensor_store_payload_mismatches.py`. It drops from 132
      lines at three levels of nesting to 40 at two. The new `_reported_mismatches`,
      `_classify_device`, `_matched_frames`, and `_classification_report` own the four jobs.
      The helper `_mismatch_keys` gained a docstring. Added six orchestrator tests, where none
      reached it before. Output is unchanged on 1,500 generated runs.

- [x] Share the ThingsBoard source lookup across the sensor-store reconcilers. The new
      `dashboard.chirpstack.sensor_store_sources` owns `ThingsBoardSourceIndex` and
      `frame_counter_key_id`. Five reconcilers adopted it and lost 86 lines between them. The
      query text and both failure messages stay the same. Six tests cover the new owner. One
      test checks that no reconciler still builds a private index.

- [x] Decompose `reconcile_postgres_payload_fields` in
      `dashboard/chirpstack/reconcile_postgres_payload_fields.py`. It drops from 150 lines at
      three levels of nesting to 68 at two. The new `_ThingsBoardSources` replaces the loose
      device indexes. Planning splits into `_plan_device` and `_key_records`. The retrying
      write phase is now `_write_planned_records`. The orchestrator had no tests, so
      `tests/test_reconcile_postgres_payload_orchestration.py` adds nine. One test pins that
      the code checks each device entry as it reaches that entry.

- [x] Decompose `load_s3_embedded_gps_metadata_batch` in `map/ingestion/embedded_gps_s3.py`. It
      drops from 59 lines at four levels of nesting to 24 at three. The new
      `_staged_header_ranges` and `_staged_full_objects` own the two download passes, and
      `_extract_batch` replaces two copies of the extract step. The empty-metadata literal
      appeared six times and is now `_empty_gps_metadata`. Results and download order are
      unchanged on 1,500 generated batches.

- [x] Decompose `extract_kmz_placemarks` in `scripts/ihv_sorter/kmz_source.py`. It drops from
      63 lines at four levels of nesting to 20 at two. The new `_placemark_name_and_size`,
      `_unique_file_stem`, and `_write_placemark_kml` own the three steps, and the polygon
      minimum is now `MINIMUM_POLYGON_POINTS`. Added `tests/test_sorter_kmz_source.py` with six
      direct tests. Output is unchanged on 2,625 generated archives.

- [x] Decompose `_relation_rows` in `map/ingestion/sorted_media_set_relations.py`. It drops
      from 76 lines at four levels of nesting to 28 at two. The new `_combination_rows` and
      `_duplicate_row` own the two row kinds. The repeated mapping filter and path projection
      became `_mappings` and `_sorted_paths`. Every function in the module now has a docstring,
      where five private helpers had none. Output is unchanged on 3,003 generated reports.

- [x] Decompose `_write_target_part` and `assemble_numeric_artifact` in
      `dashboard/influxdb/dragino_numeric_artifact.py`. The first drops from 71 lines at four
      levels of nesting to 54 at three. The new `_timestamp_packets` owns the row grouping, and
      the duplicate flush call is gone. The second drops from 64 lines at four levels to 53 at
      two. Now `_write_parts` owns the concurrent workers, and `_join_parts` owns the ordered
      concatenation. A `_ByteSink` protocol replaces the wrong `BinaryIO` annotation. That
      removes the module's only Mypy error.

- [x] Decompose `acquire_operation_lock` in `storage/scripts/s3_operation_lock.py`. It drops
      from 84 lines at four levels of nesting to 61 at one. `_wait_for_turn` owns the polling
      loop and the settle rule, `_live_candidates` owns expiry pruning and queue ordering, and
      `_new_lease`, `_leads_queue`, and `_queue_timeout` name the remaining steps. The ten
      existing lock tests pass unchanged.

- [x] Decompose `apply_feature_to_device` in
      `dashboard/chirpstack/milesight_reliability_rollout.py`. It drops from 89 lines at four
      levels of nesting to 57 at one. `_CaptureState` replaces the three flags and the
      partly-built report, `_capture_receipt` owns the stream lifetime and the deadline
      boundary, and `_record_event` owns the per-event rules. A new `DeviceEventStream`
      protocol in `dashboard.chirpstack.client` replaces the `object` return that forced seven
      `type: ignore` comments across four modules. Mypy drops from 25 errors to 9 across the
      five affected modules. Added four direct tests, each checking stream cancellation.

- [x] Decompose `main` in `dashboard/influxdb/replay_primary_device_window.py`. It drops from
      89 lines at four levels of nesting to 13 at one. `_ReplaySettings` replaces eight
      threaded values, `_parse_args` and `_replay_settings` split parsing from validation,
      `_day_windows` names the read bucketing, `_LineBatch` owns the flush rule, and
      `_counts_by_prefix` replaces two copies of the report projection. A dry run no longer
      buffers lines it will never write, and still renders every row. Added five direct tests.

- [x] Share the InfluxDB bucket-write endpoint and its accepted-status policy.
      `dashboard.influxdb.write_transport` now owns `bucket_write_endpoint` and
      `write_bucket_lines`. The numeric-history mutation, fleet backfill, and primary-device
      replay use the writer. The PurpleAir collector uses only the endpoint, because it accepts
      every status below 400. The ATMOS-41 backfill and the token probe keep their own calls,
      because they write to a ChirpStack integration endpoint. Two rejection messages gained
      the word `HTTP`. Added direct tests for the URL shape, the accepted status, and the
      truncated rejection body.

- [x] Decompose `analyze_python_files` in `scripts/dev/python_maintainability.py`. It drops
      from 107 lines at four levels of nesting to 41 at none. `_parse_modules`,
      `_duplicate_groups`, `_similar_pairs` with `_similarity_score`, and `_module_metrics`
      with `_importers_by_module` and `_imported_module_names` each own one analysis. Verified
      by running the audit over the whole repository. Every finding about the other 3,840
      functions is byte-identical, and the only changes are the analyzer measuring itself.

- [x] Decompose `rewrite_kmz_doc` in `GIS/kmz/kmz_io.py`. It drops from 53 lines at five levels
      of nesting to 39 at two. `_stage_rewritten_archive` owns staging and failure cleanup, and
      `_copy_archive_entries` owns the per-entry copy. Removed the unreachable
      `temp_path is None` guard and its `RuntimeError`. Added four direct tests for a missing
      document, an in-place rewrite, a copy with no predicate, and a failed write.

- [x] Decompose `match_frame_identities` in
      `dashboard/chirpstack/sensor_store_frame_identity.py`. It drops from 55 lines at five
      levels of nesting to 50 at two. `_nearest_unused_candidate` owns the outward walk,
      `_ring` owns the two-sided step, and `_candidates_by_counter` owns the grouped lists. A
      `_Candidate` named tuple replaces tuples read by position. Added four direct tests for
      tie-breaking, claimed-frame skip, the inclusive tolerance boundary, and leftover order.
      Output is unchanged on 6,324 generated cases.

- [x] Decompose `classify_matched_payload_values` in
      `dashboard/chirpstack/sensor_store_payload_classification.py`. It drops from 132 lines at
      five levels of nesting to 54 lines at none. No helper is deeper than two levels. The six
      loose counters became one `_MatchedFrameTally`. `_frame_outcome` names the per-pair
      comparison. `_has_scalar` states the non-scalar rule once. `_classifications` and
      `_repair_decision` own the two report policies. Added five direct tests for branches with
      no earlier coverage. Output is unchanged on 4,081 generated cases.

- [x] Split `tests/test_send_k8s_failure_alert.py` into per-owner test files. All 20 tests
      moved into `test_send_k8s_failure_alert_transitions.py` (296 lines), `_contracts.py`
      (139), `_packaging.py` (92), and `_command.py` (308), with the audited SMTP environment
      now owned by `tests/k8s_failure_alert_test_support.py`. One deliberate edit: the private
      `_set_required_smtp_env` helper became the public `set_required_smtp_env`, with a typed
      `monkeypatch` parameter and a documented contract.

- [x] Share temporary S3 download cleanup across media staging and both GPS discovery paths.
      Release completed downloads when sidecar staging fails, with direct failure-path tests.

- [x] Share the monitor delivery-delegation test across the archive watchdog and external
      cluster monitor. Keep explicit cases for each monitor's identity, diagnostics, and sender
      return code. Check that each command calls the sender exactly once.

- [x] Decompose `reconcile_thingsboard_only_frames`. Now 107 lines at two levels of nesting
      with six keyword parameters: `reported_frame_identities` and `recovered_packets` name the
      two drift guards and have direct tests, `_device_frame_rows` owns the day-bucketed
      telemetry read, `_write_device` owns the Influx/Postgres writes, and `InfluxWriteTarget`
      replaces five loose parameters. The duplicated telemetry-key query now calls
      `fleet_backfill_sources.telemetry_key_ids`.

- [x] Give the sensor-history backfill window loop its own owner. `map.sensor_ingestion`
      `backfill_windows` now owns the per-window reuse/read/verify/persist contract and the
      bounded Influx retry, and `backfill_influx.main` is 75 lines at three levels of nesting
      with `_parse_args`, `_validated_range`, and `_open_repository` split out. Added five
      direct tests for window reuse, metadata refresh, dry-run payload counting, source
      disagreement, and partial-write detection, none of which had coverage outside the old
      `main`.

- [x] Flatten `send_transition` in `scripts/send_k8s_failure_alert.py`. It is now 71 lines at
      two levels of nesting: `_delivery_skip_reason` owns the four non-delivering branches,
      `_message_context` projects one transition into the shared message context, and the new
      `scripts.k8s_failure_alert_delivery` owns the audited send ordering. Audit and SMTP calls
      stay module-qualified so the existing operational test seams keep working, and the new
      module is declared in `failure_logging_asset_paths.sh` and embedded in the generated
      ConfigMap.

- [x] Split `tests/test_sensor_ingestion.py` into per-owner test files. All 30 definitions
      moved into `test_sensor_ingestion_contracts.py` (93 lines), `_api.py` (222),
      `_repository.py` (330), `_influx.py` (305), and `_deployment.py` (133), with the shared
      uplink payload and bound settings owned by `tests/sensor_ingestion_support.py`. One
      deliberate edit: the redundant function-local `datetime` import in the watchdog heartbeat
      test moved to module scope.

- [x] Split `tests/test_chirpstack_local_archive.py` into per-module test files. All 25 tests
      moved unchanged into `test_chirpstack_local_archive_contracts.py` (192 lines), `_mqtt.py`
      (78), `_replay.py` (244), `_installation.py` (187), and `_cutover.py` (410), with the
      shared uplink event, replay item, and delivery row now owned by
      `tests/chirpstack_local_archive_support.py`.

- [x] more alerts this morning, investigate and fix; there is s3 slowdown that might be
      contributing to any issues

- [x] a number of prometheus alerts have come in since this afternoon; investigate and fix them

- [x] Remove the redundant decoded-container cast in `scripts/json_helpers.py`. The runtime
      shape check already narrows the return type. Both container types retain their existing
      identity and validation behavior.

- [ ] Establish a clean repository Mypy baseline: add or route optional pandas, InfluxDB
      client, and Matplotlib typing support for the dashboard analytics modules without blanket
      ignores. Next slice: resolve the five import errors in `sensor_notebook.py` and
      `sensor_notebook_sources.py`. Check them with `mypy --explicit-package-bases` so
      namespace modules have consistent names.

- [ ] we're using ConfigMaps to store runtime code, when the files should be in the container
      image; this is fine for dev/testing, but once the code is stable, we should bake it into
      the image and remove the ConfigMaps

- [ ] centralize the manifest of 'bad' cluster nodes; implement a periodic review of the list
      and remove nodes that have been fixed

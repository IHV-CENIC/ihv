# Changelog

## 2026-09-06

- Removed retired-module history from the remaining reference documents, applying the same rule
  as the `map/ARCHITECTURE.md` entry. Twenty statements across `map/README.md`,
  `mcp/README.md`, `splat/README.md`, `map/EXTRACTION.md`, `map/SORTING.md`, `GIS/README.md`,
  `storage/README.md`, and `dashboard/README.md` said that a module had been retired or was not
  a compatibility surface. Those that also carried a live rule keep it in the present tense,
  such as no GitHub image workflow may be added. No reference document now names a module a
  reader cannot find. `tests/README.md` keeps its mentions, because there the tests assert that
  each named module stays absent, so the sentence describes live coverage. Plans, runbooks,
  trackers, and `SECURITY.md` keep theirs too, because in those the retirement is the subject.

- Removed retired-module history from `map/ARCHITECTURE.md`. The document describes the current
  design, but 21 sentences recorded that a module had been retired or was not a compatibility
  surface. That belongs in this changelog, and the tests already enforce those absences
  directly, so the document was carrying the same fact a third time. Thirteen sentences went
  away and eight were rewritten in the present tense, because they also carried a live rule or
  a design reason: no direct two-way S3 agent runs, map ingestion owns no ScaleODM client, no
  macOS LaunchAgent or port-forward supervisor may run, and live-only spatial operations do not
  pretend the report-local backend supports them. The document is 20 lines shorter and every
  code reference in it now resolves.

- Routed every remaining inline `ThingsBoardSession` construction onto `probe_session()`.
  Eighteen seven-line literals across 13 test files became one call each, so the session class
  is now constructed in one place and a change to its fields lands in one file. The factory
  gained `token=None` for the three tests that wanted a headerless session, and a local
  `_session()` alias that forwarded to it with no arguments was inlined. Verified by evaluating
  each literal from the pre-adoption revision beside its replacement: every call builds an
  equal frozen session, and the same 82 tests pass.

- Removed a dangling row from the `tests/README.md` coverage table. It named
  `test_map_ingestion_s3_paths.py`, whose module and test went away when shared S3 URI handling
  was consolidated, so the row pointed a reader at a file that is not there. The table also now
  says that it indexes the principal suites rather than every file, because 316 of the 501 test
  files appear in it and a split family reads better from the notes below than from one row per
  part.

- Gave the last thinly documented shell scripts a usable header, and sharpened the `dashboard/`
  headers from the previous entry. Seven scripts over 40 lines carried three or fewer comment
  lines, and four carried none at all, including the 133-line map stack deploy that requires
  six pinned image digests. Each now records its purpose, usage, environment variables, side
  effects, and exit codes. No first-party shell script over 40 lines is left with three or
  fewer comments. The header prose scores 1.20 violations per 100 words against the 1.5 strict
  threshold, which suits operational procedures. No executable line changed across all 20
  scripts, proved by comparing both revisions with comments and blank lines removed, and every
  script passes `bash -n` and shellcheck.

- Gave all 13 `dashboard/` shell scripts the repository's structured header. Each carried a
  single-line purpose comment, so an operator could not tell which environment variables,
  arguments, or exit codes a deploy script uses without reading it. Each now records its
  purpose, how to run it, the variables it reads, what it changes, and what each non-zero exit
  means. The remote deploy scripts name their SSH and credential variables, and
  `stage_from_backup.sh` records that `--replace` belongs only to an approved refresh. Header
  coverage across first-party shell scripts rises from 67 to 80 of 139. No executable line
  changed, proved by comparing both revisions with comments and blank lines removed, and every
  script still passes `bash -n` and shellcheck.

- Documented the shared test fixtures. Eighty-two module-level helpers across 46 test files now
  state what they build or record: the fake cursors and connections, the report and payload
  builders, the manifest loaders, and the block polygon fixtures. The rule applied was that a
  helper earns a docstring when more than one test uses it, or when it runs to eight lines or
  more. Function-local stubs and trivial context-manager methods were left alone, because a
  docstring there would restate the name. Scored 0.47 violations per 100 words against the
  repository's 2.5 threshold. No logic changed in either pass, and the same 305 tests pass.
  `tmp/document_tests.py` now takes a per-file mapping, so the same helper name can be
  documented differently in each suite.

- Closed the last of the test docstring gap. Fifty-one test functions across 17 files gain a
  summary, which brings every one of the 2,652 top-level test functions in the repository's 529
  test files to full coverage. Production code was already fully documented, so a failing check
  anywhere now names the contract that broke. This pass scores 0.65 violations per 100 words
  against the repository's 2.5 threshold. No logic changed in any of the six passes: unparsing
  each touched file with docstrings stripped gives its pre-pass result. `tests/README.md`
  records the convention so new tests keep it.

- Documented the alert audit, upload watcher, and sensor contract tests. Thirty test functions
  across five suites now state which contract they protect: when an audit record is required
  before SMTP delivery, when the upload watcher refuses a truncated listing, which sentinel
  values the telemetry sanitizer drops, and which identity survives a replay. Scored 0.81
  violations per 100 words against the repository's 2.5 threshold. No logic changed, and the
  same 34 tests pass. 51 undocumented test functions remain across 17 files, none above five in
  one file.

- Documented the sensor pipeline tests. Twenty test functions across the Sage ChirpStack
  forwarder, the sensor ingestion repository, and the payload mismatch classifier now state
  which contract they protect, scored 1.24 violations per 100 words against the repository's
  2.5 threshold. No logic changed, and the same 35 tests pass. 81 undocumented test functions
  remain across 22 files, none above six in one file.

- Documented the cluster monitor tests. Twenty-one test functions across the external cluster
  monitor, the IHV CronJob alerting rules, and the in-cluster production operations guard now
  state which contract they protect, scored 1.15 violations per 100 words against the
  repository's 2.5 threshold. The docstring pass now runs from one reusable
  `tmp/document_tests.py` and a JSON mapping, which fails if an entry matches no undocumented
  test or if a rendered line exceeds the line limit. No logic changed, and the same 21 tests
  pass. 101 undocumented test functions remain across 25 files.

- Documented the ThingsBoard and Kafka operations tests. Twenty-eight test functions across the
  native Kubernetes manifest suite, the Kafka topic durability suite, and the payload field
  reconciliation suite now state which contract they protect, scored 0.91 violations per 100
  words against the repository's 2.5 threshold. No logic changed: unparsing each file with
  docstrings stripped gives the pre-pass result, and the same 39 tests pass. 122 undocumented
  test functions remain across 28 files.

- Documented the ChirpStack local-archive test family. Production code already carried a
  docstring on every definition, but 44 test functions across nine archive suites did not, so a
  failure did not say which contract broke. Every test in the family's 13 files now states what
  it protects, scored 0.88 violations per 100 words against the repository's 2.5 threshold. No
  logic changed: unparsing each file with docstrings stripped gives the same result as before
  the pass, and the same 75 tests pass. 150 undocumented test functions remain across 31 files
  in other subsystems.

- Split the 503-line `tests/test_em500_co2_live_audit.py` by the audit each test protects: the
  status readback probe with its resume path, the RF-loss window with the DR2 extension audit,
  and local history integrity with its matching and resume rules. The largest of the three is
  194 lines. The fake ChirpStack client stayed with the status suite, the only one that uses
  it, so this split added no support module. All 15 definitions moved unchanged, proved by
  comparing unparsed ASTs, with the same 14 tests collected before and after.

- Split and documented the 515-line `tests/test_chirpstack_archive_watchdog.py`. Its 17 tests
  covered three owners at once, so the Compose-stack checks, the host and upload checks, and
  the watchdog command with its heartbeat and LaunchAgent contract each got their own suite.
  The watchdog configuration and the static command runner moved to
  `tests/chirpstack_watchdog_test_support.py`. Nine tests carried no docstring, and every
  definition now has one. The heartbeat test also dropped a redundant `__import__("json")` in
  favor of the module-scope import. Verified by stripping docstrings from both sides and
  comparing unparsed ASTs, with the same 24 tests collected before and after, including the
  eight parametrized data-check cases.

- Split and documented the 623-line `tests/test_prometheus_alert_email_bridge.py`. Its 16 tests
  covered four owners at once, so the scoped Prometheus query and the deployed manifest each
  moved to their own suite and the bridge kept the transition, recovery, and outage coverage.
  The shared alert record became one documented `firing_alert()` fixture in
  `tests/prometheus_alert_test_support.py`. The suite had 23 undocumented definitions,
  including 13 of its 16 tests, and every definition now carries a docstring. Verified by
  stripping docstrings from both sides and comparing unparsed ASTs: all 19 top-level
  definitions keep identical logic, with 16 tests collected before and after.

- Split the 672-line `tests/test_json_helpers.py` along the line between what
  `scripts.json_helpers` does and who uses it. Decoding, file persistence, and report emission
  each became their own behavior suite. The 11 repository adoption manifests and their 13
  consumer tests moved to `tests/test_json_helper_adoption.py`, where one
  `repository_sources()` reader replaced the repository-root lookup and read loop that was
  written out 11 times, and `MAP_OBJECT_REPORT_READERS` gained full repository-relative paths
  so every manifest reads the same way. The behavior tests are byte-identical to the pre-split
  revision and every adoption assertion is unchanged, both proved by comparing unparsed ASTs.
  The same 36 tests are collected before and after.

- Split the 706-line `tests/test_dashboard_probe_thingsboard.py`, which became the largest
  first-party file after the InfluxDB split, into four per-owner suites covering REST transport
  and login, the dashboard-read client, inventory collection, and the command surface. The
  largest of them is 235 lines. The five identical `ThingsBoardSession` literals now call the
  new `probe_session()` factory in `tests/thingsboard_test_support.py`, which takes base URL,
  token, and auth mode as keyword arguments so the remaining 18 inline constructions can adopt
  it later. All 14 tests moved with no other change, proved by comparing unparsed ASTs against
  the pre-split revision. No first-party test file is above 700 lines now.

- Split the 724-line `tests/test_dashboard_probe_influxdb.py`, the largest first-party file in
  the repository, into five per-owner suites covering transport and auth, operator read-token
  rotation, Flux queries, bucket inventory, and variables. The largest of them is 196 lines.
  The canonical authenticated request context and the urllib response shape moved to
  `tests/dashboard_probe_influxdb_support.py`. All 23 definitions moved unchanged, proved by
  comparing unparsed ASTs against the pre-split revision, and the same 21 tests are collected
  before and after.

- Separated the audit acceptance rule from its retry policy. `record_delivery` was the last
  first-party function above thirty code lines at four levels of nesting. It drops to 24 code
  lines at two levels. The new `_send_audit_record` owns one attempt and its accepted status,
  and it records why the retry loop around it is safe. The record is idempotent, so a retry
  after an ambiguous failure cannot create a second delivery entry. No first-party function
  above thirty code lines now runs deeper than three levels. Outcomes, attempt counts, and
  sleep counts stay identical on 21 response sequences. The module is embedded in the
  failure-logging ConfigMap, so that manifest was regenerated.

- Separated the two modes in `apply_publish_report`. Its loop branched on the catalog-only flag
  every iteration, so both modes read as one body and the missing-record skip appeared twice.
  The body drops from 46 code lines to 25. The new `_retain_catalog_only` records that the
  dataset keeps its processing state, so the audit event is the only evidence the run
  considered it. The new `_publish_selected` records that a dataset the catalog no longer holds
  is skipped while every other transition failure propagates, which lets an orchestration layer
  stop the run. Reports and store calls stay identical on 96 combinations.

- Decomposed `assign_folder_media_set`. Its sampling loop did two different things depending on
  whether a sidecar was found, so neither path read on its own. It drops from 58 code lines to
  27, and the two paths now end the function separately. The new
  `_sampled_metadata_assignments` records why only a sample is read. Reading every file in a
  large folder set costs far more than the sample. The new `_improves_sidecar` names the
  replacement rule. A read that resolved a block, or that found any GPS points, beats the
  sidecar's interpolated value, and a read that found neither does not. Assignments, file
  reads, and the progress sequence stay identical on 96 combinations.

- Decomposed `apply_numeric_history`, the longest first-party function body left. It drops from
  59 code lines to 34. The new `_delete_measurements` records why both replicas are cleared
  before anything is written. A reload that stops part way must never leave a primary and a
  standby that disagree about which rows exist. It also records why the stop bound moves one
  millisecond past the window end, which is that the delete range excludes its end while the
  rebuilt window does not. The new `_delete_from_replica` records why it prints on both sides
  of the request. An operator watching a long destructive run can then tell a slow delete from
  a stalled one. Results and request order stay identical on 32 generated applies.

- Decomposed `parse_topic_descriptions`, the longest first-party function body left. It drops
  from 71 code lines to 11. The new `_scanned_descriptions` records why one pass collects both
  row kinds. They interleave, and a topic name joins them. The new
  `_require_matching_inventories` records why a mismatch is fatal. A partition row with no
  header, or a config inventory over a different topic set, means the two commands saw
  different state. Planning from that would read one topic's durability from another topic's
  numbers. The new `_topic_state` records that a separately captured config inventory outranks
  the described minimum ISR. A dynamic override does not always reach the describe output.
  Records stay identical on 35 generated descriptions.

- Brought `audit_sensor_store_parity` onto the shared ThingsBoard source index. The earlier
  consolidation found its callers by their shared failure message, and this audit reports a
  missing source instead of raising, so it kept a private index and its own `f_cnt` lookup.
  `ThingsBoardSourceIndex` now has both forms. Its `find` reports a miss, which an audit needs,
  because a device with no source is a finding rather than a reason to stop. Its `match` still
  requires one, which a reconciler needs, because it is about to read or write against that
  source. The audit loses 11 lines, and the boundary test now covers it, so the module cannot
  drift back to a private index.

- Decomposed `read_thingsboard_payload_values`, the longest first-party function body left. It
  drops from 76 code lines to 17. A forty-line canonical-encoding statement sat inside a cursor
  block, between the key lookup and the row collection. Neither the encoding rules nor the
  surrounding reads read well alone. The statement is now the `_CANONICAL_VALUE_STATEMENT`
  constant. The new `_selected_payload_key_ids` records why the dictionary comes first.
  ThingsBoard stores several raw key names under one canonical report key. The new
  `_collected_payload_values` records why it skips a null value. The statement returns null for
  a telemetry row that carries no value column at all. The query text matches apart from
  indentation, at 185 tokens on both sides, and the parameters stay equivalent.

- Decomposed `main` in the MCP chunk command, the longest first-party function body left. It
  drops from 77 code lines to 19. The new `_pages_by_source` records why a document is grouped
  before chunking, which is that chunks overlap across page boundaries. The new
  `_document_chunks` records why the pages are sorted first, which is that out-of-order pages
  would splice unrelated text through that same overlap. It also records that the first page
  supplies the document metadata, that a document with no recorded title falls back to one
  derived from its path, and that a source file that is gone reports no modification time
  rather than failing the run. The new `_parse_args` owns the options. Output records and the
  printed counts are unchanged on eight generated page sets.

- Extracted the Job branch of `status_details` in the cluster audit. It was the last
  first-party function at four levels of nesting, and only that one branch was deep. The new
  `_job_details` names the rule. A finished Job records its outcome as a condition, so the most
  recent true one is the answer. A Job still running has no true condition, so its pod counts
  describe it instead. A condition with no type is skipped, because it names no outcome. No
  first-party function now runs deeper than three levels. Details text is unchanged on 192
  generated resources, covering every kind, an unset condition list, a condition list that is
  not a list, a true condition with no type, and a false condition.

- Decomposed `_request_transcript`, the deepest first-party function left. It drops from 42
  code lines at four levels of nesting to 16 at two. The new `_transcript_or_retry_reason`
  names what the three status classes mean. A client error is the service refusing this
  recording, so the job fails immediately and never retries. A server error is usually a model
  still loading, so it becomes a retry reason. A success must still carry text, because a
  response without it cannot be stored. The new `_post_media` owns the request itself. Outcomes
  and request counts are unchanged on all 81 two-step response sequences, covering every status
  class, a body that is not JSON, a body with no text, a non-text transcript, and a transport
  failure.

- Shared the season backfill command-line options. The repository's own maintainability audit
  reported the two `_parse_args` functions in `backfill_block_gdd` and
  `backfill_ksts_daily_summary_gaps` at 0.878 similarity. Both were written earlier in this
  maintenance pass, so the audit caught a regression this pass introduced.
  `dashboard.thingsboard.gdd_cli_dates` now owns `add_credentials_argument`,
  `add_season_window_arguments`, and `validate_season_window`. The credential option stays
  separate from the season options, so a command can place its own source-file options between
  them and keep its help output in its own order. Both commands print the same usage as before.
  The shared guard records why it exists. A day still in progress would publish a partial
  curve, and an apply with no report destination would mutate telemetry with nothing recording
  the change. The audit now reports one similarity candidate, which predates this pass.

- Closed the last forty-one production docstring gaps, across seventeen modules in `dashboard`,
  `scripts`, `map/field_capture`, `storage`, and `GIS`. No first-party definition outside the
  test suite is now undocumented. The new text records the reasons the code does not state. An
  archive reading outside its physical range is a station fault rather than weather. The
  external cluster monitor turns a raised check into a failing result, because an unreachable
  cluster is exactly what it exists to alert on. An upload name is reduced to its final
  component so it cannot direct a write outside its prefix. The archive deadman retries a
  server error but reports a rejected token immediately. The speech service loads its model
  before it reports ready, which keeps a cold start out of request latency. Two of the
  documented helpers are embedded byte-for-byte in the failure-logging ConfigMap, so that
  manifest was regenerated. The diff adds only documentation lines.

- Documented the `yolo` and `sage` modules, which closes every docstring gap in both.
  Thirty-four definitions had no docstring. Both model shims now record why they load lazily.
  The container becomes ready without waiting for a model the first request may never need.
  Both also record why the readiness flag is checked twice. A second caller already waiting on
  the lock must not load the model again. The YOLO26 shim records why a checkpoint without
  provenance is refused. The deployment must be able to say which training run produced the
  weights it serves. The Sage forwarder records why its MQTT session is durable and its
  acknowledgements manual. An uplink it has not published yet is redelivered rather than lost.
  It also records why an invalid uplink is discarded rather than redelivered, which is that
  redelivering it would stall the queue forever.

- Decomposed the two deepest first-party functions left, both in `mcp/src/ihv`. The function
  `upsert_embedded_chunks` drops from 58 lines at four levels of nesting to 20 at two. The new
  `_prepare_collection` creates the collection lazily and records why. Only the first embedded
  batch reveals the vector size. It also clears the document's prior points in that same step.
  A re-index then replaces a document rather than adding a second copy. The new `_batch_points`
  owns one batch. The function `refresh_bm25_index` drops from 52 lines at four levels to 20 at
  one. The new `_scrolled_docs` owns the paged scroll. It requests only the three payload
  fields BM25 needs, and no vectors. A full refresh therefore skips embeddings it will not use.

- Documented the `map/ingestion` modules. That closes every docstring gap in the package.
  Thirty-six definitions had no docstring. The spatial helpers now record the rules a reader
  cannot infer. A flight starts and ends at the home point, so those points describe transit
  rather than surveyed ground. Consecutive captures sit metres apart, so a much larger step
  means the aircraft moved between areas. Only the ends of a track are trimmed, and only while
  more than one segment remains. A field block beats a route boundary at equal coverage,
  because a block is the unit the vineyard is managed by. The lineage helpers record what
  separates an intentional split from a true duplicate, which is a marker written beside the
  files. They also record why an inventory comparison excludes those markers, which is that the
  tooling writes them. The diff adds only documentation lines. Mypy is unchanged.

- Documented the rest of `dashboard/chirpstack`, which closes every docstring gap in the
  package. Twenty-seven definitions had no docstring, including the whole `_ProfileManager`
  protocol and every sensor-telemetry sanitizer. The sanitizer docs now name the sentinel each
  one removes and why it matters. A fixed 7.2 volt SDI-12 reading is a placeholder that reads
  downstream as a healthy battery, a 327.6 degree Dragino reading is a disconnected probe, and
  the TEROS-22 and EM500 faults arrive as in-range numbers. The job settings record their own
  safety reasons. A secret is preferred from a file because that is what a Kubernetes mount
  provides, a planning run connects read-only so a coding mistake cannot write during a
  preview, and the approved report digest is configured separately so a report replaced after
  review cannot drive a mutation. Only documentation lines changed, apart from five protocol
  stubs whose `...` body became a docstring, and Mypy is unchanged at 58 errors.

- Decomposed `_apply_postgres_payload_repairs`, the deepest first-party function left. It drops
  from 59 lines at four levels of nesting to 27 at three. A thirty-line statement sat inside
  two context managers and a batching loop, so neither the query nor the batching read on its
  own. The statement is now the `_REPAIR_STATEMENT` constant, and the new `_apply_repair_batch`
  owns one batch. It records why a short result is a failure. The statement skips a row whose
  object already carries the key, so it can never overwrite a decoded value, and a short result
  therefore means the source moved since the plan was made. The helpers `_validated_scalar` and
  `_plan_selected_repairs` gained the docstrings they lacked. The query text is unchanged apart
  from indentation, and the existing tests for the applier and its concurrency guard pass
  unchanged.

- Documented the `dashboard/chirpstack/local_archive` package. Thirty-one definitions across
  eleven modules had no docstring. The new text records the reasons behind the safety choices,
  which the code alone does not state. The MQTT message handler withholds the acknowledgement
  on failure, so the broker redelivers an uplink the archive never stored. The connect handler
  logs a refused connection rather than raising, because the client retries on its own. The
  watchdog treats an unreadable state file as no state, because it must keep checking. The
  restart check carries container IDs beside the counts, because a replaced container resets
  its count. The config editor works on text so operator comments survive. The stability clock
  restarts on an unusable or future timestamp, so a bad prior report cannot confirm an orphan
  early. The diff adds only documentation lines, and Mypy is unchanged at six errors.

- Documented the `map/sensor_ingestion` package. Thirty-three definitions across six modules
  had no docstring, including every FastAPI route handler. The route docs now state each
  route's status codes and why they exist. The preflight route answers because ChirpStack
  refuses to save an integration whose endpoint does not answer. The heartbeat read validates
  the stored payload again, so a heartbeat written before a contract change cannot report as
  healthy. The parsing helpers record the rules a reader cannot infer. A boolean is rejected in
  a numeric field because it means the producer sent the wrong field, a DevEUI is lowercased
  because the two stores disagree on case, and `_HistoricalUplink` exists because Influx
  returns one row per field. The diff adds only documentation lines, and Mypy is unchanged at
  its six pre-existing errors.

- Decomposed the KSTS daily-summary gap backfill, which held the longest and one of the deepest
  first-party functions left. `main` drops from 91 lines at three levels of nesting to 32 at
  one, and `_readback_mismatches` drops from 47 lines at four levels to 40 at two. The new
  `_value_matches` names the comparison rule. A provenance string must match exactly, and a
  temperature is compared as a float, because ThingsBoard returns a numeric reading as a
  string. The new `_parse_args`, `_known_ksts_dates`, `_gap_report`, and `_apply_gap_records`
  own the remaining four jobs. The module had no test of its own, so
  `tests/test_ksts_daily_summary_gap_command.py` adds seven. Mismatch lists are unchanged on
  258 generated readbacks compared against the pre-refactor implementation.

- Decomposed `synchronize` in the HTTP integration sync, the longest first-party function left.
  It drops from 92 lines at three levels of nesting to 40 at one. The new `_apply_integrations`
  owns the create-or-replace mutation, the verification, and the rollback. It records why every
  mutation is remembered before verification runs, which is so any failure can put each
  application back exactly as it was. The integration-kind projection was written twice and the
  non-HTTP projection twice more. Both are now single owners, and `_non_http_kinds` records why
  it exists. This command owns only the HTTP integration, so every other kind an application
  carries must survive the apply untouched. Results and mutation calls are unchanged across 65
  combinations of application set, apply mode, kind drift, verification failure, and preflight
  status.

- Decomposed `prepare_profiles`, the longest first-party function left. It drops from 101 lines
  at three levels of nesting to 33 at one. The new `_plan_profile` owns the per-profile
  preflight. It records why both guards exist. An unexpected device means the change would
  reach a device nobody approved, and a pending downlink means a device would receive a command
  built by the decoder being replaced. The new `_write_original_snapshot` records that the
  snapshot is the only copy of the replaced decoders that survives the process. The new
  `_apply_hardened_profiles` records why the updates run before the read-back proof, which is
  so a decoder that did not persist is caught while every update is still reversible. The
  `_sha256` helper gained a docstring. Five guards had no direct test, so five were added for
  an unexpected device, a pending downlink, a missing snapshot path, an existing snapshot, and
  a plan-only run.

- Decomposed `backfill_window`, the longest first-party function left. It drops from 106 lines
  at three levels of nesting to 46 at two. The new `_existing_window` owns the reuse decision.
  It records why an empty prior window needs no source count. Window writes are atomic, so an
  empty window proves nothing landed. The new `_read_verified_window` owns the read. It
  compares the read against the earlier count. A window that changed between the two queries
  must not reach storage at the wrong size. The new `_persist_verified_window` owns the write
  and its recount. The reuse proof is now a `reusable_count` field, not a separate flag. That
  change also removed the unreachable `source_count is None` guard. A sweep over all 324
  combinations gives the same outcomes and the same repository calls. The combinations cover
  source count, read size, stored counts, refresh mode, and dry run.

- Decomposed `main` in the block GDD backfill, the longest first-party function left. It drops
  from 108 lines at three levels of nesting to 62 at one. The triad that records a failure
  reason, persists the report, and raises appeared four times and is now the single `_fail`,
  which records why the order matters. The report is written before the error propagates, so an
  operator reading the report file learns the reason without recovering the command output. The
  new `_parse_args`, `_write_plan_records`, and `_verify_written_plan` own the remaining three
  jobs. No test reached the command before, so `tests/test_block_gdd_command.py` adds six for
  failure persistence, a plan-only failure with no report path, per-device write progress, a
  stopped write, an exact readback, and a bounded mismatch report.

- Decomposed `execute_fleet_backfill`, the longest first-party function left. It drops from 112
  lines at three levels of nesting to 62 at one, and now reads as plan, apply, report. The new
  `_plan_backfill` holds every read that needs the open ThingsBoard connection, and records why
  they are grouped, which is so the caller can close that connection before a long Influx
  write. The new `_selected_targets` records that an unknown device name fails rather than
  silently backfilling a smaller fleet. The new `_apply_planned_points` records why the
  post-write audit exists, which is so a partially accepted write can never be reported as a
  complete backfill. `ChirpStackTarget` is imported through `fleet_backfill_sources`, because
  the existing boundary test keeps this module off `fleet_backfill_packets`. The telemetry-key
  read keeps its original position before the two Influx reads.

- Decomposed `audit_nextcloud_temp_files`, the longest first-party function left. It drops from
  119 lines at three levels of nesting to 48 at one. Seven loose accumulators became one
  `_TempFileScan`. The new `_scan_temporary_files` records the two-stage orphan rule. A chunk
  must first pass the age threshold, and it must then stay the same size and modification time
  for the confirmation period, which keeps a slow but live transfer out of the report. The new
  `_temporary_files` yields the chunks, and `_candidate_record` builds one record and records
  that the stability clock restarts whenever the size or modification time changed. Output is
  unchanged on 404 generated trees compared against the pre-refactor implementation, including
  every argument-validation path.

- Decomposed `classify_sensor_store_payload_mismatches`, the longest first-party function left.
  It drops from 132 lines at three levels of nesting to 40 at two. It now reads as preflight,
  per-device classification, report. The new `_reported_mismatches` yields only the devices
  parity actually flagged. The new `_matched_frames` holds the drift guard and records why it
  exists. A classification explains a reported mismatch against the current rows, so a drifted
  frame means the report no longer describes the sources. The new `_classify_device` and
  `_classification_report` own the remaining two jobs. The helper `_mismatch_keys` gained the
  docstring it lacked. No test reached the orchestrator before, so six now cover the parity
  guard, a drifted device, an unmatched device selection, the report totals, a device with
  nothing to explain, and a malformed mismatch list. Output is unchanged on 1,500 generated
  runs compared against the pre-refactor implementation.

- Gave the ThingsBoard source lookup one owner. Five sensor-store reconcilers each built the
  same DevEUI and name indexes from `read_thingsboard_devices`, and each repeated the same
  `ThingsBoard source is missing for` failure. Four also repeated the `f_cnt` key-dictionary
  read and its failure. The new `dashboard.chirpstack.sensor_store_sources` holds both.
  `ThingsBoardSourceIndex.match` records why DevEUI is tried before the name, which is that a
  device can be renamed in ThingsBoard without its DevEUI attribute changing, and the name is
  the fallback for a device whose DevEUI was never recorded. `frame_counter_key_id` records
  that the frame reads join on the numeric key ID rather than the key name. The five callers
  lose 86 lines between them. The query text and both failure messages are unchanged, so no
  existing test fake needed a new query shape. Six tests cover the new owner, and one checks
  that no reconciler still builds a private index.

- Decomposed `reconcile_postgres_payload_fields`, the longest first-party function left. It
  drops from 150 lines at three levels of nesting to 68 at two, and now reads as preflight,
  per-device planning, report, write. `_ThingsBoardSources` replaces two loose device indexes
  and the frame-counter key, and its `match` records that DevEUI is tried first because a
  device can be renamed. `_plan_device` and `_key_records` own the two planning levels, and
  `_plan_device` records why two keys at one sink timestamp become one record.
  `_write_planned_records` owns the retrying write phase and records that the report is updated
  as batches land, so a stopped run still says what was written. The orchestrator had no direct
  coverage, and its six existing tests all cover helpers.
  `tests/test_reconcile_postgres_payload_orchestration.py` adds nine tests for the parity
  guard, both malformed-report rejections, the missing frame-counter key, a missing device
  source, timestamp merging, skipped non-scalar keys, a full apply, and a stopped write. One of
  those tests pins a contract the refactor nearly broke: device entries are checked as they are
  reached, so a device failure earlier in the report still surfaces before a malformed entry
  later in it.

- Decomposed the batched S3 embedded-GPS loader. `load_s3_embedded_gps_metadata_batch` drops
  from 59 lines at four levels of nesting to 24 at three. It was the deepest first-party
  function left, and its docstring now records the two-pass strategy. An image is tried from a
  header range first, and a video, a refused range request, and a header that carried no GPS
  all fall back to a full download. The new `_staged_header_ranges` and `_staged_full_objects`
  own the two download passes, and `_extract_batch` replaces the two copies of the extract and
  default-lookup step. The empty-metadata literal appeared six times in the module and is now
  the single `_empty_gps_metadata`. Results and download order are unchanged on 1,500 generated
  batches compared against the pre-refactor implementation.

- Decomposed the sorter KMZ placemark extractor. `extract_kmz_placemarks` drops from 63 lines
  at four levels of nesting to 20 at two. It was the deepest first-party function left. The new
  `_placemark_name_and_size` records why the largest coordinate list decides the geometry, and
  why tags are matched by suffix. The new `_unique_file_stem` records that sanitizing the name
  is what keeps a placemark from directing the write outside the output directory. The
  three-point polygon minimum is now the named `MINIMUM_POLYGON_POINTS`. One happy-path test
  covered the whole function, so `tests/test_sorter_kmz_source.py` adds six direct tests for
  first-name selection, a nameless placemark, sanitizing and numbering, the polygon minimum,
  repeated names, and an archive with nothing usable. Output is unchanged on 2,625 generated
  archives compared against the pre-refactor implementation, comparing the written KML bytes.

- Decomposed and documented the sorted-media set-relation rows. `_relation_rows` drops from 76
  lines at four levels of nesting to 28 at two. It was the deepest first-party function left,
  and one walk emitted two unrelated row kinds. The new `_combination_rows` yields the lineage
  markers a combination still needs, and records that more than one candidate can plan the same
  marker, which is why the identity set is shared across the whole report. The new
  `_duplicate_row` builds a set's duplicate-tracking row. Two patterns that repeated inside the
  walk now have one owner each: `_mappings` skips report entries that are not mappings, and
  `_sorted_paths` projects an optional path list. Every function in the module now has a
  docstring, where five private helpers had none. Output is unchanged on 3,003 generated
  reports compared against the pre-refactor implementation, including degenerate and
  wrong-typed report shapes.

- Decomposed the two Dragino numeric-artifact writers, which were the deepest first-party
  functions left. `_write_target_part` drops from 71 lines at four levels of nesting to 54 at
  three, and the row grouping it held inline is now `_timestamp_packets`. That generator
  records why a changed timestamp closes a packet, and it removed the duplicate flush call at
  the end of the stream. `assemble_numeric_artifact` drops from 64 lines at four levels to 53
  at two. `_write_parts` owns the concurrent workers and `_join_parts` owns the ordered
  concatenation, which records that the artifact bytes never depend on which worker finished
  first. The submitted futures were tracked in a dictionary whose target values nothing read,
  so they are now a list. A `_ByteSink` protocol replaces the `BinaryIO` annotation that did
  not describe the `gzip.GzipFile` destination, which removes the module's only Mypy error.

- Decomposed the S3 operation-lock acquisition. `acquire_operation_lock` drops from 84 lines at
  four levels of nesting to 61 at one. `_wait_for_turn` owns the polling loop and now records
  why the settle delay exists, which is so two callers that publish at nearly the same moment
  still agree on which server timestamp came first. `_live_candidates` owns expiry pruning and
  queue ordering, and records that a dead holder blocks the queue only until its lease runs
  out, and that a candidate with no token is skipped rather than deleted. `_new_lease`,
  `_leads_queue`, and `_queue_timeout` name the remaining steps. The release-on-failure
  boundary still covers every path that can fail after the candidate is published. The ten
  existing lock tests, which cover expiry removal, queue ordering, timeout, and release, pass
  unchanged.

- Gave the ChirpStack device-event stream a real type, and decomposed the Milesight rollout
  capture. `ChirpStackClient.stream_device_events` returned `object`, so four modules
  suppressed the resulting iteration and cancel errors. Mypy rejected those suppressions as
  unused while still reporting the underlying errors, so each site carried two errors instead
  of none. A `DeviceEventStream` protocol now states what a caller needs, which is iteration
  and cancellation. Across the five affected modules Mypy drops from 25 errors to 9, and the
  remainder are the missing `grpc` stubs tracked by the open baseline task. Seven
  `type: ignore` comments are gone, and none were added. `apply_feature_to_device` drops from
  89 lines at four levels of nesting to 57 at one. `_CaptureState` replaces the three flags and
  the partly-built report, so the report is now one literal with its original key order.
  `_capture_receipt` owns the stream lifetime and the deadline boundary, and `_record_event`
  owns the per-event rules. Four behaviors gained direct tests: the pending-downlink refusal, a
  fresh rejoin without a feature echo, an expired deadline, and a failure that is not the
  deadline. Each new test also checks that the stream is cancelled.

- Decomposed the primary-device replay command. `main` drops from 89 lines at four levels of
  nesting to 13 at one, and now reads as parse, validate, replay, report. `_ReplaySettings`
  replaces eight values threaded through one body, `_parse_args` and `_replay_settings` split
  parsing from validation, `_day_windows` names the one-day read bucketing, `_LineBatch` owns
  the batch flush rule, and `_counts_by_prefix` replaces the two copies of the report
  projection. One deliberate behavior change: a dry run no longer buffers the lines it will
  never write. It still renders every row, so an unsupported field type or a non-finite float
  still fails before any write. The buffer previously grew with the replay window and nothing
  read it. Five behaviors gained direct tests: day bucketing with a short final window,
  validation order and each rejection, batch flushing with a remainder, the dry-run buffer, and
  the report projection.

- Gave the InfluxDB bucket write one owner. Four modules built the `/api/v2/write` URL from a
  stripped base URL and an encoded org, bucket, and precision. Three of them then repeated the
  same accepted-status check, which raises on any status other than 204 and truncates the
  rejection body to 500 characters. `dashboard.influxdb.write_transport` now owns both.
  `bucket_write_endpoint` builds the URL, and `write_bucket_lines` adds the nanosecond write
  and its accepted-status policy. The numeric-history mutation, fleet backfill, and
  primary-device replay call `write_bucket_lines`. The PurpleAir collector calls only
  `bucket_write_endpoint`, because it accepts every status below 400, and folding that into the
  shared writer would have turned a policy owner into a settings bundle. The ATMOS-41 backfill
  and the integration token probe keep their own calls, because they write to a ChirpStack
  integration endpoint rather than to a base URL. Two rejection messages gained the word
  `HTTP`, which makes all three read alike. The transport boundary test now checks that no
  bucket writer rebuilds the endpoint, and `bucket_write_endpoint` and `write_bucket_lines`
  have direct tests for the URL shape, the accepted status, and the truncated rejection body.

- Gave each maintainability analysis its own owner. `analyze_python_files` drops from 107 lines
  at four levels of nesting to 41 at none, and now reads as the four analyses it runs.
  `_parse_modules` keeps unreadable files out of the analysis, `_duplicate_groups` groups
  shared bodies, `_similar_pairs` and `_similarity_score` hold the same-name comparison, and
  `_module_metrics`, `_importers_by_module`, and `_imported_module_names` hold import fan-in.
  Each new helper records the reason for its threshold. A single-statement body is not
  duplication, a body under 120 characters matches on shape alone, and an import of `a.b.c`
  counts toward its parent packages. Verified by running the audit over the whole repository
  before and after. Every finding about the other 3,840 functions is byte-identical, and the
  only differences are the analyzer measuring itself.

- Gave the KMZ archive staging its own owner. `rewrite_kmz_doc` drops from 53 lines at five
  levels of nesting to 39 at two. `_stage_rewritten_archive` holds the reason the staging
  exists: it writes beside the destination so the final move stays on one filesystem, and it
  removes the staged file when the write fails, which lets one command name the same archive as
  both input and output. `_copy_archive_entries` owns the per-entry copy. Removed the
  `temp_path is None` guard and its `RuntimeError`. Reaching that line always means the staged
  path was assigned, so the branch could not run. `rewrite_kmz_doc` now documents the
  `ValueError` it raises. Four behaviors gained direct tests: a missing document, an in-place
  rewrite, a copy with no entry predicate, and a failed write that leaves neither a staged file
  nor an output archive.

- Gave the frame-matching search its own owner. `match_frame_identities` drops from 55 lines at
  five levels of nesting to 50 at two, and its docstring now records the arguments, the return
  shape, and the tolerance guard. `_nearest_unused_candidate` holds the rule that makes the
  match safe after a counter reset. It walks outward from the sorted insertion point, stops at
  the first ring with nothing inside the tolerance, and passes over an in-tolerance frame
  another source already claimed. `_ring` owns the two-sided step, and `_candidates_by_counter`
  owns the grouped candidate lists. A `_Candidate` named tuple replaces three-element tuples
  read by position. Four rules now have direct tests: the equal-distance tie goes to the
  earlier frame, the walk passes a claimed frame to reach a free one, the tolerance boundary is
  inclusive, and unclaimed candidates keep their input order. Output is unchanged on 6,324
  generated cases compared against the pre-refactor implementation.

- Decomposed `classify_matched_payload_values`, the deepest first-party function in the
  repository. It drops from 132 lines at five levels of nesting to 54 lines at none. No helper
  is deeper than two levels. The six loose counters became one `_MatchedFrameTally`.
  `_frame_outcome` names how the two stores compare for one packet pair. `_has_scalar` states
  the non-scalar value rule once instead of twice inline. `_classifications` and
  `_repair_decision` own the two report policies. Five behaviors were reachable only through
  the whole function and now have direct tests. They are bidirectional scalar gaps, ambiguous
  duplicate frame alignment, a ThingsBoard-only non-scalar value, the bounded sample list, and
  a paired frame that neither store holds. Output is unchanged on 4,081 generated cases
  compared against the pre-refactor implementation. The comparison includes an exhaustive
  single-pair value sweep.

- Split the failure-alert test suite by owner. `tests/test_send_k8s_failure_alert.py` was 822
  lines, the largest first-party file in the repository, and it covered the structured
  transition boundary, the package and ConfigMap runtime contract, per-module ownership
  boundaries, and end-to-end command delivery at once. All 20 tests move into
  `test_send_k8s_failure_alert_transitions.py` (296 lines), `_contracts.py` (139),
  `_packaging.py` (92), and `_command.py` (308). The audited SMTP environment now belongs to
  `tests/k8s_failure_alert_test_support.py` beside the in-memory state store. Verified by
  comparing unparsed ASTs against the pre-split revision: 20 collected tests before and after.
  One deliberate edit -- the private `_set_required_smtp_env` helper became the public
  `set_required_smtp_env`, with a typed `monkeypatch` parameter and a documented contract.

## 2026-09-05

- Removed the redundant cast from the shared JSON container validator. Its runtime shape check
  already narrows both return types, so Mypy no longer reports two redundant-cast errors.
  Regenerated the failure-logging ConfigMap to keep its embedded helper aligned with the
  source.

- Gave temporary S3 downloads one context-manager owner shared by GPS parsing and media
  staging. Media staging now releases completed downloads when a later sidecar download fails.
  Added five cases for normal cleanup, consumer errors, partial staging, and both GPS parsers.

- Combined the two monitor delivery-delegation tests into one parameterized test. Both cases
  retain their identity, diagnostic payload, and return-code assertions. The shared test also
  checks that the sender receives exactly one call and that the recovery resource type matches.

- Decomposed `reconcile_thingsboard_only_frames` from 152 lines at four levels of nesting to
  107 at two. Its two drift guards are now named functions with direct tests --
  `reported_frame_identities` rejects malformed or duplicate parity entries, and
  `recovered_packets` refuses to plan when the source moved since the frozen report -- and the
  day-bucketed telemetry read and the Influx/Postgres writes each have their own owner. Five
  loose parameters became one `InfluxWriteTarget`, and the duplicated telemetry-key-dictionary
  query now calls `fleet_backfill_sources.telemetry_key_ids`.

- Gave the sensor-history backfill window its own owner.
  `map.sensor_ingestion.backfill_windows` now holds what makes a window atomic -- reuse only
  when an independent Influx count matches Postgres, and a re-count after every write -- plus
  the bounded Influx retry. `backfill_influx.main` drops from 189 lines at five levels of
  nesting to 75 at three. Window reuse, metadata refresh, dry-run payload counting, source
  disagreement, and partial-write detection now have direct tests instead of only being
  reachable through the command.

- Gave the audited failure-alert SMTP send its own owner. `scripts.k8s_failure_alert_delivery`
  now holds the ordering that makes an accepted delivery recoverable -- prepared audit record,
  send, persisted transition status, SMTP-accepted record, acknowledgement -- and
  `send_transition` drops from 149 lines at three levels of nesting to 71 at two, with the four
  non-delivering branches behind one `_delivery_skip_reason` owner that now has direct
  coverage. The new module is declared in the failure-logging asset list and embedded in the
  regenerated `k8s-failure-logging-scripts` ConfigMap.

- Split the 1,091-line `tests/test_sensor_ingestion.py` into five per-owner suites covering
  contracts, the HTTP app, the repository, InfluxDB history, and deployment. The canonical
  uplink payload and bound settings moved to `tests/sensor_ingestion_support.py`; all 33
  collected tests are unchanged apart from hoisting one redundant function-local `datetime`
  import to module scope.

- Split the 1,156-line `tests/test_chirpstack_local_archive.py` into five per-module suites
  covering storage contracts, MQTT dispatch, replay, installation, and cutover, so an archive
  failure names the owner that broke. The canonical uplink event, replay item, and
  delivery-ledger row moved to `tests/chirpstack_local_archive_support.py`; all 25 tests moved
  unchanged.

- Split the 1,720-line map frontend stylesheet into ten ownership-scoped partials under
  `map/frontend/src/styles/`, leaving `styles.css` as an import manifest that preserves the
  original cascade order. The built stylesheet is byte-identical to the pre-split output.
  Frontend style assertions now read the partials as one sheet through
  `tests/map_frontend_support.py`.

- Consolidated the map-ingestion cross-set annotation helpers onto single owners.
  `metadata_file_contracts` now holds the primary-media-kind set and its sidecar-excluding
  predicate, `report_sets` resolves the normalized capture source and the set reference used to
  name candidate members, `sorting_candidates` owns the needs-review transition shared by
  continuation, mixed-split, and tiny-capture detection, and the new `set_relation_candidates`
  owns the idempotent candidate append. `set_quality_flags`, `spatial_route_continuations`,
  `spatial_set_relations`, `review_table_base_rows`, and `split_candidate_evidence` dropped
  their private copies, and float coercion moved to the repository `finite_float` helper.

## 2026-09-04

- Recovered the ChirpStack archive delivery backlog after concurrent Ceph storage latency made
  its PostGIS-backed HTTP sink unavailable and stretched the nightly S3 upload to eight and a
  half hours. Replay retry delay is now capped at five minutes so recovered sinks cannot leave
  old rows deferred for another hour. Kafka preserves up to two hours of Ceph-backed partition-
  loading progress and uses operator-controlled, one-broker-at-a-time StatefulSet refreshes
  instead of automatically removing a healthy quorum voter while another broker is unavailable.

- Corrected set-to-boundary reporting so point-based identity confidence is independent from
  boundary coverage completeness. Partial fits without a route majority now retain the top
  field point identity, fixing the H5 report-only `best_fit=H3` mismatch; a contained field
  with under 50% point identity now remains in review when either a route has at least 75%
  identity or the capture footprint has multiple disconnected segments, instead of becoming an
  unsafe ready match. These cases no longer suggest the weakly supported field; an independent
  strict-majority route remains available as typed review evidence.
- Added UAV battery-change continuation detection using same-route point identity, an
  end-to-start gap of at most 30 minutes, the same Pacific-local calendar day, and compatible
  altitude reference/mean evidence. Aware capture timestamps are converted to
  `America/Los_Angeles`; naive camera and path timestamps are treated as Pacific, while naive
  S3 fallback timestamps are treated as UTC before conversion. Continuation reports preserve
  member identity plus combined, summed, and overlapping boundary coverage, while ground
  sources remain independent of altitude. Added explicit `tiny`, `no_gps`, and
  `route_continuation` set flags; sub-minute ground and UAV videos are eligible for `tiny`, but
  legitimate continuation members are exempt.
- Replaced invalid overlapping or nested segmented `MultiPolygon` footprints with valid GeoJSON
  Polygon geometry collections, preserving all time-segmented hulls rather than discarding GPS
  points. Bumped both per-set report cache schemas so fresh aggregate reports cannot reuse
  stale matching semantics. Quality flags are now recomputed after source/day/block grouping,
  so a first source member without GPS cannot leave the final GPS-backed group marked `no_gps`.
  Published the runtime as immutable image
  `sha256:973b3a016faea4bead010c19c747a405dc8e7fedb3bde7b45022b0bb544efa1c` through build Job
  `build-ihv-map-dagster-20260905-disconnected-containment-235451` and rolled it out to the
  Dagster webserver, daemon, and run launcher. The run launcher now also avoids
  `nautilus-ext-gpu01.fullerton.edu`, whose missing CephFS CSI driver prevents the report PVC
  from mounting. Live sorted run `90803df5-949b-4897-8456-bfd49fba047a` published 100 sets with
  95 ready and only five intentional route-continuation reviews. Unsorted extraction parent
  `ac173aec-96cf-4457-85af-c48d0a552ef2` discovered 1,504 raw paths; the increase from the
  preceding 1,225-path discovery was exactly 278 glasses paths plus one iPhone path. The
  earlier 299-path comparison incorrectly mixed that raw count with the preceding 1,205
  grouped-set count. Merge-only recovery `cd6eddb1-c495-401e-baee-6b0c68dc9048` reached Dagster
  `SUCCESS` and published the grouped 1,484-set unsorted report plus every review-table
  artifact locally and to S3. The sorted and unsorted live audits found no invalid footprints,
  no `no_gps` contradictions, no cross-capture-date relations, and no cross-Pacific-day
  continuations.

## 2026-09-03

- Preserved short disconnected drone GPS segments when they uniquely cover an applicable UgCS
  route boundary. Footprint filtering now keeps field and route identities typed, including
  when their display labels match, while retaining the existing H2/H4/I endpoint policy and
  smallest-contained boundary ranking. The Dagster image now also owns its `/workspace` Python
  import path, stages the shared geographic-distance owner, and smoke-imports the complete
  spatial fit path without writing bytecode into Kaniko's final source snapshot. Immutable
  image `sha256:4eb42fcde4fae2b6fdc75992f3b48c9db6f77ec7be517f5284a5c59e5239f8f2` is live in
  the webserver, daemon, and run launcher. Sorted report run
  `33d94f6c-95b3-4d7f-8c37-962edb958cd2` completed all 128 Kubernetes Jobs with 100/100 sets
  ready; unsorted review run `f1a2980a-798e-4463-9de3-ef3189b78b45` completed all 1,229 Jobs
  and published fresh intake/review artifacts for 1,205 logical sets, including 10 UgCS route
  best-fit rows.

- Repaired the Mac Studio archive-watchdog outage caused when the full local-archive deployer
  refreshed `watchdog.py` without its newer shared alert-transition runtime. The full deployer
  now ships the canonical failure-alert asset closure, preventing later archive rollouts from
  reintroducing a mixed runtime bundle. Excluded `k8s-3090-01.usd.edu` and SDSC `ry-gpu-15` and
  `ry-gpu-16` from the lightweight monitoring Jobs after repeated `Unknown` container losses
  affected CVAT autoscaling, archive dead-man, and Prometheus email-bridge runs.

- Published Sage ECR version `0.2.5` from standalone commit `78f7ab1` through Jenkins build `8`
  for AMD64 and ARM64 at manifest-list digest
  `sha256:587d318403966ad82010378fbda6cae81c37094982a37e0bd2e51c0d05c6f498`. H02A canary job
  `5791` ran for 10 minutes 50 seconds with 53 decoded uplinks and no sentinel measurements,
  runtime failures, or restarts before suspension; production `5789` was suspended and replaced
  by sole active forwarder `5792`. The initial Data API proof returned 110 records from 17
  uplinks across 13 devices with complete identity metadata, four false availability records,
  and no filtered sentinels. The separate `0.2.5` Tracker deployment uses the installed
  `django-token` node-auth credential and dedicated read-only ChirpStack key, reconciled and
  live-refreshed the exact 27-device inventory with current timestamps and no sensitive fields,
  and remained at zero restarts after isolating it from H02A's intermittent cluster DNS path.

- Hardened all 14 live Dragino soil/SDI device assignments at their shared ChirpStack decoder
  profiles. SDI-12 now admits only the deployed live/status/debug FPorts, removes the known
  false `BatV == 7.2` value, and returns an empty object for the corrupt FPort 6 wrapper;
  SE01-LS and SE0X-LS now remove `temp_DS18B20 == 327.6` and emit explicit external-probe
  availability. The guarded synchronizer snapshots complete profiles, validates exact live
  samples, verifies assignments and empty queues, rereads every write, and rolls back the
  transaction on failure. The local archive replay now applies the complete documented sentinel
  policy before all three external sinks while retaining the exact raw archive. Post-rollout
  evidence spans 86 live events with zero FPort 6, `BatV == 7.2`, or `temp_DS18B20 == 327.6`
  observations and 23 unavailable-probe flags; both archive containers are healthy and advanced
  delivery counters without a failure.

- Repaired the nightly reference-ingest failure by excluding `hcc-chase-shor-c4705.unl.edu`,
  where active GPU, NVLink, and NVIDIA RPC failures caused both pod attempts to end with
  `UnexpectedAdmissionError`. Added manifest regression coverage and synchronized the live
  CronJob before validating an immediate replacement run. PDF extraction now also replaces
  malformed Unicode surrogates at the input boundary so the tokenizer can index the newly
  discovered affected reference paper. The cluster-only MCP image builder now uses the
  repository's Kaniko-to-archive-to-Skopeo path, removing the rootless user-namespace
  dependency that prevented builds from starting on multiple cluster nodes. The conflicting
  Splat GitHub image-publishing workflow and the unused native Nuclio function-builder assets
  were retired so all maintained image builds use the same in-cluster contract. The chunked
  Skopeo publisher now expresses its ten-minute curl timeout as 600 seconds instead of the
  misparsed `10m` value, retries token acquisition, and falls through to a resumable upload
  when an existence probe is inconclusive instead of aborting before a layer upload starts. Its
  Skopeo base now uses the upstream immutable release tag so daily stable-tag rebuilds cannot
  garbage collect the pinned manifest. The validation target now skips Actionlint cleanly when
  the repository has no tracked GitHub Actions workflows, and the MCP Kaniko template now emits
  reproducible layers for efficient reuse by later builds. Published and deployed the repaired
  MCP image at immutable digest
  `sha256:82f1f1fad147df9210573da6ec5c5c7d5779de78602dc2aee2a097d361bd33c7`; authenticated
  health and search return HTTP 200, Qdrant is green with 14,704 points, and the final
  replacement ingest reported `processed=6, skipped=532, failed=0` with no persisted failures.
  The CronJob's `lastSuccessfulTime` advanced to `2026-09-03T17:52:31Z`, and repeated direct
  Prometheus queries find no firing or pending `IHVCronJobRunFailed` series.

## 2026-09-02

- Repaired the subsequent alert burst by tracing the 03:39 UTC Prometheus email bridge,
  ChirpStack dead-man, and CVAT autoscaler deadline failures to pods stranded on
  `hcc-chase-shor-c4705.unl.edu`, with an earlier matching dead-man/CVAT stall on
  `gpn-fiona-mizzou-7.rnet.missouri.edu`. Both nodes are now excluded from the lightweight
  health paths, and the Mac Studio external monitor retains five minutes of bridge-success
  samples so short kube-state-metrics gaps cannot manufacture a missing-series failure.
  Deployed both repairs and confirmed healthy repeated Jobs, external checks, and alert
  delivery state.

- Recovered the Prometheus alert burst newest-first. The Influx read proxy now runs one Nginx
  worker under its 100-millicore/64-MiB limit instead of inheriting dozens from high-core
  hosts, and Dagster media-report locks expire one hour after the run Job's 12-hour hard
  deadline instead of retaining an orphan for the general 36-hour lease. Released the verified
  orphaned report token, resumed the Mac nightly upload, rolled out the proxy configuration,
  terminalized one never-launched Dagster run that blocked later schedule ticks, and confirmed
  its replacement run plus zero firing IHV alerts. Older sync, watchdog, and workload alerts
  were one recovered NRP network/Kafka incident rather than threshold defects.

- Added sequenced response playback to the shared text-command test harness and reused it for
  four sorter and map ExifTool fallback tests. Exact command and subprocess-option capture,
  compact/CSV first results, expanded telemetry, exit codes, warnings, preferred tracks, and
  parsed GPS/altitude assertions remain intact while response policy stays at each callsite.

- Moved the matching processed-path callbacks from typed indexer entrypoint and runtime tests
  into a focused shared recorder. Exact run context, path, source identity, mtime, successful
  result, callback identity, request wiring, loop output, and per-layer assertions remain
  intact without parallel processor bodies.

- Extended the shared ChirpStack event test support to own deterministic client playback and
  queue counts, then reused it for EM500 status and retained-history captures. Exact timeout
  checks, event payload order, enqueue capture, cancellation, decoded calibration state, queue
  identity, and history verification remain intact without duplicate stream methods.

- Moved two repeated in-memory Kubernetes alert-state stores and their identical recording
  environment factories into a focused shared test-support owner. JSON-copy isolation, ordered
  workload identities, failure deduplication, recovery, annotation-owner overrides, and logical
  alert separation remain unchanged without parallel fake implementations.

- Moved four repeated SRT GPS-footprint loaders from sorted and unsorted metadata-report tests
  into their existing shared support owner. Exact optional object-key validation, ordered
  33-millisecond samples, H4 and split-boundary coordinates, spatial findings, and sorting
  candidate assertions remain intact without repeated SRT callback bodies.

- Moved the two identical dashboard-payload preparation doubles from the ThingsBoard
  reconciliation suite into its existing shared test-support owner. Prepared payload identity,
  create/update inputs, live-layout flags, save order, saved IDs, and local orchestration
  assertions remain unchanged without repeated callback bodies.

- Moved three typed-session request doubles from the ThingsBoard transport suite into its
  existing shared test-support owner. Queued response order, exact session/keyword capture,
  object and list validation failures, endpoint diagnostics, dashboard pagination, and local
  call assertions remain unchanged without repeated callback bodies.

- Moved three repeated fake psycopg module installations from Field Capture and map Postgres
  runtime tests into one shared recording harness. Ordered connection replacement, exact
  keyword capture, UUID-adapter registration, and service-specific repository assertions remain
  intact without local `sys.modules` setup.

- Moved six rclone-style filesystem move doubles from the sorted-prefix and processed-unsorted
  pre-upload reconciliation suites into the shared subprocess test-support owner. Complete
  command capture, source and destination argument positions, opt-in destination-parent
  creation, real fixture moves, and workflow assertions remain exact without local runners.

- Moved the identical successful external-extractor fake used by sorted and unsorted media
  reports into their existing shared test-support owner. Per-tool JSON, ExifTool source-path
  echoing, completed-process fields, Rasterio injection, recorded outputs, and summary
  assertions remain exact without two local runner bodies.

- Normalized the InfluxDB resource-tuning manifest-path assertion with the repository's current
  Ruff formatter so clean lint runs no longer fail or leave unrelated formatter churn.

- Replaced three identical empty-listing AWS CLI test fakes with one shared command recorder.
  Configured and PATH executable selection, consumer global-option ordering, empty pagination,
  and exact command assertions remain independently covered without repeated fake transport
  bodies.

- Routed UgCS route-boundary KML child creation and text assignment through the canonical
  ElementTree mutation owner. Element order, namespaces, route descriptions, style values,
  polygon coordinates, extended metadata, manifests, and command behavior remain exact while
  the exporter's local XML helper is retired.

- Bound the INI and Nginx validation commands directly to the shared path-validation owner.
  Positional arguments, ordered multi-path dispatch, concrete parsers, help descriptions,
  exception propagation, and zero exit statuses remain exact while the final two production
  `main` forwarders are retired.

- Bound the InfluxDB-token and Postgres-HTTP integration synchronizers directly to their shared
  ChirpStack command lifecycle. Fresh parsers, positional arguments, protocol policy, exact
  secret lookup, dry-run/apply behavior, handled-error labels, canonical JSON reports, and exit
  statuses remain exact while both repeated `main` wrappers are retired.

- Bound both UgCS route exporters directly to their shared CLI lifecycle. Fresh
  command-specific parsers, positional arguments, local/S3 source resolution, boundary and
  summary operations, JSON reports, fail-fast behavior, and zero exit statuses remain exact
  while both repeated `main` wrappers and accidental runner exports are retired.

- Bound the five ElementTree KMZ commands directly to their shared CLI lifecycle. Positional
  arguments, input/output defaults, command-specific options, mutation dispatch, expected-error
  routing, ordered operator messages, and exit statuses remain exact while five repeated `main`
  wrappers and their accidental shared-runner exports are retired.

- Bound the GDD and Weather Station generator commands directly to the shared generated-
  dashboard CLI. Builder identity, module descriptions, arguments, object-JSON validation,
  canonical output, exception propagation, `None` return, and process status remain exact while
  both behavior-free command wrappers are retired.

- Bound the EM300-DI and EM500-PP profile commands directly to the shared Milesight
  synchronization CLI. Device identity, pinned decoder validation, arguments, dry-run/apply
  safeguards, operational error reporting, evidence JSON, and exit status remain exact while
  both behavior-free command wrappers and their accidental shared-runner exports are retired.

- Bound the local Splat frame-extraction and scene-config submission commands directly to the
  shared parser-to-handler CLI owner. Both package and script entrypoints retain positional
  argument handling, fresh parser construction, exact handler results, and process exit status
  while the repository's final exact duplicate one-statement `main` wrappers are retired.

- Bound the GDD year-selector and multi-year widget-type commands directly to the shared
  provisioner. Both package entrypoints retain their exact typed definitions, module
  descriptions, arguments, insertion-order JSON reports, and zero exit status while the two
  remaining duplicate `main` wrappers are retired.

- Bound the code, image, paper, and video indexer commands to one shared lazy `main` adapter.
  Their artifact-specific parsers and typed request mapping remain local, every invocation
  still builds a fresh parser, the PDF compact summary and standard multiline summaries remain
  exact, and all four commands retain their zero exit status without repeated wrappers.

## 2026-09-01

- Refreshed the superseded Sage forwarder staging Dockerfile to the repository's reviewed,
  multi-platform Python 3.14.7 Alpine image and pinned its digest in the positive container
  dependency policy. The in-tree copy remains non-publishable; the canonical external Sage
  repository and deployed job are unchanged.

- Bound the device-health, block-GDD, and two layout-preserving soil dashboard commands to one
  generated-dashboard success adapter. Their builders, parser extensions, ordered JSON inputs,
  dynamic and default outputs, parent creation, exception behavior, and zero exit status remain
  exact while four repeated `main` wrappers and both remaining same-name similarity candidates
  are retired.

- Recovered the Dagster daemon after the scheduled restart inherited a stale live-only node pin
  and left it Pending. The restart CronJob now clears obsolete service hostname pins, removes
  the retired ReadWriteOnce detach delay, and fails once within a bounded deadline instead of
  repeatedly scaling both services down after an unsuccessful rollout.

- Quarantined the three nodes responsible for today's dead-man, Prometheus bridge, PurpleAir,
  and Dagster pod-health startup stalls. The overlapping dead-man Jobs now have 300 seconds to
  start and finish while the independent critical last-success threshold remains 180 seconds.

- Rolled the standalone IHV-CENIC Sage H02A forwarder to ECR version `0.2.0` without changing
  ChirpStack, codecs, or Mosquitto. Dry-run job `5786` passed and was suspended; production job
  `5787` publishes live units and canonical device label, block, slope, and coordinate
  metadata. Catalog-only version `0.2.1` refreshes the Sage Science Overview with the completed
  rollout status while retaining the same runtime image digest. Tracker remains deliberately
  undeployed because it is not required for measurement forwarding. The canonical source is
  `ihv-cenic1/sage-lorawan`; the in-tree staging copy is superseded.

- Routed sixteen production, standalone, selected-set, direct-ODM, and parallel-report Dagster
  runtime-config merges through the shared schema/configuration owner. Defaults, op config, and
  final durable stage overrides retain their exact precedence without mutating source mappings;
  asset names, schemas, reports, metadata, fan-out behavior, and runtime packaging remain
  unchanged while the production-only merge facade and inline dictionary assembly are retired.

- Routed the four direct-ODM submitted-state handlers through one typed Kubernetes observation
  owner. Recorded stage names and namespaces take precedence while deterministic legacy names,
  the canonical namespace, and normalized Job states remain exact; ordinary failure and
  submission gates plus publication failure reasons and retry decisions stay with their
  lifecycle owners, and replacement retry probes remain direct until their identities are
  durable.

- Routed the static boundary and sensor GeoJSON exporters directly through
  `scripts.json_helpers.write_json`. Its explicit compact mode retains exact insertion-order
  keys, parent creation, UTF-8 bytes, and one trailing newline while the map owner keeps
  FeatureCollection extent aggregation; the frontend-only persistence wrapper is retired and
  both generated map assets remain byte-for-byte unchanged. The generated failure-logging
  ConfigMap is synchronized with the expanded shared writer API.

- Routed five GIS and map block-label call sites directly through the placeholder-aware
  optional text owner. Device-map generation, live sensor records, and field-capture schedule
  inputs retain exact whitespace collapse, blank and dash handling, boundary filtering,
  payloads, and commands while the redundant `normalize_block` forwarding alias and its pinned
  wrapper test surface are retired.

- Retired the remaining `map.ingestion.value_helpers` grab bag. All 28 production importers now
  use repository text and numeric owners directly for false-like report text, lowercase ASCII
  identifiers, Markdown cells, loose non-negative and zero-clamping positive integers, and
  guarded one-decimal percentages while retaining stable IDs, resource tiers, report schemas,
  runtime packaging, and edge-case behavior; the module-specific tests are folded into the
  repository owner suites.

- Moved tolerant mapping-shape normalization into the repository JSON owner. Ingestion reports,
  Dagster previews, sensor-event projection, reviewed split materialization, capture-evidence
  grouping, and local-archive Compose checks now share original-`Mapping` retention and empty
  malformed-value fallback while preserving report, event-identity, split-policy, and
  service-health behavior; the map-specific export and repeated inline guards are retired, and
  the generated failure-logging ConfigMap is synchronized with the direct dependency.

- Moved generic optional string conversion, optional stripped text, strict nonempty-string
  normalization, and ordered stripped-text deduplication into the repository text-value owner.
  Nine catalog, S3 inventory, spatial, metadata, review/publish, and upload-watcher consumers
  now import that owner directly while retaining exact `None`, false-like, non-string,
  whitespace, first-occurrence, report, and cursor behavior; the four map-specific exports are
  retired, and the existing Dagster image already stages the direct dependency.

- Moved invalid-as-zero integer coercion into the repository numeric-value owner. Altitude
  summary counts, I360 embedded-metadata counts, sorter GPS-assignment refresh, and map
  positive-count normalization now share built-in integer conversion and invalid fallback while
  retaining boolean and float-truncation behavior, positive-count clamping, report and refresh
  decisions, and existing Dagster and sorter image dependencies; three redundant local integer
  helpers are retired.

- Moved value-preserving non-boolean finite-number validation into the repository numeric-value
  owner. PurpleAir local/API telemetry, bounded Weather.gov measurements, and ChirpStack replay
  payloads now share exact native integer/float retention and boolean, string, NaN, and
  infinity rejection while preserving source timestamps, sink types, physical bounds, zero
  coordinates, best-receiver and frequency policy, and serialization; the PurpleAir ConfigMap
  and local archive bundle stage the direct dependency, and both domain-local generic
  normalizers are retired.

- Moved generic surrounding and internal whitespace collapse into the repository text-value
  owner. GIS inventory, sensor-sheet, KMZ, and UgCS code plus dashboard device attributes and
  map sensor/reference adapters now import it directly while retaining exact missing-value,
  string-coercion, placeholder, block, EUI, fix-label, command, report, and runtime-image
  behavior; the GIS text module now owns only its domain policy and no longer exposes the
  repository-generic normalizer.

- Moved raw boolean, integer, float, comma-separated, positive-integer, and integer-list
  parsing into the repository environment-value owner. MCP embedding, server, and Qdrant
  configuration now share exact missing, invalid-token, float-truncation, truthy/falsy,
  digit-filtering, and default behavior with other runtimes; every MCP image stages the shared
  dependency, the generated failure-logging ConfigMap is synchronized, the MCP-local parser
  module is retired, and maintainability discovery now ignores tracked modules already removed
  from the worktree instead of reporting false parse failures.

- Moved zero-as-unbounded positive-limit normalization into the repository numeric-value owner.
  MCP file and parent-chunk limits plus Dagster intake, production registration, and standalone
  registration limits now share integer coercion and non-positive handling while retaining
  exact parser/config schemas, commands, report behavior, and runtime boundaries; every MCP
  image stages the shared dependency, and two local helpers plus one inline branch are retired.

- Moved singular/plural count-label formatting into the repository summary-value owner. Sorter
  range lines and map review-table summaries now share unit selection while preserving exact
  integer coercion, caller-selected comma grouping, unit wording, range destinations, Markdown
  output, commands, and report schemas; two map-local formatters and the sorter's inline plural
  branch are retired.

- Routed the sensor/block KMZ pruner directly through the shared polygon-geometry and placemark
  traversal owners, and inlined its one-use remaining-content check. Sensor and block
  retention, excluded-folder counts, recursive empty-container pruning, style and resource
  cleanup, summaries, CLI messages, paths, and archive output remain unchanged while three
  local query forwarding helpers are retired.

- Replaced the two CVAT semantic seed creators' repeated existing-task, dry-run, and creation
  branches with one typed seed-task client lifecycle. M3M and I360 requests now share
  exact-name lookup, lazy image materialization, disposition selection, quality-100 cached
  submission, and post-create verification while retaining their distinct validation, source
  discovery, image order, share/remote command policy, JSON, and terminal messages; the two
  low-level client exports and four direct caller lifecycle calls are retired.

- Replaced the separate sorter timestamp-gap and GPS-distance candidate scans and three-field
  serializers with one typed strongest-pair evidence owner. Timestamp and GPS evidence still
  run independently while retaining distinct winning pairs, exact before/after/value fields,
  first-largest tie behavior, one-decimal rounding, missing and unreadable evidence handling,
  zero-width spans, and metre-selected Haversine distances; all five duplicate private helper
  flows are retired.

- Routed streaming InfluxDB Flux queries through the canonical dashboard HTTP request executor.
  Query policy retains exact organization URL encoding, token and content headers, JSON dialect
  bytes, timeout, unannotated CSV decoding, row order, and propagated HTTP/network errors while
  the shared transport now owns `Request` construction and `urlopen` execution; the isolated
  sensor-ingestion image stages that direct dependency, and the query-local HTTP execution flow
  is retired.

- Replaced the duplicate GDD year-selector and multi-year tenant widget-type payload builders
  with one typed definition serializer. Both provisioners now route domain-owned FQNs, names,
  descriptions, descriptor types, sizes, renderer assets, default-config factories, and tags
  through the shared pure payload owner while retaining exact serialized payloads, command
  output, persistence behavior, and dashboard instances; both widget-specific payload-builder
  surfaces are retired without coupling dashboard generation to authenticated persistence.

- Replaced the separate skipped and failed MCP indexing-result builders with one typed
  unprocessed-disposition owner. Code, image, paper, video, and runtime callers now select
  their exact disposition directly while retaining document IDs, zero chunk counts, errors,
  extra state fields, and persisted progress behavior; both disposition-specific public helper
  surfaces are retired.

- Replaced the separate Field Capture session and event ownership predicates with one typed
  record-kind authorization owner. Capture, media, and Scout-route persistence now share the
  transaction, owner check, and not-found boundary while retaining exact tables, identifier
  columns, SQL parameters, record IDs, and private-owner behavior; the two record-specific
  public helper surfaces are retired.

- Routed the direct SAM3/YOLO26 model services and aggregate serverless gateway through one
  canonical CVAT API registrar. All three deployments now share version, discovery, targeted
  function lookup, invocation-header precedence, and health endpoints while retaining direct
  model validation/logging, gateway discovery and upstream routing, exact 404/400/503 policy,
  independent backends, and live function refresh; the gateway image now stages the shared
  route owner, and its five duplicate FastAPI endpoint definitions are retired.

- Replaced the environmental GET owner and separate Influx/archive POST implementations with
  one `dashboard.http_transport` request boundary and one `HttpResponse` contract. PurpleAir,
  Weather.gov, NOAA, authenticated Influx mutations, and ChirpStack archive delivery now share
  request execution and complete success/HTTP-error response capture while retaining exact
  endpoints, headers, timeouts, payloads, decoding, and accepted-status policy; all three
  deployed source bundles stage the canonical owner, and the two response records plus the
  duplicate archive request flow are retired.

- Replaced the duplicate Field Capture and sensor-ingestion PostgreSQL settings records and
  five-field environment decoders with one canonical `postgres_runtime` contract. Both map
  services now share host, port, database, user, and password projection plus the direct
  initial/reconnect connection factory while preserving exact environment prefixes, default
  port, service-specific configuration errors, Sensor Ingestion identity and deadlines,
  transaction behavior, and schemas; the two service-local connection wrappers are retired.

- Replaced the soil-block and grouped metric dashboard families' separate existing-layout
  readers with one typed `dashboard_layout_source` projection. Both generators now decode the
  main layout, widgets, titles, reverse title index, layout cells, title-to-cell index, and
  preferred family-specific dimensions once while preserving exact grid settings, stable IDs,
  render order, positions, fallbacks, and generated payloads; four family-specific projection
  surfaces and the orphaned low-level reader API are retired.

- Routed all five ElementTree KMZ commands through one complete `run_kmz_cli` lifecycle.
  Block-label, normalization, presentation, sensor/block, and sensor-label commands now share
  parser construction, common path options, command-specific extension, parsing,
  input-derived-output resolution, operation dispatch, expected-error handling, exit status,
  and ordered reporting while preserving their exact options, defaults, operation arguments,
  output streams, and messages; the split parser and terminal-runner surfaces are retired.

- Routed the two layout-preserving GIS dashboard generators through the canonical generated
  ThingsBoard CLI lifecycle. Soil, matric, and CO2 commands now share parser construction,
  declared template/inventory/mapping inputs, builder dispatch, output writing, and parent
  creation with device-health and GDD commands while typed local policy preserves exact metric
  choices, output defaults and overrides, optional saved-layout reads, and zero exit status;
  both manual command lifecycles are retired.

- Centralized the path, summary, and preview metadata shared by production, standalone,
  sorted-parallel, and unsorted-parallel Dagster report materializations. Both parallel merge
  paths now consume the canonical detached stage payload while retaining their specialized
  metadata, full report outputs, review-table payloads, and S3 publication evidence; four
  repeated metadata projections are retired without adding Dagster to the pure payload owner.

- Routed the file-backed JSON report reader and three specialized sorted report assets through
  the canonical Dagster stage-output payload owner. Production metadata now reuses the
  projected summary while preserving exact report paths, detached summary dictionaries,
  materialization metadata, previews, and schemas; four repeated payload assemblies and a
  redundant metadata input are retired.

- Reused the canonical malformed-mapping guard across all five Dagster preview renderers.
  Sorted and unsorted inventory, registration, consolidated validation, production guidance,
  and cluster-smoke previews now share nested report adaptation while preserving valid report
  text, empty-value fallbacks, counts, source URIs, and operator guidance; 29 repeated
  read-only dictionary adapters are retired.

## 2026-08-31

- Replaced the separate Weather.gov kilometre and sorter metre Haversine implementations with
  one typed unit-selected repository owner. Nearest-station ranking, nearest-block geometry,
  seam analysis, and footprint segmentation now share one latitude/longitude calculation while
  preserving the exact `6,371.0088 km` and `6,371,000 m` radius conventions and downstream
  results; the deployed Weather.gov collector stages the shared dependency and the two former
  distance surfaces are retired.

- Replaced six direct-ODM Job creation/name/namespace sequences and the automatic retry
  adoption copy with one typed stage-selected Kubernetes owner. Ordinary execution,
  publication, automatic retries, and operator retries now share submission plus durable Job
  identity projection while preserving conflict handling, state transitions, retry limits,
  deletion timing, and audit history; the standalone creation surface is retired.

- Consolidated the repeated base-50-F daily increment and cumulative-total calculation on the
  canonical GDD daily contract. Hybrid ATMOS/KSTS records, corrected block series, and NOAA
  KSTS archive normalization now reuse one unrounded numerical owner while preserving exact
  source/gap behavior, telemetry keys, timestamps, and caller-specific output precision.

- Replaced the separate failure-capture and alert-state Kubernetes HTTP transports with one
  service-account API client. Failure bundles and CronJob annotation state now share bearer,
  TLS, query, JSON/text response, merge-PATCH, timeout, and typed HTTP-error mechanics while
  preserving their distinct endpoint discovery and operator diagnostics; the capture-only
  client module and duplicate generated ConfigMap asset declaration are retired.

- Centralized parser creation and required `--report` registration for eight prepared-report
  map-ingestion commands. Catalog-report, derivative, and intake-workflow owners now reuse one
  parser boundary while retaining command-specific argument order, output requirements,
  dispatch, and result behavior.

- Replaced the separate direct-child and recursive KML named-element removers plus the
  single-use block-label deletion wrapper with one typed scope-selected mutation owner.
  Presentation replacement and block-label regeneration now select their traversal directly
  while preserving exact KML tag/name matching, removed-subtree pruning, removal counts, and
  regenerated-label behavior; all three former surfaces are retired.

- Replaced the separate Apogee and EM500 retained-uplink stream selectors with one typed
  ChirpStack owner. Both audits now share valid-object filtering and expected deadline handling
  while preserving exact DevEUI and timeout requests, whole-millisecond versus full-datetime
  ordering, the EM500 inclusive assignment boundary, and caller-specific missing-evidence
  diagnostics; the two audit-specific selector surfaces are retired.

- Replaced the separate Python Job and controller failure-bundle traversals plus the long
  controller argument bundle with one typed workload-kind owner. Job, Deployment, and
  StatefulSet capture now share selected-Pod traversal while preserving exact Kubernetes API
  paths, label selectors, JSON artifacts, dependent-resource lists, Pod logs, CLI arguments,
  and generated ConfigMap packaging; the two former traversal surfaces are retired.

- Replaced the separate sorted and unsorted single-block source-group identity builders with
  one typed projection-selected owner. Both report flows now select their projection directly
  while preserving exact set names, report paths, stable group IDs, lineage fields, and
  `grouped_for` labels; the two projection-specific function surfaces are retired.

- Replaced the duplicate SAM3 and YOLO26 dashboard-version environment adapters with one typed
  shared CVAT version owner. Each independently deployed model app now supplies only its exact
  environment prefix and default label while the common route preserves architecture, commit,
  version, Linux platform, environment overrides, and default payload fields.

- Migrated 14 more static text-subprocess callbacks across embedded-GPS, extractor, and S3
  correction tests to the shared typed recording command double. Exact command arguments,
  keyword options, return codes, stdout, and stderr remain scenario-owned, while dynamic
  multi-result and exception command doubles stay local to the tests that need them.

- Replaced 13 repeated static text-subprocess callbacks across ExifTool, subprocess-helper, and
  Python failure-wrapper tests with one typed recording command double. Each scenario retains
  its exact arguments, keyword options, return code, stdout, and stderr while shared capture
  and `CompletedProcess` construction now live in one test-support owner.

- Replaced the near-identical live asset and processed-product transaction functions plus their
  generic write-request bundle with one kind-selected related-record write policy. The live
  writer now shares previous-state lookup, transaction, audit, and URI mechanics while
  preserving each exact PostGIS table, SQL shape, parameter contract, identifier, and audit
  action.

- Replaced separate live boundary and sensor upsert functions plus their long audited dispatch
  bundle with one typed spatial-record owner. `LiveCatalogStore` now selects each projection
  kind directly while preserving exact PostGIS tables, SQL, parameters, audit actions,
  previous-state lookup, transaction scope, returned URIs, and boundary-taxonomy repair.

- Replaced separate ATMOS normalizer and sensor-sanitizer script loaders plus their public
  synchronizer test wrappers with one typed checked-in rule-chain script owner. Graph planners
  and commands now select assets and tenant execution directly while preserving exact
  filenames, test payloads, device metadata, input validation, graph updates, and CLI output.

- Replaced the separate sorted and unsorted Dagster step-pod settings wrappers and duplicated
  environment-family constants with one typed media-step selector. Both run-config builders now
  choose their family directly while preserving exact environment names, shared defaults,
  concurrency, retry/deadline, node-exclusion behavior, and executor payloads.

- Replaced the separate soil and CO2 KSTS fallback builders and coupled offset/source constants
  with one typed fallback specification and builder. Planning and reporting now select the
  fallback kind directly while preserving the exact +0 C/+4 C offsets, finite-value filtering,
  provenance labels, corrected series placement, and report fields.

- Replaced twelve separate asset/product query and write methods across catalog protocols and
  local/live backends with six kind-selected operations backed by one related-record
  specification owner. Local JSON and PostGIS persistence now share directory, table,
  identifier, and audit identity while retaining exact files, SQL fields, URIs, audit history,
  and STAC asset/product projections.

- Collapsed five directional set-level GPS summary, point, and altitude functions into one
  typed source-selection owner. Unsorted-set analysis and merged-group assembly now reuse each
  source projection for report summaries, spatial points, and source-labelled altitude while
  preserving exact sidecar-first altitude preference, point ordering, camera metadata, and
  serialized fields.

- Collapsed five sensor-specific notebook spec factories into one typed sensor-kind owner. All
  13 generated notebooks now select EM500, SE01, SE0X, SenseCAP, or ATMOS 41 directly while
  retaining exact titles, device order, measurement and display-label order, the default SE0X
  identity, and the fixed block-I ATMOS source contract.

- Collapsed the four slope/block air/soil `BlockGddMaterializer` methods into one typed
  curve-kind owner. The planner now selects each curve kind directly while retaining exact
  telemetry key families, per-device timestamp merging, series identities, deterministic
  ordering, and report payloads.

- Collapsed the separate direct-ODM source-download and workspace-upload name/Job APIs into one
  stage-parameterized transfer owner. Lifecycle and retry callers now select their transfer
  stage directly while preserving exact names, labels, resources, containers, PVCs, and durable
  execution keys; the four stage-specific public surfaces are retired.

- Centralized ordinary, selected-device, and forced full-history Influx read-window selection
  in the fleet backfill reconciliation owner. Frame-time and payload-presence reads now share
  that policy while retaining their distinct merge and exact-identity result contracts.

- Replaced the separate file-backed and in-memory KML boundary parsers with one shared
  ElementTree source owner. Direct KML files and KMZ members now use the same
  malformed-document policy while retaining typed block/route taxonomy and fallback naming.

- Prevented node-local startup failures from suppressing the minute-level external monitors:
  independent ChirpStack dead-man observations may now overlap instead of killing the prior
  run, with a 180-second per-run bound; both lightweight monitors exclude four newly proven
  failing nodes, and the CVAT import autoscaler also avoids the CSUB node that held its run in
  `ContainerCreating` for 42 minutes. Sensor ingestion now runs two node-separated replicas
  behind a one-available disruption budget, removing the single-endpoint gap observed during a
  two-minute node-network stall.

- Collapsed the separate I360 source-download and publication name/Job APIs into
  stage-parameterized transfer owners. The manifest now selects its two transfer stages through
  one path while preserving exact names, labels, containers, validation, PVC and node policy;
  the four stage-specific public surfaces are retired.

- Gave the hourly InfluxDB standby reconcile three fresh-pod retries after one run exhausted a
  same-pod application retry and another failed during pod startup on a different node. Both
  database endpoints remained ready, later reconciles reported zero drift, and the durable
  resource reconciler now reapplies the retry policy.

- Promoted strict decoded JSON object/list validation to `scripts.json_helpers` and migrated
  ThingsBoard transport/template traversal, InfluxDB API responses, and PurpleAir live,
  history, and comparison readers. Exact caller diagnostics remain unchanged, template-local
  validators are retired, and both the PurpleAir collector and generated failure-logging
  ConfigMaps stage the shared owner.

- Kept the hourly CephFS free-space check and nightly S3 mirror off
  `pas.hart2.net.internet2.edu` after the health pod and unrelated workloads remained in
  `ContainerCreating` there. The PVC retained more than 5 TB available throughout the incident,
  and later mount-backed health checks succeeded normally.

- Excluded `nautilus01.hsrn.nyu.edu` from the three lightweight monitoring Jobs after the
  Dagster run-pod checker remained in `ContainerCreating` there for its full five-minute
  deadline. The failed health-check Job never started its container; later scheduled checks
  completed normally and cleared the Prometheus transition.

- Extended `scripts.json_helpers.required_json_text` with caller-owned diagnostics and migrated
  Influx operator-read rotation, PurpleAir source validation, and ThingsBoard dashboard titles.
  These consumers now share strict string typing and trimming while retaining exact domain
  errors; the PurpleAir collector ConfigMap already stages the shared owner.

- Added exact-integer normalization to `scripts.numeric_values` and reused the repository
  finite-float owner for bounded Influx history reconstruction. Sensor-history parsing and
  ThingsBoard fleet packet/line projection now share finite/integral checks while retaining
  source conversion, typed errors, and field policy; the isolated sensor image stages the
  direct dependency.

- Promoted streaming file SHA-256 calculation to `scripts.file_hashes` for I360 source
  attachments and YOLO26 checkpoint provenance/runtime validation. Both workflows retain
  lowercase digest and file-read failure behavior while the map-private implementation and
  YOLO-specific digest module are retired; the Dagster, I360 MediaSDK, and YOLO26 shim image
  build paths now stage the repository owner directly.

- Centralized filtered source-download shell assembly in
  `map.ingestion.kubernetes_rclone_container` for direct ODM and I360 transfer Jobs. Both
  pipelines now share batch-workspace reset, generated-derivative exclusions, S3 copy, and
  nonempty-result enforcement while retaining image versus panorama/sidecar filters, exact
  selected-source support, required INSV policy, resource reservations, paths, and stage
  identities.

- Centralized intentional alert-delivery failure/recovery execution in
  `scripts.send_k8s_failure_alert` for the local archive watchdog, external cluster monitor,
  and Prometheus email bridge. Each command retains its identity, reasons, JSON diagnostics,
  exit-code contract, and CLI flag; the shared lifecycle uses temporary file-backed state,
  explicitly enables failure and recovery delivery, restores caller environment settings, and
  fixes the watchdog validation path that normal monitoring policy had suppressed. The
  generated failure-logging ConfigMap remains byte-aligned with the direct sender source.

## 2026-08-30

- Finished explicit-offset current UTC ownership in `scripts.time_helpers` across map approval
  and rollback manifests, PurpleAir comparison reports, ChirpStack watchdog state and output,
  Kubernetes failure-alert state, the macOS media-operation lock, and YOLO26 provenance. The
  shared renderer now accepts caller-selected precision while retaining automatic-microsecond
  and whole-second `+00:00` byte contracts; every isolated consumer stages the owner, the two
  macOS agents share one lock-runtime installer, and the refreshed failure-logging ConfigMap
  now has byte-alignment coverage against every declared source asset.

- Promoted explicit-offset current UTC rendering to `scripts.time_helpers` for MCP index state
  and sorter metadata caches, reused-set records, progress heartbeats, and final report
  payloads. Persisted `+00:00` timestamps remain byte-compatible, both runtime images already
  stage the shared time owner, and the MCP-private clock is retired.

- Centralized the default low-resource rclone container profile across I360 publication,
  direct-ODM workspace upload, and full-resolution COG publication. Each stage retains its
  script, mounts, configuration-bootstrap choice, and rendered resource contract, while larger
  download reservations remain explicit at their direct owners.

- Centralized ordered approved sorting-candidate selection in
  `map.ingestion.sorting_approval_candidates`. Approval summaries, forward-copy and marker
  requests, rollback plans, and local alignment now share the exact nested-status gate while
  retaining their manifest order, operation projection, mutation, and artifact policies; the
  rollback owner and alignment planner no longer carry private selection copies.

- Reused `scripts.json_helpers.emit_json_report` for Postgres sensor backfill, contiguous
  report merge, and InfluxDB operator-read token rotation artifacts plus stdout. Sorted bytes,
  parent creation, per-window flushed progress, and handled failures remain unchanged; the
  former `default=str` stdout fallbacks were unreachable because canonical artifact
  serialization already ran first.

- Reused `scripts.json_helpers.emit_json_report` across PurpleAir historical replay and
  verification, sink and dashboard provisioning, ATMOS comparison, collection, and deployment
  commands. Established insertion-order stdout and handled-error behavior remain unchanged;
  historical evidence now calls the shared atomic writer directly instead of importing a
  backfill-CLI facade, and the collector ConfigMap stages its direct JSON dependency.

- Reused `scripts.json_helpers.emit_json_report` across ThingsBoard block/hybrid/KSTS
  backfills, rolling-rainfall reconciliation, widget provisioning, and Weather.gov collection
  and provisioning. Existing insertion-order stdout and artifacts, parent-path requirements,
  and intermediate failure evidence remain unchanged; the isolated Weather.gov ConfigMap now
  stages the direct JSON owner.

- Promoted deterministic string-count summaries from map ingestion to `scripts.summary_values`
  and migrated map reports, fleet backfill planning/reporting, block and hybrid GDD evidence,
  and KSTS archive coverage directly. String coercion, lexical key order, and report fields
  remain unchanged; the map-local owner and fleet measurement-count facade are retired, and the
  isolated Dagster image stages the repository owner explicitly.

- Stabilized the local media-operation lock exec regression with an explicit release sentinel,
  removing a full-suite scheduling race while retaining the production lock lifecycle and
  timeout assertions.

- Promoted sorted unique non-empty string normalization to `scripts.text_values` for
  ThingsBoard dashboard-variable traversal, alias aggregation, and data-key buckets plus UgCS
  route-summary cells. Dashboard traversal and CSV joining remain with their domain owners,
  whitespace-only values retain their prior meaning, and the dashboard-local primitive is
  retired.

- Routed the layout-preserving soil, matric, and CO2 dashboard generators through the shared
  generated-dashboard JSON load/build/write lifecycle already used by sibling generators.
  Metric selection, layout-source fallback, output-path resolution, builder policy, canonical
  parent creation, and package-only entrypoints remain unchanged.

- Centralized single-line Markdown cell escaping for sorted-media set-relation and tag-mismatch
  derivatives in the direct map-ingestion value owner. Both artifact families retain empty
  false-like values, stripped boundaries, flattened line breaks, and escaped backslashes and
  table separators while their private encoders are retired.

- Promoted lowercase ASCII alphanumeric matching-key normalization to `scripts.text_values` for
  GPS CSV headers, map altitude tags and sidecar labels, and capture-source aliases. Their
  field selection, format parsing, source classification, and fallback policy remain local
  while three private regex owners are retired.

- Reused strict aware-RFC3339 parsing for PurpleAir sensor timestamps and the local-archive
  watchdog QoS cutoff. PurpleAir retains slash-date and lowercase-`z` compatibility, both
  boundaries retain their domain diagnostics, and the collector ConfigMap now stages the shared
  time package directly.

- Reused the canonical JSON report emitter for local-archive install dry runs, completed
  installs, and delivery cutovers. The commands retain their mutation, optional-artifact, and
  existing-parent policy, while Mac Studio deployment now stages their direct JSON/time helper
  dependencies explicitly.

- Promoted filesystem-mtime UTC rendering from MCP chunk metadata and sorter inventories to
  `scripts.time_helpers`. Both consumers retain their persisted `+00:00` representation, and
  MCP/sorter image contexts stage the direct shared dependency.

- Reused repository aware-RFC3339 parsing and rendering across the Weather.gov collector CLI,
  source-window filtering, query timestamps, and ThingsBoard telemetry timestamps. Weather.gov
  bounds, malformed-row skipping, CLI diagnostics, and explicit ConfigMap staging remain with
  their direct owners.

- Promoted optional stripped-text normalization from map ingestion to `scripts.text_values` and
  reused it for UgCS route summaries. Map report/catalog fields and UgCS CSV cells retain their
  domain policy, while Dagster and sorter image contexts stage the direct dependency.

- Reused the canonical report filename projection across sorted combination and duplicate
  lineage reconciliation. Marker indexing, reciprocal-combination acceptance, inventory
  comparison, and duplicate classification remain with their direct lineage owners.

- Centralized ElementTree local-tag normalization across GIS reference KML parsing and sorter
  GPX sidecars. KML document, feature, geometry, and GPX coordinate policy remain with their
  direct owners, while both runtime images explicitly import the shared GIS XML helper.

- Reused `scripts.numeric_values` for repository GPS coordinates, map altitude samples, and the
  block-GDD numerical core. Geographic bounds, tagged-altitude extraction/provenance, KSTS
  offsets, and complete-until-gap series policy remain with their direct domain owners; invalid
  boolean and non-finite coordinates or measurements are consistently omitted.

- Promoted finite-float normalization from the dashboard package to `scripts.numeric_values`
  and reused it for UgCS route coordinates. Dashboard source-specific bounds, UgCS coordinate
  conversion, and the Weather.gov ConfigMap import layout remain explicit at their owners;
  Dagster and sorter image contexts stage the new direct dependency beside copied GIS modules.

- Centralized bucket-scoped InfluxDB authorization matching across operator-read rotation and
  PurpleAir provisioning. Operator credentials still require exactly one bucket-read
  permission, while PurpleAir retains its required bucket-write containment policy and both
  workflows preserve their domain-specific failure diagnostics.

- Removed the fleet-backfill Unix-millisecond timestamp facade. Influx query windows, recovery
  reports, Dragino artifacts, and UgCS summary cells now use `scripts.time_helpers` directly
  while retaining their exact millisecond or whole-second output precision.

- Retired the redundant `map.environment` facade. Dagster, Field Capture, sensor ingestion, and
  guarded S3 clients now import boolean, integer, bounded, required-text, and safe-default
  parsing directly from `scripts.environment`; sorted-media defaults own their catalog-root
  setting, and all isolated image/build contexts stage the direct dependencies.

- Split reusable boto3 and AWS CLI operation-lock stores, candidate-key adaptation, and S3
  metadata projection from queue settings, ordering, expiry, and CLI policy. Dagster and macOS
  packaging now include the direct store owner, and the former 521-line mixed module no longer
  re-exports its transport adapters.

- Centralized labeled Milesight decoder-sample execution in the direct decoder owner. The
  EM300-DI and EM500-PP validators now share sample iteration, device/FPort context, and
  decoded data projection while retaining their exact device-specific expected outputs and
  errors.

- Centralized S3 operation-lock candidate listing adaptation across the boto3 and AWS CLI
  stores. Both backends now share candidate-key filtering, current-payload reads,
  missing-object filtering, and server-timestamp enrichment while retaining their own
  pagination, command execution, version reads, and diagnostics.

- Centralized whole-item ThingsBoard entity-ID projection in the direct entity normalizer.
  Device and dashboard consumers now share that owner instead of separate pass-through helpers;
  the reference-device client's required-ID error contract remains unchanged.

- Routed the queued S3 operation-lock fallback through the canonical AWS CLI base-command and
  captured-text runner. Token/version handling, missing-candidate behavior, operation-specific
  diagnostics, and lease policy remain in the lock store.

- Centralized lowercase ASCII identifier slugging in the neutral map-ingestion value owner.
  Dataset, boundary, sensor, set, workspace, and Kubernetes Job identities retain their
  caller-specific fallbacks, hashes, length limits, and path policy while sharing delimiter
  normalization.

- Reused one parser-spec-driven run-settings mapper across the code, image, paper, and video
  indexer CLIs. Artifact-specific chunking, OCR, caption, ASR, keyframe, and summary policy
  remain local while common source, state, Qdrant, extension, limit, force, and recreation
  controls no longer have four independent namespace projections.

- Centralized captured kubectl Job reads and stdin-based JSON creates for the generic and
  direct-ODM retry CLIs. The generic retry retains checked-process failures, while direct ODM
  retains Kubernetes-style 404/409 normalization and durable retry policy.

- Reused the alert sender's temporary formatted-JSON diagnostic lifecycle for new firing
  Prometheus series. The bridge retains its scoped-query outage text, annotation-backed state,
  failure debounce, recovery confirmation, delivery validation, and per-series transition
  policy; the firing-series path no longer has a private JSON artifact writer or temporary
  directory.

- Reused the generated-dashboard command lifecycle for the device-health generator's required
  template, telemetry inventory, and parent-creating output. Device-health widget and metric
  policy remain in its dedicated builder.

- Reused the alert sender's temporary formatted-JSON diagnostic lifecycle for the ChirpStack
  archive dead-man. Heartbeat evaluation, transition identity, state ownership, status, reason,
  and exit policy remain local while attachment creation and cleanup use the shared owner.

- Centralized detached JSON-round-trip object cloning in the repository JSON helper owner.
  ChirpStack status/history workflows and map review actions retain their completion, retry,
  matching, split, and candidate-mutation policy while sharing JSON-safe cloning.

- Centralized Torch-style detach/CPU/NumPy conversion and array-like fallback in the shared
  CVAT shim support owner. SAM3 and YOLO26 retain their model-specific score extraction, mask
  reshaping, class filtering, connected-component thresholds, and annotation construction.

- Extended the generated ThingsBoard dashboard command owner with ordered, declarative JSON
  inputs and optional output-parent creation. Block GDD retains its source, telemetry
  inventory, mapping, output, and process-exit policy while sharing parsing, object validation,
  loading, and canonical export writing with the package GDD generators.

- Centralized accepted CVAT seed-image creation and exact-name post-create verification in the
  shared seed-task client. M3M and I360 creators retain their distinct source discovery,
  validation, dry-run summaries, existing-task messages, and completion output.

- Centralized GeoJSON-ordered longitude/latitude bounds in the shared KML polygon geometry
  owner. KMZ labels, sorter polygon prefilters, live boundaries, capture geometry, and public
  COG inspection retain their own parsing, invalid-input, and serialization policy while
  sharing coordinate extrema.

- Added a locked reconnectable repository lifecycle to `map.postgres_runtime`. Field Capture
  and sensor ingestion retain their service-specific connection settings, schemas, direct
  persistence owners, and transaction retry policy while sharing closed-state detection,
  one-at-a-time replacement, and process-owned closure.

- Added one ordered Docker Compose command owner for the ChirpStack local archive.
  Installation, cutover, and watchdog checks retain their own project-file selection,
  subprocess runner, deadlines, and result validation while sharing shell-free base-to-overlay
  command assembly.

- Centralized authenticated ChirpStack RPC invocation on the shared application client.
  Resource, integration, profile, EM300 audit, queue, and event-stream callers retain their
  protobuf requests, response projections, and bounded stream deadlines while sharing bearer
  metadata and the ordinary 20-second request deadline.

- Reused map-ingestion optional stripped-text normalization when constructing spatial capture
  contexts. Boundary selection retains its source, asset-class, modality, and altitude policy
  while sharing blank and non-string metadata handling with the neutral value owner.

- Added required-list response validation to the authenticated ThingsBoard transport. Device
  attribute and telemetry-key readers retain their endpoint-specific diagnostics and item
  filtering while sharing top-level response-shape enforcement.

- Reused the neutral map-ingestion non-negative integer parser for direct-ODM source inventory
  facts. Resource profile selection retains its own tier thresholds and conservative
  full-profile fallback while sharing malformed count and byte handling with report owners.

- Added one required-object response primitive to the authenticated ThingsBoard transport.
  Dashboard, device, telemetry, current-user, rule-chain, and widget-type clients retain their
  endpoint-specific diagnostics while sharing request dispatch and JSON object validation.

- Centralized strict non-negative PurpleAir integer validation in the primitive telemetry value
  owner. Cloud-source checks, real-time and historical API record adapters, and Influx
  serialization retain their exact diagnostics while sharing boolean, type, and range policy.

- Added one shared concurrent ChirpStack target-result collector. Reliability rollout, status
  probing, and local-history verification/resumption retain their own success, failure, and
  report-merge policy while sharing bounded execution, handled operational errors, and stable
  name ordering.

- Added ordered stripped-text deduplication to `map.ingestion.value_helpers`. Review-queue
  reasons and publish-report dataset selection now share blank removal and first-occurrence
  policy while retaining their independent review and catalog-transition behavior.

- Reused `ChirpStackDeviceClient.application_device_items` for tenant-wide device traversal.
  Profile management retains exact target and assignment policy, while Influx fleet discovery
  retains target projection and device-name sorting without rebuilding gRPC transport. The
  client import remains discovery-local so database-only helpers still load in the slim sensor
  reconciliation image.

- Centralized complete ChirpStack device-profile reads on `ChirpStackDeviceProfileClient`.
  Profile management retains exact-name discovery and timestamp-bearing response reads, while
  the EM300-DI audit retains its report projection.

- Centralized per-application ChirpStack integration listing on `ChirpStackApplicationClient`.
  Integration inventory retains typed response-order records, while the EM300-DI audit retains
  its sorted enum-name presentation.

- Exposed the configured ChirpStack tenant resource through one documented
  `ChirpStackDeviceClient` read. History recovery, profile synchronization, and the EM300-DI
  audit retain their name and identity projections without rebuilding the authenticated call.

- Centralized complete ChirpStack device reads on `ChirpStackDeviceClient`. Profile inventory
  retains exact name-to-DevEUI validation, and the EM300-DI audit retains canonical-target and
  token-collision policy while both share one bounded, authenticated resource request.

- Centralized per-application ChirpStack device listing on `ChirpStackDeviceClient`. Profile
  assignment and the EM300-DI audit retain their exact target, DevEUI, and token-collision
  policies while sharing one bounded, authenticated device inventory request.

- Centralized tenant-scoped ChirpStack application listing on `ChirpStackApplicationClient`.
  Device/profile management, integration inventory, and the EM300-DI audit retain their own
  selection and reporting policy while sharing one bounded, authenticated inventory request.

- Moved ChirpStack device-queue counting to `ChirpStackDeviceClient`. History recovery and
  profile management now inherit one exact count-only request, authentication, and deadline
  contract instead of maintaining identical subclass operations.

- Centralized the configured ChirpStack tenant fetch on `ChirpStackDeviceClient`. History
  probes still report only the tenant name, while profile synchronization retains its stable
  tenant ID/name object; both now share request construction, authentication metadata, and the
  20-second gRPC deadline.

- Completed live verification of the VS Code Python Environments migration. The installed
  extension loads explicit repository-root and `map` projects, discovers both maintained Python
  3.14.7 environments, and selects IHV from `pythonProjects` without a workspace or global
  `python.defaultInterpreterPath` fallback.

- Fixed the Mac Studio nightly-upload lease cleanup for Ceph S3 version identifiers that begin
  with a hyphen. The AWS CLI now receives the version value as a bound option, allowing the
  completed upload lease to be released and the blocked upload to resume.

- Added five-minute continuity to the CronJob last-success recording rules so a transient
  kube-state-metrics scrape gap cannot manufacture dead-man failures. The run-failure and stale
  checks now consume the same continuous recording.

- Excluded `pas.pitt.net.internet2.edu` from the three small monitoring Jobs after the failed
  map health run remained in `ContainerCreating` there until its deadline. Alert-harness
  packaging now includes the shared time helper explicitly, with a deployment-level dependency
  contract.

## 2026-08-29

- Reused one Dagster freshness CLI dispatch lifecycle for optional current-time parsing,
  classifier invocation, state output, and success status. Token paths and scheduled-workload
  names still flow through their independent freshness policies and subject coercion.

- Reused one private pgSTAC JSON-cell read lifecycle for collection and item lookups. Both
  public readers retain their distinct pgSTAC functions and key-parameter order while sharing
  cursor execution, missing/null normalization, and defensive payload copying.

- Centralized Influx history CSV numeric conversion behind the typed integer and float readers.
  Both retain their established nonnumeric diagnostics; integers still reject non-finite or
  fractional values as non-exact, while floats retain their distinct finite-value diagnostic.

- Reused one private GDD chart data-key constructor for template cloning, post-processing,
  settings validation, axis assignment, and chart type. The public temperature and
  materialized-GDD builders retain their independent telemetry-name, units, and optional-script
  policies while sharing the mechanics that must remain aligned.

- Centralized the UgCS boundary and summary command lifecycle in
  `GIS.scripts.ugcs_route_cli.run_route_export_command`. Both entrypoints now share argument
  parsing, local or S3 source resolution, export dispatch, canonical JSON report emission, and
  success status while retaining their independent geometry, PostGIS, CSV, manifest,
  command-option, and fail-fast policies.

- Right-sized the live ThingsBoard core and rule-engine workers from 1.5 CPU/5 GiB to 500m/3584
  MiB requests with 600m/4 GiB limits after four-day steady-state maxima of 114m CPU and 2.11
  GiB plus a 276m live rolling-startup observation. The smaller requests keep HPA sensitivity
  while the limits preserve the 3 GiB JVM heap and lifecycle headroom. Reduced the primary
  InfluxDB budget to 500m/2 GiB requests and 600m/2400 MiB limits after eight-day maxima of
  108m and 678 MiB, retaining its 1 GiB query ceiling. PostgreSQL and Kafka remain unchanged
  because their observed peaks require their own stateful sizing review. The live native-stack
  validator now requires Burstable QoS only for the two tuned Java workers and retains
  Guaranteed QoS enforcement for every other native component.

- Replaced repeated ElementTree KMZ parser construction with
  `GIS.kmz.kmz_command.build_kmz_argument_parser`. The block-label, sensor/block, sensor-label,
  normalization, and presentation commands now share parser creation plus input/output options
  while retaining their command-specific arguments, default paths, execution, and reporting.

- Centralized ordered path parsing and validation dispatch for the INI and Nginx development
  gates in `scripts.dev.path_validation`. The concrete validators retain their independent
  parsing, external-tool, and diagnostic policy, while both command entrypoints now accept one
  or more paths and propagate validator failures through the same lifecycle.

- Reused `scripts.time_helpers.parse_aware_rfc3339_utc` across packaged Dragino mutation,
  ChirpStack event freshness, RF-extension evidence, local-archive cutover and temporary-file
  confirmation, and EM300-DI audit readers. Invalid or naive evidence still fails closed, the
  cutover keeps its operator-specific missing-timezone diagnostic, and intentionally
  naive-compatible or standalone ConfigMap parsers remain local.

- Centralized timezone-aware RFC 3339 rendering in `scripts.time_helpers`. ChirpStack fleet,
  RF, history, cutover, replay, Influx replication, and sensor-ingestion reports now share the
  offset-preserving formatter, and the private sensor-backfill facade is retired. Standalone
  ConfigMap commands retain colocated rendering because their deployed source sets do not
  include the shared package.

- Centralized Unix-millisecond RFC 3339 rendering in `scripts.time_helpers`. ChirpStack frame
  reports and the EM300-DI audit plus PurpleAir Influx query windows now use the shared
  millisecond-precision owner; the history module retains its optional public facade and exact
  legacy automatic precision without retaining another datetime conversion.

- Centralized whole-second UTC `Z` timestamps in `scripts.time_helpers`. Failure-alert
  observation and delivery audits, direct-ODM retry audits, and local catalog records now
  select second precision from the shared owner while retaining full-precision defaults,
  explicit observation overrides, and their existing persisted field formats; the redundant
  map-validation timestamp facade and private workflow renderers are retired.

- Finished compatible JSON-report command-runner adoption in ChirpStack integration
  synchronization, ATMOS InfluxDB backfill, and the ThingsBoard public-transport audit. The
  commands retain exact secret resolution, guarded mutation, handled network and local errors,
  durable output, and the public audit's post-report unresolved diagnostic.

- Reused the shared JSON-report command lifecycle across Milesight fleet reliability, profile
  synchronization, status probing, history probing, and local-history verification. The five
  commands retain their dry-run paths, target selection, resume behavior, handled gRPC and
  local failures, durable report paths, and operation-specific completeness status.

- Centralized JSON-report command execution in `scripts.json_helpers`. The Apogee UV, EM500
  history-integrity, RF, and DR2-extension runtime audits now share expected-failure rendering,
  canonical report emission, and optional post-emission status selection while retaining their
  command-specific collection, handled exception types, artifact paths, and completeness
  policy.

- Required Kubernetes' terminal `Failed=True` Job condition for Prometheus CronJob run-failure
  alerts, preventing a failed Pod followed by an active or successful retry from being retained
  across the five-minute kube-state-metrics continuity window and generating false failure and
  recovery email.

- Mirrored the `alpine/k8s:1.34.9` multi-platform image into the IHV project registry without
  changing its upstream digest. The Dagster run-pod health CronJob now uses that immutable
  project-registry reference with `IfNotPresent`, avoiding a Docker Hub dependency on every
  scheduled run while retaining exact amd64 and arm64 image contents.

- Kept CronJob failure warnings continuous across five-minute kube-state-metrics gaps so one
  unchanged failed Job cannot rearm its Prometheus email. The shared sender now archives every
  enabled-owner message as UUID-keyed `prepared` and `smtp-accepted` PostgreSQL events, retries
  accepted updates through its durable transition-state outbox, and includes a credential-safe
  JSONL audit query.

- Deployed the external Mac Studio cluster monitor's 420-second Prometheus email-bridge
  freshness threshold over UniFi Teleport, reloaded its 60-second LaunchAgent, and verified a
  healthy live observation. Documented the deployer's host and tunnel-bind overrides for
  systems where another VPN masks UniFi hostname resolution.

- Restored direct Mypy coverage for the Field Capture and sensor-ingestion PostgreSQL migration
  entrypoints. The development environment now declares maintained `psycopg2` stubs, and the
  shared map environment readers accept runtime-specific exception classes through a concrete
  exception-type contract without invalid generic defaults or import suppressions.

- Centralized private/public Field Capture media playback fulfillment at its existing direct
  owners. `media_records` now shares access-scoped query execution and row projection,
  `media_service` shares completed-upload validation and S3 signing, and `api_http` shares the
  404/409 mapping plus download response; owner/public SQL predicates and authenticated/public
  endpoints remain explicit while three duplicated fulfillment stages are retired.

- Centralized source-neutral file-level GPS metadata in `gps_metadata_summary`. Embedded media
  and sidecar ingestion now share parsed state, point count/endpoints, optional reasons, and
  altitude provenance while retaining their independent full-result and bounded-sampling point
  serialization plus source-specific extraction and parsing; the sidecar-local summary builder
  is retired.

- Centralized optional ThingsBoard data-key post-processing state in
  `thingsboard_datasource_payloads`. PurpleAir, Weather Station, and GDD retain their series
  specifications, script bodies, labels, axes, units, and layout policy while one owner keeps
  `usePostProcessing` aligned with `postFuncBody` and removes stale cloned scripts from direct
  telemetry reads; four generator-local mutation flows are retired.

- Centralized one-container rclone transfer Job assembly in
  `map.ingestion.kubernetes_rclone_container`. Direct ODM source/workspace transfers and I360
  source/publication stages retain their names, labels, scripts, resources, PVCs, validation,
  and node-selection policy while sharing the 12-hour Job envelope and generated configuration
  volume; the multi-container full-resolution COG path remains distinct.

- Centralized map-service migration bootstrapping in `map.postgres_runtime`. Field Capture and
  sensor ingestion retain their distinct environment settings, repository constructors,
  schemas, and module entrypoints while sharing nested PostgreSQL selection plus the
  established initialize/always-close lifecycle; the two duplicated migration `main` functions
  are retired.

- Centralized delivery-validation CLI parsing in `scripts.send_k8s_failure_alert`. The archive
  watchdog, external cluster monitor, and Prometheus bridge retain their established flag
  spelling, help text, configuration, and delivery policy while sharing one boolean-action
  parser; the three duplicated monitor-local argument parsers are retired.

- Consolidated compact and expanded ExifTool GPS pass execution. Direct command builders and
  text parsers retain their distinct policies while one runtime path owns bounded execution,
  usable-output selection, and sampling dispatch; the two duplicated private pass runners are
  retired.

- Consolidated InfluxDB measurement tag schema queries. Key and value discovery retain their
  explicit Flux functions and tag arguments while sharing bucket/measurement/window rendering,
  authenticated transport, and annotated-CSV parsing; the two unused public query helpers are
  retired.

- Centralized exact required environment-value validation in `scripts.environment`. ChirpStack
  integration/archive/reconciliation, Influx recovery, and sensor-report merge commands now
  share missing-value errors while preserving secret, DSN, hash, and username bytes; the
  overlapping integration-secret and reconciliation-job helpers are retired.

- Centralized the EM500-CO2 fleet projection in `milesight_reliability_policy` and the
  ThingsBoard device-info name index on `DeviceSnapshot`. Status, history, RF, DR2, and
  calibration consumers now reuse those direct owners without local fleet filters or repeated
  snapshot comprehensions; the status command's unused `CO2_TARGETS` export is retired.

- Centralized GIS sensor-sheet command orchestration in `GIS.scripts.sensor_sheet_command`.
  Sensor-sheet enrichment and device/block mapping now share maintained sensor CSV and
  ThingsBoard defaults, page-size/output arguments, expected HTTP/filesystem/validation
  failures, and exit status while retaining independent enrichment, mapping, and output policy.

- Centralized sensor-repository historical-window query scoping. Row-count and range-metadata
  readers now share the half-open observation window, Influx provenance predicate, optional
  device filter, parameter order, and row fetch while retaining independent projections and
  result normalization.

- Centralized ElementTree-based KMZ command orchestration in `GIS.kmz.kmz_command`.
  Block-label, normalization, presentation, sensor/block, and sensor-label commands now share
  input/output flags, expected filesystem/archive/XML failures, exit status, and ordered
  terminal emission while retaining their independent mutations, extra options, result types,
  and exact messages.

- Centralized ThingsBoard dashboard mutation command orchestration in
  `thingsboard_dashboard_command`. Multi-import and rename-by-current-title commands retain
  their independent selection policy, result shapes, ID safeguards, and exact operator lines
  while sharing config/page/layout/output flags, HTTP status/reason/body errors, result
  emission, and canonical JSON writes.

- Centralized ThingsBoard rule-chain command orchestration in `thingsboard_rule_chain_command`.
  The ATMOS normalizer and sensor sanitizer retain their independent tenant test inputs and
  validation, graph planners, and exact messages while sharing credentials/snapshot/apply
  arguments, authenticated session setup, test-result JSON, reconciliation dispatch, and
  terminal status selection.

- Consolidated the separate ThingsBoard summary and cross-service variable inventory command
  owners in `dashboard.inventory_command`. InfluxDB and ThingsBoard probes now share
  configuration arguments, parsing, expected collection failures, canonical JSON, and output
  dispatch through declarative command factories while retaining service-specific collectors,
  summaries, Markdown, and domain flags; the two narrower command modules are retired.

- Centralized normalized environment-driven backend selection in `yolo.cvat_shim_support`. SAM3
  and YOLO26 now declare their independent environment names, defaults, constructors, and exact
  unknown-value errors to one shared factory while retaining model-specific inference.

- Extended `tests.thingsboard_test_support` with strict exported-dashboard widget selectors.
  Block GDD, weather-station GDD, and weather-station regressions now share
  configuration/widget shape validation and stable ID/title lookup without sharing
  dashboard-specific assertions.

- Stopped the overnight Prometheus alert cascade at its three observed sources. The native
  Kafka quorum now has 10-second controller election, election-backoff, and request windows
  plus a 30-second follower fetch window for its geographically distributed voters; CronJob
  failure recording excludes active retries and Jobs that eventually complete; and the InfluxDB
  watchdog runs seven minutes after metadata snapshot creation instead of racing a
  not-yet-written verification marker.

- Centralized compact unsigned JWT fixtures in `tests/jwt_test_support.py`. Dagster run-pod
  freshness and shell-runtime tests now share URL-safe header/claims encoding without
  duplicating test-local token builders or coupling their separate health scenarios.

- Centralized local file-backed alert setup and temporary JSON diagnostic dispatch in
  `scripts.send_k8s_failure_alert`. The Mac archive watchdog and external cluster monitor keep
  their independent notification modes, identities, state paths, and health policies without
  duplicating recovery environment or details-file lifecycle mechanics.

- Consolidated positive numeric environment parsing in `scripts.environment`. Public integer
  and float readers retain their typed conversion behavior while sharing environment/default
  selection, optional blank fallback, and strict-greater-than-zero validation.

- Centralized UgCS route CLI plumbing in `GIS.scripts.ugcs_route_cli`. Boundary KML and summary
  CSV commands now share parser composition, argument-to-source loading, empty-source errors,
  and canonical JSON report emission while retaining command-specific options and artifacts.

- Centralized required-field checks in `map.ingestion.contract_validation`. Dataset and
  operator-note validation now share ordered missing/falsey-field detection while retaining
  their independent field lists, record types, schema-specific rules, and exact diagnostics.

- Centralized ChirpStack integration synchronization command plumbing. InfluxDB token and
  Postgres HTTP integration commands now share dry-run arguments, exact secret lookup,
  authenticated client construction, handled operator errors, and canonical JSON reporting
  while retaining their independent preflight, mutation, verification, and rollback policies.

## 2026-08-28

- Consolidated sorted-report media/sidecar pairing in `metadata_report_files`. The explicit
  directional functions now share relative-parent and stem normalization, deterministic
  extension casing/order, prefix construction, and candidate membership checks.

- Centralized NOAA KSTS hourly fallback aggregation. Temperature and humidity retain their
  source-specific conversions and physical bounds while sharing date validation, day/hour
  bucketing, duplicate-report averaging, and equal weighting across represented hours.

- Consolidated soil and CO2 KSTS fallback projection in `dashboard.thingsboard.block_gdd`. Both
  public builders retain their explicit offset constants while sharing finite-value filtering
  and per-day offset application.

- Added repository-wide comma-separated environment parsing to `scripts.environment`.
  Prometheus namespaces, ChirpStack archive topics and replay sinks, sensor-reconciliation
  selections, Field Capture origins, and Dagster node exclusions now share trimming, empty-item
  removal, caller-controlled blank/default selection, and opt-in stable de-duplication;
  isolated runtime images stage the shared owner explicitly.

- Moved the generated rclone configuration volume and `/config/rclone` mount into
  `map.ingestion.kubernetes_rclone_container`. Direct ODM, full-resolution COG, and I360
  transfer Jobs now reuse the same image, credential, bootstrap, mount, and `emptyDir` contract
  while retaining their independent workspace volumes, resources, and stage commands.

- Centralized finite-float normalization in `dashboard.numeric_values`. PurpleAir comparison,
  block and hybrid GDD, NOAA KSTS archive/gap recovery, and Weather.gov telemetry adapters now
  share bool rejection, numeric coercion, finiteness, and optional inclusive bounds while
  retaining source-specific shape and physical-range policy. The Weather.gov ConfigMap stages
  the new direct dependency explicitly.

- Shared ThingsBoard frame-counter reads across ChirpStack reconciliation workflows.
  `sensor_store_parity.read_thingsboard_frames` now owns the telemetry SQL, typed counter
  decoding, and optional missing-key filter used by Postgres payload repair, including bounded
  inner-partition pruning.

- Routed ChirpStack recovery-query timestamps through the canonical
  `scripts.time_helpers.parse_aware_rfc3339_utc` owner. The history module retains its public
  Unix-second adapter and vendor query encoding without maintaining a private ISO-8601 parser.

- Centralized Dagster per-set discovery outputs and partial-report persistence in
  `map.ingestion.dagster_parallel_report_sets`. Sorted metadata and unsorted intake jobs now
  share stable dynamic mapping, run-isolated artifact paths, JSON writes, and lifecycle logging
  while retaining independent configuration, discovery, report, merge, and publication policy.

- Routed sensor backfill report-part loading through the canonical
  `scripts.json_helpers.load_json_object` owner. The in-cluster merger now shares object-shape
  validation with other repository report consumers while retaining its contiguity and
  persisted-parity policy.

- Routed S3 operation-lock ordering and lease expiry through the canonical
  `scripts.time_helpers.parse_aware_rfc3339_utc` owner. The queued lease keeps its existing
  fail-closed handling for malformed expiry candidates without maintaining a private parser.

- Centralized structured failure-alert dispatch in `scripts.send_k8s_failure_alert`. The
  Prometheus bridge, ChirpStack dead-man, Mac archive watchdog, and external cluster monitor
  now submit one typed `AlertTransition` request instead of rebuilding the sender's internal
  CLI arguments, while the shell command and transition behavior remain unchanged.

- Centralized credential-free ChirpStack reconciliation assertions. EM300-DI, EM500-PP, and
  EM500-CO2 evidence tests now share recursive nested-key inspection with consistent failure
  diagnostics while retaining their artifact-specific forbidden-key policies.

- Centralized the recording embedded-GPS test loader shared by sorted and unsorted map media
  reports. Five cache, extraction, and limit regressions now reuse one stable H4 fixture owner,
  while scenario-specific GPS behaviors remain local to their tests.

- Centralized operational environment parsing in `scripts.environment`. The Mac archive
  watchdog, external cluster monitor, ChirpStack deadman, Prometheus query owner, and email
  bridge now share stripped/default text, required text, positive integer, and positive float
  parsing instead of retaining private copies. Prometheus keeps its historical blank-as-default
  behavior explicitly, strict consumers still reject blank numeric settings, and the generated
  failure-logging ConfigMap is synchronized again, including the previously committed
  self-alert filtering and recovery-debounce bridge logic.

- Stopped continuing Prometheus mail from recovered CronJob failures and transient
  near-deadline diagnostics. Run-failure alerts now fire only when the newest failure remains
  later than the CronJob's last success for two minutes, while near-deadline series remain
  queryable without email delivery. The bridge, archive dead-man, Dagster run-pod checker, and
  CVAT import autoscaler now avoid the three nodes that produced the live container-runtime,
  network, startup, and terminal-phase failures; muted reconciliation cleared obsolete alert
  state before notification delivery was restored.

- Stopped Prometheus email recursion and per-Job near-deadline churn. The namespace bridge now
  excludes alerts about itself, near-deadline rules aggregate by CronJob and omit the bridge,
  and its active/freshness windows are 360/420 seconds after a live remote-node Job needed 285
  seconds to reach completion. The external installer uses the same 420-second threshold and
  still requires two failures and three recoveries before direct mail.

- Audited all 434,923 S3 delete markers created after the Mac Studio nightly upload became
  delete-enabled. Classified moves, exact live duplicates, intentional sorted corrections, and
  temporary metadata separately from 292 Studio-sync-attributed objects that were truly absent.
  Restored and independently verified all 292 objects and 6,806,406,263 bytes without reviving
  moved keys. A separate 47-photo deletion batch outside the recorded Studio run was restored
  at operator direction and independently verified; across both sets, 339 objects and
  7,041,639,549 bytes are live again. Restored and content-verified those same 339 objects in
  both Studio backup trees without overwriting local conflicts. Changed the version-controlled
  nightly wrapper to additive copy-only uploads, proved the installed wrapper uses copy for
  both upload roots, and reloaded the 02:00 nightly and 15-minute local-mirror LaunchAgents
  without starting an unexpected transfer.

- Replaced IHV's legacy VS Code `python.defaultInterpreterPath` with explicit Python
  Environments projects for the repository root and `map`. Environment discovery now searches
  the root `.venv` and `map/.venv`, while validation prevents the removed fallback from
  returning; global settings and the four peer workspaces remain free of the IHV interpreter.

- Repaired the live ChirpStack watchdog read plan after the 4.1-million-row event table
  retained pre-migration statistics and ignored its partial heartbeat index. A manual
  statistics refresh reduced the lookup from a 9,287-row scan to a three-buffer index read in
  0.079 ms; schema initialization now analyzes after index creation and lowers the table's
  auto-analyze scale factor to one percent.

- Migrated the 25 live IHV CronJobs and CephFS checks to namespace-owned Prometheus rules with
  consistent team, namespace, severity, and runbook labels. `ihv-prometheus-alert-email` now
  delivers firing and recovery transitions across `ihv-cenic` and `nrp-thingsboard`, while
  CronJob run failures aggregate to one warning per CronJob and legacy SMTP paths remain active
  only for state/S3 evidence with notifications suppressed. An independent Mac Studio
  LaunchAgent monitors Prometheus, Alertmanager, IHV rule evaluation, and email-bridge
  freshness. Live validation caught a real node-eviction outage, fired and recovered the
  180-second dead-man stale alert through the bridge, and exposed transient missing-series
  reads during recovery. The bridge now requires three consecutive absent observations before
  recovery delivery, while CronJob aggregation and persisted state suppress repeat failures.

- Added Sony A7CR unsorted-intake support with iPhone/glasses-style still-image sorting,
  embedded camera timestamps, and same-stem `.ARW`/`.HIF` pairing. Immutable Dagster image
  `sha256:bfb2759ac33273f0836972eedff56148f60bfb2d152e61459c361ba2314be538` completed live
  report run `57aa6a50-7447-49d4-975a-48bb0268194d`: all 426 A7CR objects became 213 paired
  sets dated from embedded Sony `ILCE-7CR` metadata. All 213 remain in review because the files
  contain no GPS. HEIC/HEIF embedded-metadata eligibility also recovered the coordinate in
  glasses photo 4483, moving that set to ready in block Cc; the glasses report now has 24
  GPS-positive and 653 GPS-missing sets.

- Quarantined the four logical I360 LRV-only report entries as eight exact physical objects
  totaling 10,334,401,456 bytes under `IHV_UPLOAD/_quarantine/I360/`. The move was applied to
  S3 and both backup-Mac mirrors in a controlled uploader/bisync window; the restarted bisync
  and pre-upload reconciliation completed successfully. The regenerated report reduced I360
  from 68 to 64 sets and its review count from 28 to 24, while all eight source keys remain
  absent and all eight quarantine keys retain their original sizes.

- Traced the four M3M `.nvme-before-external-20260728T004241Z` trees to the backup Mac's
  one-time external-authoritative bisync initialization, which preserved files displaced from
  the NVMe volume. The four complete flight sets contain 10,036 objects and 98,609,035,884
  bytes. Each has a continuous capture sequence, all five expected images per capture, the four
  expected PPK sidecars, and one valid MRK GPS row per capture. Removed the suffix from every
  object on S3 and both backup-Mac mirrors without collisions; versioned S3 recovery remains
  available, backup bisync completed successfully, and the normal nightly uploader passed
  pre-upload reconciliation before starting its upload stage.

- Explained the four quarantined I360 LRV-only report rows: three canonical `.lrv` objects
  formed three capture rows, while five exact 1-GiB Nextcloud `.lrv-chunking-*` temporary parts
  fell back to one common parent-group row, yielding four logical rows but eight physical
  objects. Their canonical LRVs are absent but complete INSV masters remain; the temporary
  parts are not classified as confirmed orphans without a stable follow-up observation. Audited
  glasses GPS chronology as a 23-set July 23 cluster interrupted by one no-GPS set plus one
  isolated GPS-positive August 5 HEIC, rather than 24 coordinates broadly interspersed across
  the 677 glasses sets.

- Isolated exact Nextcloud `-chunking-<transfer-id>-<count>-<index>` temporary parts from
  unsorted intake reports, S3 uploads, and backup-Mac external-to-NVMe bisync. A separate
  read-only watchdog audit now requires files to be at least 24 hours old and unchanged in
  path, size, and nanosecond mtime across observations at least six hours apart before calling
  them orphan candidates; it defers behind a live nightly uploader or local bisync and rejects
  stale uploader state with a dead PID. The Studio's nightly upload and bisync now share a
  crash-safe kernel lock, while upload and sorted/unsorted report inventory share a
  token-specific S3 queue that waits and releases automatically. After Nextcloud sync stopped,
  a clean locked observation recorded eight aged parts in six transfer groups: two groups have
  complete MP4 counterparts and four do not. All eight remain unconfirmed until the required
  unchanged follow-up observation, and the audit did not open, move, or delete media. Immutable
  Dagster image `sha256:b4d3fe349ca93e82a30222f4f151089cc12b14eac80ff820e960c2d8669c4691`
  completed live report run `f60f679c-f1d8-441c-a5be-926a8435ed4d`: all 1,174 set and
  sorting-status results remained unchanged while the object count dropped by exactly eight to
  244,709. No `-chunking-` path remains in the full report or its JSON, CSV, and Markdown
  review-table artifacts, and the S3 operation queue was empty after publication.

## 2026-08-27

- Replaced the Prometheus email bridge's cluster-wide active-alert download with a narrowly
  scoped firing-IHV PromQL query. The bridge retries transient query failures three times,
  requires three consecutive failed scheduled polls before sending an API-outage transition,
  and consults the scoped rule endpoint only when needed to retain annotation-rich alert
  reasons. The deployed query returned zero current IHV firing series instead of downloading
  the 5,068-alert cluster payload, and its first three scheduled jobs completed successfully in
  42, 23, and 36 seconds with no persisted fetch-failure streak.

- Deployed the sorted-lineage-marker exclusions to the backup Mac through UniFi Teleport and
  completed its guarded dry run, pre-upload reconciliation, raw mirror, and delete-enabled
  sorted mirror. A deferred live APFS repair restored the external volume before reconciliation
  moved 9,225 files out of three retired local sorted prefixes; those Cd, H5, and OFFICE
  prefixes remain empty in S3. The nightly upload completed at `2026-08-27T11:21:59Z`, while
  both 205-byte Ce continuation objects retained their exact pre-mirror VersionIds,
  modification times, and ETags. Nextcloud was restarted and the bisync and nightly launch
  agents were left loaded; a follow-up tracks macOS removable-volume access for the
  calendar-launched reconcile process.

## 2026-08-26

- Resolved all seven sorted-media logical sets requiring review. The guarded correction path
  now supports explicitly approved duplicate-prefix retirement only after exact source and
  retained inventory checks, direct-media subset evidence, live bucket-versioning validation,
  and an immediate pre-delete recheck; it never overwrites the retained prefix. Stable apply
  reports retain cumulative successful prefix mappings for backup reconciliation, and the
  checked-in sorted uploader excludes Dagster-owned combination and split lineage markers.
  Immutable Dagster image
  `sha256:f4c43a4ed09eec62dc0be8af65b0dc126bc7c516946d45c90ab1221581c82229` completed
  correction run `a6cc5bdc-e414-407b-a10c-f8a7647aa16f` and sorted refresh
  `c3a05da8-a015-4c64-848a-cc500e7b9ec6`. The live sorted report now has 100 of 100 sets ready,
  zero review-needed sets, zero mismatch rows, and only two accepted reciprocal Ce
  `tracked_combination` relation rows.

- Separated vineyard blocks from UgCS route boundaries throughout spatial assignment, caches,
  sorting candidates, and review-table outputs. Current report and sorter paths now query typed
  PostGIS boundaries directly and reject KMZ/KML archive paths; archive parsing remains behind
  explicit migration, inspection, and interchange commands. Immutable Dagster image
  `sha256:977735399e972381a5f4629d4c30da95420958504f64c3ffbf410e1f5868ebb0` passed the full
  validation gate and regenerated the sorted and unsorted reports in successful runs
  `6ffc7691-642d-4805-b4b0-c530afe6b7c7` and `234b2b9f-fd35-4d15-ac07-bdd9b7dda272`.

- Hardened sensor ingestion against PostgreSQL and storage stalls. Blocking writes now leave
  the async HTTP event loop through the application thread pool, process-only `/livez` is
  separate from database-backed `/readyz`, and live repository connections apply bounded
  connect, statement, and lock timeouts. The Deployment now removes an unavailable database
  worker from Service admission without using the same dependency failure to kill its process.
  Immutable image `sha256:4458c91463e9739d7d3835ea0c0a1dd966a778efd4d488f6f39be255991c4260`
  rolled out with zero restarts; both probes, the current healthy Mac heartbeat, and
  consecutive in-cluster dead-man reads passed against the new endpoint.

- Recovered Dagster direct-ODM run `a3e0261a-846c-46f4-8691-eebb82c151cb` after its original
  pod hit a container-runtime sandbox reservation collision, missing CephFS CSI registration,
  and canceled image pulls on `k8s-chase-ci-05.calit2.optiputer.net`. Deleting only the stuck
  Job-owned pod preserved the run and RWX data; its controller replacement completed on
  `k8s-chase-ci-03.calit2.optiputer.net`, and Dagster recorded `SUCCESS`.

- Centralized checked-in ThingsBoard dashboard loading, optional live-definition fetch,
  create/update payload preparation, authenticated save, and returned-ID extraction in a shared
  reconciliation owner. Import and rename/replace commands retain their independent
  title-selection, existence, exact error, result, CLI, layout, and dashboard-ID policies. The
  layout owner now narrows its three mapping inputs explicitly for static type safety.

- Extracted ThingsBoard root-rule-chain readback, dry-run/apply classification, mandatory
  recovery snapshots, and metadata mutation transport into a shared reconciliation owner. The
  ATMOS normalizer and sensor sanitizer now inject their independent graph planners while
  retaining their tenant test inputs, CLI flags, exact messages, and snapshot-before-write
  behavior. The shared REST transport now selects its timeout path explicitly, preserving
  bounded and default requests while satisfying static type checking.

- Centralized KMZ ElementTree parsing, mutation, UTF-8 serialization, payload transforms, and
  archive filtering in `GIS.kmz.kmz_io`. Five archive-maintenance commands now provide only
  their domain tree mutation while preserving sanitizer, resource-copy, archive-metadata, and
  CLI behavior; the separate minidom photo organizer retains the raw-payload writer.

- Split ChirpStack application-integration inventory, detail reads, and mutations into the
  dedicated `dashboard.chirpstack.application_integrations` owner. Integration workflows now
  import it directly without generic-client compatibility exports; the shared settings,
  channel, device, tenant, queue, and event client shrank from 398 to 185 lines while retaining
  authenticated request behavior.

- Centralized filtered ChirpStack InfluxDB/HTTP integration detail inventories plus
  authenticated create, update, and delete requests in the shared application client. Token
  synchronization, Postgres HTTP synchronization, ATMOS backfill, Apogee probing, and EM300-DI
  audit callers now use that owner directly; the two command-local transport subclasses are
  gone while filtering, ordering, verification, and rollback behavior remain unchanged.

- Finished the canonical sorted pretty JSON stdout migration for the ChirpStack integration
  synchronizers, InfluxDB operator-token rotation, and the map-ingestion entrypoint. All four
  now use `scripts.json_helpers.emit_json_report` while retaining their separate artifact-path,
  process-exit, and protocol policies.

## 2026-08-25

- Centralized tenant application and integration-kind traversal in the shared authenticated
  ChirpStack client. The InfluxDB and Postgres HTTP synchronizers now adapt that typed
  inventory while retaining their protocol-specific filtering, detail reads, ordering,
  mutation, verification, and rollback contracts.

- Centralized canonical dashboard operator-report emission in
  `scripts.json_helpers.emit_json_report`. Sixteen ChirpStack, InfluxDB, and ThingsBoard
  commands now share optional parent-creating artifact persistence and sorted pretty stdout
  while retaining their command-specific collection, mutation, checkpoint, and exit policies.

- Replaced the shared InfluxDB catch-all with direct authentication/context, JSON and
  empty-response API, and annotated-CSV Flux owners. Inventory, operator-token rotation, and
  PurpleAir provisioning now import only their required contracts, with no compatibility facade
  and with ownership coverage for the removed module.

- Split the Mac Studio archive watchdog into direct shared contracts, Compose/database checks,
  host/state checks, and CLI/alert orchestration. The standalone deployer now ships the
  complete module closure, while focused boundary coverage prevents the collector and command
  from re-exporting another owner's result or Compose/database surfaces.

- Added `dashboard.thingsboard.kafka_topic_durability_kubernetes` as the direct owner for live
  Kafka StatefulSet, broker, quorum, and topic capture plus bounded topic-config mutations. The
  reconciliation command now focuses on durable apply/rollback reports and CLI sequencing,
  without re-exporting Kubernetes effects.

- Added `dashboard.thingsboard.kafka_topic_durability_plan` as the pure owner for Kafka
  topic/config/quorum parsing, fail-closed three-broker validation, and deterministic
  complete-inventory plan hashing. The reconciliation command retains live Kubernetes capture,
  durable apply/rollback reports, mutation sequencing, and CLI behavior without re-exporting
  the policy surface.

- Reconciled the native ThingsBoard Kafka topic policy with its three-broker durability
  contract. All 17 ThingsBoard 4.3.1.3 topic-property families now create topics with
  `min.insync.replicas=2`; 246 retained overrides were updated under a hash-gated, exact
  rollback report, and live readback verifies 269 replication-factor-3 topics, 444 fully
  in-sync partitions, three KRaft voters, and no remaining override drift. Native validation
  now owns this live check and accepts stable historical non-OOM recovery restarts while still
  rejecting recent churn and OOMs.

- Closed the ThingsBoard Kafka broker-1 recovery gate after `gp-engine.hpc.okstate.edu`
  recovered and the replacement ordinal became Ready. All three KRaft voters are current with
  zero follower lag, all 422 partitions retain replication factor 3 with no under-replicated or
  offline partitions, prior broker-1 Pod and CSI attachment generations are absent, and the
  exact RWO PV has one current attachment on the broker's node. Recorded the separately
  discovered topic-level `min.insync.replicas=1` overrides for durability follow-up.

- Closed the original ThingsBoard Valkey generation's retirement gate after cluster-scoped
  kube-state-metrics showed both the old Pod UID and the exact RWO PV's `VolumeAttachment`
  absent. The original StatefulSet remains scaled to zero, the v2 replacement is Ready, and PVC
  `data-thingsboard-native-valkey-0` remains Bound and undeleted for the rollback window.

- Changed the external Mac Studio archive deadman to read the persisted heartbeat through the
  in-cluster sensor-ingestion Service and retry transient transport failures three times. This
  removes geographically variable worker-to-public-ingress TLS handshakes from the read path
  while preserving failure for exhausted reads and missing or older-than-180-second heartbeats.
  Three consecutive post-deployment Jobs succeeded across workers at UCSB, Great Plains, and
  Purdue with the external state remaining healthy.

- Changed Mac Studio application/gateway receipt freshness queries from PostgreSQL's
  transaction-stable `now()` to evaluation-time `clock_timestamp()`. A receipt committed while
  the watchdog statement starts can no longer appear fractionally newer than its comparison
  clock and trigger a false failure; regression coverage preserves strict failure for the
  missing-receipt sentinel. The watchdog was redeployed on the Mac Studio, where consecutive
  scheduled gateway checks remained healthy with nonnegative receipt ages.

- Fixed the Mac Studio nightly reconciliation payload to include
  `align_local_sorted_to_s3_contracts.py`, whose omission stopped the installed CLI during
  import before any upload began. Regression coverage now assembles the isolated installed
  payload and imports its actual module entry point instead of checking filenames alone; the
  missing owner was deployed, and the live make-up run completed reconciliation and started its
  guarded S3 upload with rclone v1.75.0.

- Hardened the Mac Studio nightly upload after an external APFS report-directory write remained
  blocked for nearly 56 hours. The wrapper now prevents disk idle with `caffeinate -m`, emits
  timestamped reconcile/upload stages, publishes owner-only state on the internal disk, and
  feeds a 15-minute reconcile deadline into the existing transition-aware Mac watchdog. The
  staged installer and watchdog deployer include the shared state, JSON, and time owners. The
  delayed upload completed successfully, the idle-volume APFS verification finished with exit
  code zero after macOS applied a deferred live repair for one compressed-file resource-fork
  xattr, bisync was restored, and the recurring watchdog passed all checks with HTTP 204
  heartbeat delivery.

## 2026-08-24

- Quarantined the failed `bak-hpc2.csub.edu` node from the ThingsBoard Valkey StatefulSet and
  the map sensor-ingestion Deployment after sustained storage/runtime stalls made Valkey
  unreachable and intermittently returned HTTP 503 from the Mac Studio dead-man heartbeat API.
  The active Valkey generation uses a fresh single-writer RWO Ceph claim while the stuck
  generation's claim remains an untouched rollback boundary; manifest tests preserve the
  service-generation selector and both scheduling guards. The live rollout restored persisted
  ThingsBoard telemetry, drained more than 2,300 durable archive deliveries without blocked
  rows, and produced a settled healthy watchdog sample on the ordinary replay worker.

- Added `map.sensor_ingestion.repository_writes` as the direct owner for raw-event and bulk
  uplink SQL persistence, source-aware conflict merging, and stored replay identity reuse. The
  repository now retains connection recovery, transactions, and read queries while composing
  the write owner without private compatibility exports.

- Added `scripts.time_helpers.utc_now_compact` as the shared filename-safe UTC owner for
  failure-log bundles, map-alignment artifacts, local archive backups, ThingsBoard backups, and
  pre-upload reconciliation. Standalone failure-logging and macOS payloads now package the
  helper explicitly; SigV4 retains its single-instant dual-format timestamp policy.

- Added `map.scripts.frontend_geojson` as the shared owner for static FeatureCollection extent
  aggregation and canonical writes. Boundary and sensor exporters retain their domain-specific
  record projection and unchanged commands without private collection builders.

- Routed the remaining identical dashboard current-UTC expressions through
  `scripts.time_helpers.utc_now_iso`. Influx token rotation, local archive install/heartbeat,
  and public-transport audit records retain their exact `Z`-suffixed timestamps with one owner.

- Routed primary-device Influx replay timestamps through the shared
  `scripts.time_helpers.parse_rfc3339_ns` owner. Line-protocol output retains exact nanosecond
  identity while the replay-local regex/parser and redundant datetime dependencies are gone.

- Added `map.sensor_ingestion.backfill_reports` as the shared schema-v1 owner for bounded
  window reports, complete producer reports, PostgreSQL range metadata, and validated
  contiguous report merges. The producer and merger CLIs retain InfluxDB/PostgreSQL access,
  file persistence, retry, and command orchestration without re-exporting report helpers.

- Added `map.sensor_ingestion.influx_history_queries` as the pure owner for bounded metadata,
  decoded-payload, and independent source-count Flux contracts. Sensor history reconstruction
  retains HTTP streaming, typed row validation, record merging, and canonical uplink
  materialization without re-exporting query builders; the isolated image already packages the
  complete sensor-ingestion package.

- Packaged `dashboard.influxdb.sensor_notebook_sources` in the isolated sensor-ingestion image
  and its Kubernetes build context. The history-backfill CLI can now import the split notebook
  runtime from the built image, and the existing dependency guard covers both packaging paths.

- Added `dashboard.chirpstack.sensor_store_payload_classification` as the pure owner for
  packet-pair canonical-value comparison, mismatch counts, redacted samples, and repair
  decisions. The live classifier retains ThingsBoard/PostgreSQL discovery, bounded reads,
  parity-drift rejection, and report assembly without re-exporting pure policy; the existing
  reconciliation image already packages the complete dashboard source tree.

- Added `dashboard.influxdb.sensor_notebook_sources` as the direct owner for verified public
  sensor device/measurement contracts, display labels, and ATMOS 41 decoding and frame
  expansion. The generic notebook runtime retains public InfluxDB configuration, bounded Flux,
  DataFrame loading, and plotting; all 13 generated notebooks now import both owners directly
  without source-contract compatibility exports.

- Added `scripts.prometheus_alert_contract` as the pure owner for stable alert-series identity,
  IHV namespace/team filtering, prior firing-state selection, and operator reason composition.
  The email bridge retains Prometheus API, SMTP, Kubernetes transition-state, outage, and CLI
  orchestration without re-exporting policy helpers; shared asset inventory and the generated
  failure-logging ConfigMap now package the direct contract.

- Added `dashboard.thingsboard.public_transport_contract` as the pure owner for procfs listener
  and PostgreSQL count parsing, Kubernetes Service normalization, and the fail-closed public
  transport cutover decision. The existing audit command now retains only live
  Kubernetes/Docker/socket collection, report persistence, and CLI failure policy without
  re-exporting the contract surface.

- Added `dashboard.chirpstack.local_archive.installation_runtime` as the direct owner for
  checked Compose and PostgreSQL execution, effective gateway MQTT configuration validation,
  credential-free status reads, and bounded live rollout waits. Installer filesystem
  mutation/rollback and cutover now consume that runtime without duplicate command wrappers,
  with behavior-level coverage preserving the safe publisher and receipt-baseline order.

- Added `dashboard.chirpstack.local_archive.delivery_sinks` as the direct owner for
  ThingsBoard, InfluxDB, and PostgreSQL HTTP configuration validation, payload delivery,
  bounded requests, and response evidence. Replay now retains queue/integration orchestration
  and loop policy; the prior delivery classes and function are no longer exported from the
  replay module.

- Replaced the aggregate local-archive repository with direct receipt and delivery-ledger
  persistence owners. Exact MQTT application/gateway commits now live in `receipt_repository`;
  leases, attempts, outcomes, frozen-boundary verification, and credential-free status reads
  live in `delivery_repository`; and `schema` owns database initialization. MQTT, replay,
  cutover, and status compose those owners without a repository compatibility module.

- Split local-archive persistence into direct PostgreSQL connection, integration, and
  receipt/delivery owners. Replay now composes the delivery ledger with credential snapshots;
  cutover composes frozen-boundary verification with guarded integration backup, deletion, and
  rollback. The prior repository integration methods and cutover persistence functions are no
  longer exported.

- Added `dashboard.chirpstack.postgres_payload_repair_plan` as the pure owner for
  PostgreSQL-authoritative key selection and matched scalar additions to ThingsBoard. The
  reconciler retains bounded reads, batched writes, retries, and its existing command surface
  without re-exporting the planning API.

- Added `dashboard.chirpstack.sensor_store_payload_reads` as the shared owner for
  ThingsBoard/PostgreSQL payload digests, frame-keyed detailed values, cross-store key aliases,
  and typed canonical scalar encoding. Parity now retains audit assembly while mismatch
  classification retains repair decisions and credential-free samples.

- Added `dashboard.chirpstack.sensor_store_frame_identity` as the shared owner for ordered
  frame identities, counter-reset-aware nearest matching, timestamp tolerance, and report
  projection. Parity, classification, and both repair directions now import it directly; the
  parity module retains ThingsBoard/PostgreSQL reads and audit assembly, and both frame readers
  reuse the existing typed integer conversion owner.

- Added `dashboard.chirpstack.thingsboard_payload_repair_plan` as the pure owner for exact
  repair records, explicit device/key selection, missing/equal/conflict classification,
  value-bound plan hashes, and redacted candidate samples. The effectful reconciler retains
  bounded reads, transactional no-overwrite writes, approval checks, and post-write re-plans
  without re-exporting the planning surface.

- Split the rolling-rainfall aggregate into direct contract, backfill, and calculated-field
  reconciliation owners. Immutable ThingsBoard payload/capacity policy and missing-only
  telemetry planning, approved writes, and readback verification are independently reusable;
  the existing CLI still composes them without compatibility exports.

- Added `map.sensor_ingestion.event_records` as the direct owner for raw-event projection,
  reconstructed historical payloads, identity lookup bounds, and pure historical/live ID
  reconciliation. The sensor repository retains connection, transaction, heartbeat-read, query,
  and write policy; the shared PostgreSQL settings protocol is explicitly read-only so both
  frozen service settings satisfy its structural type contract.

- Added `dashboard.chirpstack.local_archive.delivery_contracts` as the shared owner for leased
  replay items, device sink configuration, and pure PostgreSQL row normalization. Repository,
  replay, payload, and test consumers now import those contracts directly; `repository` retains
  only persistence and transaction policy.

- Added `dashboard.chirpstack.local_archive.installation_config` as the shared owner for local
  archive installation paths, environment rendering, and least-privilege PostgreSQL setup.
  Installer orchestration and cutover now consume that contract directly without CLI-module
  compatibility exports; the deployer continues to package the complete archive runtime.

- Split the Mac archive watchdog health-check engine into
  `dashboard.chirpstack.local_archive.watchdog_checks`. Runtime evaluation and owner-only
  observation state now have one focused owner, while `watchdog` retains configuration, command
  execution, transition alerts, heartbeat publication, and CLI orchestration; the deployer
  packages both modules.

- Extended the shared atomic JSON object writer with explicit directory/file modes, then
  migrated local failure-alert state and the Mac archive watchdog off their private temporary
  replacement flows. Alert persistence remains fail-soft, and watchdog state remains
  owner-only.

- Added `dashboard.variable_inventory_command` and migrated the InfluxDB and ThingsBoard
  variable probes to its common JSON/Markdown output and handled-failure lifecycle. Their
  credentials, domain arguments, collectors, payloads, and renderers remain service-specific.

- Added `ChirpStackDeviceClient` as the shared application/device/tenant gRPC owner used by
  history recovery and profile management. The recovery client adds only its event service, the
  manager adds only its profile service, and the EM300-DI audit reuses the tenant stub.

- Added `map.postgres_runtime.open_postgres_connection` and routed Field Capture plus sensor
  ingestion through its structural settings and UUID-registration boundary. Field Capture keeps
  its existing connection defaults, while sensor ingestion retains its application name,
  20-second timeout, and independent reconnection/transaction policy.

## 2026-08-23

- Added `map.postgres_runtime.initialize_repository` and migrated the Field Capture and
  sensor-ingestion init containers to its initialize-and-always-close lifecycle. Their
  settings, repository construction, additive schemas, failure propagation, and runtime
  packaging remain service-specific and intact.

- Added `thingsboard_inventory_command.run_inventory_cli` and routed both redacted ThingsBoard
  inventory commands through it. Credentials/page/output arguments, handled failure behavior,
  summary dispatch, and canonical JSON output are shared while each collector and summary
  policy remain independent.

- Added `run_generated_dashboard_cli` to the ThingsBoard generated-export owner and migrated
  the Weather Station and GDD composition roots to it. Their `--source`/`--output` interface,
  object-shaped JSON validation, canonical output formatting, and dashboard policies remain
  unchanged.

- Reused `ChirpStackClient.applications` in the read-only EM300-DI audit reader instead of
  constructing a second application-service stub on the same channel. Its profile and tenant
  reads, evidence shape, and secret-redaction contract remain unchanged.

- Moved `ChirpStackDeviceManager` onto the shared `ChirpStackApplicationClient` transport.
  Device, profile, and tenant operations still preserve complete resources and caller-owned
  mutation policy, while authenticated channel and application-stub construction have one
  direct owner.

- Added `dashboard.chirpstack.client.ChirpStackApplicationClient` as the shared authenticated
  channel and application-service owner for the InfluxDB-token and PostgreSQL-HTTP integration
  synchronizers. Their discovery, mutation, rollback, verification, and reporting policies
  remain local and unchanged.

- Added the shared `scripts.environment.positive_float_env` parser and removed identical
  private implementations from the Mac Studio archive watchdog and its in-cluster deadman.
  Default selection, numeric conversion failures, positive bounds, deployment bundles, and the
  generated failure-logging ConfigMap remain synchronized.

- Centralized decoded-JSON required-text validation in `scripts.json_helpers` and migrated the
  ChirpStack local-archive plus sensor-ingestion contracts off their exact private copies.
  String typing, whitespace stripping, field-specific errors, and runtime image contents remain
  unchanged.

- Added required environment-text normalization to the existing `map.environment` owner and
  migrated Field Capture plus sensor-ingestion settings to it. Both services retain their
  public configuration exception types and stripped-value behavior without private parser
  copies.

- Added the strict `scripts.time_helpers.parse_aware_rfc3339_utc` owner and routed
  primary-device replay, sensor-history backfill, and Unix-millisecond conversion through it.
  The two CLI-local window parsers are retired, timezone-less windows still fail closed, and
  the legacy lenient UTC-normalization contract remains unchanged.

- Centralized sensor-store scalar classification and equality in
  `dashboard.chirpstack.payload_scalars`, removing the duplicated private policies from both
  reconciliation directions. Boolean values remain distinct from numeric values, while integer
  and floating-point representations retain parity for no-overwrite conflict detection.

- Removed three dashboard-local RFC 3339-to-millisecond parsers and routed sensor-store parity,
  payload repair and classification, fleet-backfill admission, and Dragino materialization
  through the strict `scripts.time_helpers.rfc3339_timestamp_ms` owner. Timezone-less
  timestamps now fail closed while Flux and UTC rendering stay with their domain owners.

- Centralized timezone-qualified RFC 3339 nanosecond parsing in `scripts.time_helpers` and
  migrated the ChirpStack local archive plus sensor-ingestion HTTP, history, and persistence
  paths to that shared owner. Both immutable runtime images package the helper explicitly,
  while focused ownership guards keep the retired contract-local parser exports absent.

- Resolved the local causes of the Prometheus alert flood. Native PostgreSQL now has 12 GiB per
  pod, Kafka has 3 GiB per broker, and Kafka's startup allowance is 60 minutes for loading 422
  Ceph-backed partitions. Live rolling preserved PostgreSQL streaming and Kafka quorum with
  zero lag; adjusted working-set samples settled below 46% with no pressure or OOM events.
  During a concurrent two-hour external API outage, the email bridge now treated a successfully
  persisted outage transition as a successful poll, eliminating the redundant failed Kubernetes
  Job and warning event created every minute while retaining real state and mail-delivery
  failures. On recovery, Prometheus reported zero firing IHV alerts and the bridge durably
  recorded every affected alert plus the API itself as recovered.

## 2026-08-22

- Replaced the Weather Station rainfall card's selected-range behavior with explicit persisted
  24-hour and 10-day rolling totals while retaining interval rainfall. Both calculated fields
  use source timestamps, and all three series render in inches with consistent precision. The
  live tenant now permits 40,000 rolling points and 1,024 KiB of calculated-field state, while
  the native runtime permits the field's 1,280,044-unit TBEL argument. A hash/count-approved
  seven-day missing-only repair completed with zero readback mismatches; its frozen re-plan
  found zero remaining writes, current telemetry advances all three series together, and the
  public dashboard renders both rolling lines without browser console errors.

- Expanded the `ihv-cenic` bucket's anonymous list/get boundary from `IHV/PUBLISHED/COG/` to
  `IHV/PUBLISHED/` while retaining denied anonymous root listing, private-object reads, writes,
  and deletes.

- Closed the stale JupyterHub chart rollout gate after proving live Helm revision 26 already
  runs chart 4.4.1/JupyterHub 5.5.1 with values exactly matching `notebooks/config.yaml`. A
  warning-free server-side admission dry-run, Hub HTTP 200, ready Hub/proxy Deployments, zero
  Hub restarts, and clean schema-coercion logs passed without creating a redundant revision.

- Closed the ThingsBoard Docker-in-Docker rollback window after creating and independently
  verifying a newer native PostgreSQL backup, removing the restore helper's dependency on a
  live legacy Pod, and retiring the generation-52 legacy Deployment while retaining all six
  PVCs. Reconciled monitoring to native workloads only and revalidated PostgreSQL replication,
  Kafka quorum/lag, Guaranteed QoS, gateway health, and the canonical HTTPS route.

- Added an explicit, no-overwrite ThingsBoard-to-PostgreSQL payload repair guarded by frozen
  report hash, exact typed candidate-plan hash, and approved value count. An immutable
  in-cluster UV-A-only run wrote 120,211 missing Apogee fields in one transaction; its
  immediate re-plan and an independent classifier found all 151,373 UV-A values equal with zero
  remaining candidates or conflicts. The 14 small SE01/SE0X gaps, 67 existing conflicts, and 43
  nested PostgreSQL-only objects were intentionally left unchanged.

## 2026-08-21

- Added a read-only in-cluster classifier for the 31 retained cross-store payload-digest
  mismatches. Exact timestamp-plus-frame-counter pairing found 11 groups now equal, 15 groups
  containing 120,225 ThingsBoard-only scalar values eligible for reviewed PostgreSQL repair,
  three real value-conflict groups spanning 67 frames, and two PostgreSQL-only nested-object
  groups spanning 43 frames; it found no missing ThingsBoard scalar candidate. The live Job ran
  on immutable digest `sha256:ed8d944a375b45a90c8d7470fb8b58ff6287117d7e104ab1b769998d0d218a8f`
  without database writes or raw values in its report.

- Removed repository-owned workstation supervisors and production data-operation CLIs for map,
  MCP, ChirpStack parity, sensor backfill, and PurpleAir history. Production scans, credential
  synchronization, builds, and reconciliation now run as bounded Kubernetes Jobs with cluster
  DNS, immutable images, non-root/read-only containers, fail-closed apply approval, and runtime
  guards that reject workstation execution. The installed map LaunchAgent was unloaded and its
  plist/runtime moved to Trash. A live read-only reconciliation Job on digest
  `sha256:4183afc1114b6f519fc492f3ac37e4d60b4c9300b1358130c64726d2a1b61f1c` evaluated 10
  devices and correctly planned/wrote zero values.

- Replaced the Weather Station card's selected-window accumulation with a real ThingsBoard 4.3
  rolling 24-hour calculated field. The checked-in owner preflights the tenant's 4,000-point
  capacity, tests the TBEL sum, and reconciles `rainfall24h` with snapshot/report evidence. The
  live value exactly matched an independent 2,846-point source sum, and the public dashboard
  rendered the new rolling line in inches while preserving its saved layout.

- Completed a credential-redacted public-write and least-privilege audit across ThingsBoard,
  InfluxDB, ChirpStack, PostGIS, MCP, and the `ihv-cenic` S3 bucket. Live unauthenticated
  writes remained denied, the published Influx token remained query-only, and no live
  credential value matched a tracked file. Added dedicated QGIS and pgSTAC read roles, moved
  TiTiler and MCP's reference sync to a write-denied S3 identity, and narrowed anonymous S3
  list/get from the entire bucket to `IHV/PUBLISHED/COG/` without breaking public COG delivery.

- Added and deployed an external dead-man for the Mac Studio ChirpStack archive watchdog. Each
  local minute run now posts a bounded Bearer-authenticated heartbeat to the sensor-ingestion
  service, which stores it in PostgreSQL and exposes server-clock receipt age. A separate
  one-minute `nrp-thingsboard` CronJob owns token-only credentials, resource-scoped state RBAC,
  and deduplicated failure/recovery email when the heartbeat is unreadable or older than 180
  seconds. Live validation proved a controlled `failing` transition and scheduled recovery to
  `ok`; its active deadline was increased to 120 seconds after cold-start proof showed that 50
  seconds could expire after SMTP delivery. A partial PostgreSQL index keeps latest-heartbeat
  reads bounded as history grows. The ingestion workload is live on immutable digest
  `sha256:296913e25f26ed994e8c073d742f9af0a32f02b8071e4777dbe0c5507ffd9b85`.

- Added and live-installed a minute-level Mac Studio watchdog for the durable ChirpStack
  archive. The LaunchAgent independently transition-alerts on both broker processes, the
  persistent bridge, archive/replay processes, application and gateway receipt freshness,
  post-rollout QoS, delivery backlog count/age and blocked rows, restart-count increases, and
  host plus broker/Postgres disk use. It reuses the existing SMTP failure/recovery sender with
  owner-only local credential and state files. Two consecutive live runs passed with no service
  restarts; an actual startup failure followed by a corrected-run recovery proved the email
  path and persistent deduplication.

- Cut production ThingsBoard over from the paused, unchanged 4.2.1 Docker-in-Docker application
  to the digest-pinned native 4.3.1.3 stack. The final in-cluster restore preserved tenant
  entities and custom widget types, both Ingresses and the four audited public transports now
  select the native gateway, and direct login/API inventory, a live WebSocket, HTTPS plus MQTT
  QoS-1 ingestion, rule-chain processing, and PostgreSQL persistence passed on the production
  route. Authentik remains intentionally unimplemented. Corrected the JavaScript executor's
  Kafka ACK value to numeric `-1`, then proved remote-JS offsets advanced with zero active
  consumer lag. Resumed the durable ChirpStack replay through all three idempotent sinks and
  both scheduled reference writers. The Weather.gov collector now enforces its requested time
  window across pagination and uses bounded, paced batches instead of replaying the source's
  leaked eight-day default on every hourly run. The complete legacy application and its data
  remain intact for rollback.

- Aligned the Prometheus alert email bridge with the repository-standard, digest-pinned Python
  3.14 slim runtime, tightened its manifest regression contract, reconciled the live CronJob,
  proved a generation-2 Job completed on the reviewed digest, and restored a fully passing
  aggregate validation gate. Raised its active deadline to 120 seconds after live failures
  showed the prior limit had no margin beyond the bounded Prometheus and SMTP operations;
  generation 3 and a fresh one-off Job completed successfully.

- Added a fail-closed, read-only audit of the production ThingsBoard listeners, device-profile
  transports, exact protocol log signatures, external MQTT ports, and native gateway. Its live
  evidence resolves the cutover contract to HTTP, edge, plaintext MQTT, and CoAP while leaving
  production routing unchanged until a named maintenance window.

## 2026-08-20

- Replaced the repository's stale InfluxDB password fallback with a dedicated token carrying
  one read permission on the `ihv` bucket. Added dry-run-first, rollback-safe rotation that
  queries a fresh device timestamp, rejects write access, atomically maintains the ignored
  mode-`0600` credential, routes newly created tokens to primary-backed queries, and revokes
  the superseded authorization without changing the archive write token.

- Connected the ThingsBoard/InfluxDB Prometheus rules to the existing transition-aware SMTP
  harness. A minute CronJob now gives every firing alert series independent persistent dedupe,
  sends recovery mail, reports Prometheus API failures without clearing last-known alerts, and
  reuses the established Gmail-backed recipient configuration through a namespace-scoped
  Secret. Added an explicit live delivery-validation target.

- Added live central Prometheus monitoring for the production and staged ThingsBoard/InfluxDB
  workloads. The rules warn at 70% memory, become critical at 85%, detect OOM kills, evictions,
  and restarts, and monitor Influx query HTTP 5xx responses, compaction backlog, and scrape
  loss. Both Influx replicas are now scraped through dedicated ServiceMonitors, all 11 alert
  rules evaluate successfully, and healthy steady state has no firing alerts.

- Upgraded the primary and standby InfluxDB workloads from 2.7.4 to digest-pinned 2.7.12 while
  preserving their memory limits and raising requests to limits for Guaranteed QoS. Routed the
  minute ThingsBoard bridge query through the standby-first read proxy, capped per-query and
  total query memory after an upgrade-window OOM, and serialized storage compactions. Colocated
  metadata snapshots with the watchdog's single-node backup volume, verified the formerly
  panicking mixed-field aggregate directly on both replicas, and passed the full eight-check
  replication, snapshot, and ingest watchdog after rollout.

- Added and live-staged a native Kubernetes replacement for the nested ThingsBoard stack. A
  verified production dump was restored into three synchronous CloudNativePG instances and
  migrated from 4.2.1 to 4.3.1.3; Kafka now has three KRaft voters, while core, rule engine,
  JavaScript execution, HTTP, MQTT, and CoAP are separately accounted and independently
  autoscaled. All staged Pods have Guaranteed QoS, current application Pods have zero restarts,
  authenticated browser checks rendered all 15 dashboards and an active telemetry WebSocket,
  and a temporary device proved HTTP plus MQTT QoS-1 ingestion through persistence before being
  removed. The independent primary-backed logical backup passed archive and SHA-256
  verification. Raised each PostgreSQL replica from 6 GiB to 8 GiB after the restored database
  warmed about 6.4 GB of shared/file cache, retaining headroom for connection and query-memory
  spikes. Production routing remains on the intact Docker-in-Docker stack pending the
  documented maintenance, public-port, final-backup, and rollback gates.

- Added a Mac-local ChirpStack PostgreSQL/MQTT archive for exact application envelopes and
  gateway-level RF frames, plus a durable three-sink delivery ledger and timestamp-safe replay
  worker with locally snapshotted sink configuration. Traced gateway QoS 0 to the Kona's direct
  MQTT Forwarder, which bypasses both local Gateway Bridge services, and added a disk-backed
  QoS-1 handoff from the primary broker to a private archive broker. The live rollout proved
  fresh application and gateway rows, recovery across archive-subscriber and private-broker
  restarts, native PostgreSQL ingestion, preserved direct integrations, and zero replay
  attempts before cutover. Froze and reconciled all 335 post-rollout receipts across
  ThingsBoard, both Influx replicas, and external Postgres; repaired the six HTTP-only misses,
  backed up and removed all 33 direct integrations, enabled archive-owned replay, and proved a
  decoded FPort 3 event end to end.

- Removed the zero-replica Coder Deployment because Nautilus's age-based cleanup monitor still
  warns on the object itself. Added an idempotent `make coder-stop` path that preserves the
  three-instance PostgreSQL cluster and its bound volumes; `make coder-deploy` recreates the
  control plane when it is needed again.

- Removed two large idle reservations without weakening their active-work budgets. CVAT's
  singular 4-CPU/8-GiB import worker now scales from zero on queued work and remains present
  while RQ reports an active import. The MCP search API now performs its one-query embeddings
  on CPU, while the existing nightly batch indexer remains the only MCP GPU consumer. The
  InfluxDB primary and read standby remain always-on but return their completed recovery
  headroom; backup, reconciliation, metadata, restore-drill, and watchdog work stays isolated
  in the existing scheduled Jobs. ThingsBoard remains unchanged after nested Docker metrics
  showed that its application, PostgreSQL, and Kafka actively use about 17.8 GiB behind the
  deceptively small outer-container readings. Colocated the light MCP API with Qdrant after
  live retrieval timed out from two cross-site nodes while a control Pod reached Qdrant in 0.25
  seconds from another site, and added the missing Qdrant keyword indexes used by hierarchical
  retrieval and document replacement. Reduced the API's full-corpus BM25 refresh cadence from
  five minutes to six hours to match its nightly source updates.

- Added the token-authenticated ChirpStack HTTP sink to all 11 applications and backfilled the
  existing Postgres database from the verified Influx/ThingsBoard history. Exact reread found
  3,960,740 uplinks across 26 devices; 3,960,417 have decoded payload objects. Reconciled 992
  HTTP/Influx timestamp-offset overlaps by DevEUI and frame counter, and deployed the ingestion
  service by immutable image digest with authenticated HTTP 204 and database health proof.

- Replaced the Dragino fleet's 1,200-second reporting policy with a live-verified 30-second
  interval for ATMOS 41 and 300-second intervals for the soil-moisture, matric-potential, and
  Apogee UV nodes. Repaired the SE01 FPort 3 vendor codec for ChirpStack strict mode and added
  typed, embedded-timestamp history decoding for guarded replay.

- Resolved the reported Dagster, JupyterHub, and Qdrant maintenance alerts after the Python
  3.14 rollout. Dagster health checks now treat kubelet `context canceled` image pulls as
  recoverable retries, while retaining alerts for permanent image defects; the deployed health
  script also uses BusyBox-portable temporary-file templates. Restart jobs validate the
  Nautilus API server through the mounted cluster CA without enabling strict legacy-CA
  rejection, and live health/restart Jobs confirmed the corrected paths.

## 2026-08-19

- Audited and cleared the 2.6 GiB local `tmp/` backlog, retaining only its tracked policy
  README. Consolidated four recurring Python maintainability probes into one tested
  `scripts.dev.audit_python_maintainability` command that reports duplicate and similar
  functions, forwarding wrappers, and large-module import fan-in.

- Removed the unreferenced sensor-sheet nearest-block suggestion and GPS-sidecar truncation
  predicate, including the latter's dead public export. Existing field-specific block lookup
  and structured sidecar diagnostics remain the direct supported paths.

- Centralized the embedded-GPS, cache, and bounded-extractor settings shared by sorted metadata
  and unsorted intake reports. Both CLI adapters and both Dagster factories now translate
  through one typed owner, and `unsorted-intake` exposes the sampling, sidecar override, and
  cache flags its report contract already accepted.

- Gave the ThingsBoard and InfluxDB credential file locations one owner each. The two paths
  were previously written out at 31 command-line and module-constant sites in three
  inconsistent forms, so moving or renaming a credentials file meant editing every caller. The
  modules that already load those credentials now declare the paths, and repo-root anchored
  callers compose the same shared value.

- Gave the local map catalog a single owner for its on-disk record layout. Dataset,
  review-queue, asset, product, STAC, history, and log directories were previously spelled out
  across six modules, so a layout change had to be repeated in each one and a missed edit would
  leave reads and writes pointing at different directories. Every filesystem component now
  resolves paths through `LocalCatalogLayout`.

- Consolidated the macOS backup-volume identity guard used before destructive whole-tree
  operations. The external-mirror and IHV-UPLOAD bisync workflows now source one
  `storage/macos/volume_guards.sh` instead of carrying separate copies that could drift, and
  the installer places that guard beside the installed bisync LaunchAgent script.

- Retired the PurpleAir package's private ATMOS 41 device identity and public-assignment copy.
  The device UUID now has a single declaration on the canonical GDD daily contract, and
  dashboard provisioning publishes the comparison device through the shared ThingsBoard
  reference-device owner it already used for the PurpleAir device.

- Collapsed mirrored map-ingestion GPS and altitude variants onto parameterized owners. Sidecar
  and embedded set-level GPS summaries now share one aggregator driven by a typed evidence-kind
  describing each source's metadata key and summary key names, and the DJI SRT and MRK altitude
  parsers share one labeled-line owner after the MRK expression adopted the same named label
  and value groups.

- Consolidated local map-catalog record persistence on the shared `LocalCatalogAudit` owner.
  Dataset registration and update, review-queue rows, dataset assets, processed products, and
  STAC collections and items now use one audited JSON write that captures the replaced state,
  removing seven duplicated read-write-audit sequences.

- Replaced the unused 13-argument MCP single-chunk builder and loose callback dictionaries with
  a frozen `ChunkRecordFields` contract. Paper, code, image, and video adapters now supply
  typed source-specific values directly to the canonical batch owner, and an absence guard
  keeps the redundant public builder retired.

- Split Dragino numeric-history artifact construction from live source discovery and report
  orchestration. A direct artifact owner now manages independent worker connections, concurrent
  gzip members, canonical target-order joining, and failure cleanup; the live materializer
  retains exact-source discovery, frame lookup, hashing, invariants, and reports.

- Split PurpleAir InfluxDB authorization discovery from token creation. The public lifecycle
  now coordinates dedicated active-candidate recovery and least-privilege creation paths, while
  focused failure coverage preserves fail-closed permission, redacted-token, malformed
  response, and bounded HTTP-error behavior.

- Split single-segment UgCS route normalization from route-wide summary aggregation. The new
  direct owner decodes action, camera, altitude, waypoint, polygon, and pattern values once;
  summary counting and ordered collection now consume that typed contract without retaining a
  parallel low-level decoding path.

- Split the map frontend's previously oversized application bundle at MapLibre source-module
  boundaries without raising Vite's warning threshold. Vite now serves and emits MapLibre's
  matching upstream worker graph, uses the native Rolldown output contract, and fails builds
  when any minified JavaScript chunk or worker asset exceeds 500 kB.

- Consolidated the tracked GDD season range, exact vineyard-local bounds, timezone, day length,
  ATMOS availability, and canonical ATMOS/KSTS device identities on `gdd_daily_contract.py`.
  Dashboard timewindows, chart datasource builders, KSTS backfills, selector/comparison
  widgets, and embedded JavaScript series now consume that direct owner; regenerated GDD
  dashboard artifacts retain the same visible behavior without widget-owned policy aliases.

## 2026-08-18

- Reworked the live Weather Station dashboard into explicit `Air Temperature` and
  `Solar Radiation` comparisons. The air chart now overlays local ATMOS 41 and KSTS
  temperatures in °F; the radiation chart distinguishes ATMOS 41 broadband solar from Apogee
  SU-221 UV-A in W/m². Added a seven-day raw-versus-canonical live audit that verified both
  decoder paths and confirmed the expected wavelength-band magnitude difference.

- Replaced the Splat trainer's post-release Nerfstudio development commit with the exact commit
  behind latest stable v1.1.5. Documented and regression-tested the release-owned CUDA 11.8,
  Torch 2.1.2/cu118, torchvision 0.16.2, NumPy 1.26, and OpenCV 4.10 compatibility set so those
  older-looking GPU packages are explicit upstream constraints rather than unexplained stale
  pins.

- Upgraded every maintained standalone Python service image from 3.12.14 to current stable
  Python 3.14.7 on Debian Trixie slim, pinned to the reviewed multi-platform image digest.
  Direct CVAT shim discovery now reports the interpreter's actual major/minor version instead
  of carrying a separate hard-coded Python runtime label. Replaced the sorter's stale Debian
  AWS CLI 2.23 package, Dagster's Python-only CLI v1, and the trainer's Ubuntu package with
  checksum-pinned AWS CLI 2.36.25, and made the existing COLMAP installer select and verify the
  correct x86_64 or ARM64 archive. Split the SAM3 mirror into a Python 3.14 download init
  container and an immutable AWS CLI 2.36.25 publisher so their unrelated dependencies no
  longer share an environment. Consolidated the Dagster and sorter ExifTool builds onto one
  checksum-verifying installer and upgraded the sorter from CPAN's lagging 13.55 release to
  current upstream 13.59. Replaced that image's Debian rclone 1.60 package with a
  checksum-verified, architecture-aware install of current rclone 1.75.0. Removed Dagster's
  unnecessary GDAL compiler headers after verifying the current Rasterio wheel and GDAL runtime
  tools together on Python 3.14.

- Upgraded every maintained lightweight Kubernetes Python job from 3.12.14 to current stable
  Python 3.14.7 on Alpine 3.24 and pinned the shared multi-platform image by digest. Removed
  the standalone MCP and Qdrant restart manifests after confirming their newer canonical
  deployment manifests already own those resources and the failure-logging integration.
  Reconciled all six live CronJobs, read back the shared digest from each, and ran an
  exact-image cluster smoke that reported Python 3.14.7 while Qdrant remained ready.

- Replaced the three custom JupyterHub profiles' mutable `latest` deployments and smoke checks
  with the exact YOLO, SAM3, and Nerfstudio artifacts already published and package-validated.
  Regression coverage now treats the production profile as the image owner and requires every
  smoke Pod to use the same digest. Patched those values into the live Helm Secret and
  completed the detach-safe Hub restart; the replacement Hub is ready and the public endpoint
  returns its expected redirect. The source remains prepared for current chart 4.4.1 while the
  live chart remains at 4.3.3 because the cluster utilization admission policy rejects
  Deployment updates.

- Removed the duplicate CPU MCP Kubernetes stack and its mutable Docker Hub `latest` image.
  Deployment documentation and validation now point only to the canonical, live GPU manifest
  and its immutable repo-built image, while local CPU execution remains available through the
  existing development entrypoints.

- Upgraded the root and production map Node.js contract from 24.19.0 to current stable 26.7.0
  at its exact multi-platform image digest, retained current npm 12.0.2, and added the root
  `.nvmrc`, tracked root lockfile, and package-engine metadata. Consolidated MapLibre onto the
  locked 6.4.1 module by removing the separate 5.24.0 CDN scripts, styles, and browser global.
  Updated the CILogon release gate to Better Auth 1.7.1's core social sign-in route and added
  one tested callback adapter so the externally requested CILogon URI remains stable. Published
  and rolled out frontend digest
  `sha256:ef60fd8cacc40d3abb8ab3c67a7cbcd93a3f782e9687a37f4d25b22d5c135d12` and auth digest
  `sha256:e510a9a1b02721a3478633b6e975e071ba92568d259cf4cf7a24a176e0148e17`; both deployments
  are ready, the public health endpoint returns HTTP 200, and the adapter redirects the
  requested OAuth callback to Better Auth's core HTTPS callback. The release gate still reports
  the existing external blocker until CILogon support registers the requested URI.

- Updated boto3/botocore to 1.43.74 across the root and isolated Dagster developer
  environments, field-capture and Dagster images, and the SAM3/YOLO notebook build and
  environment checks.

- Updated the map's shared Better Auth client/server dependency to 1.7.1 and MapLibre GL to
  6.4.1. Both package trees now report no outdated packages or production audit findings; the
  auth tests, frontend type check, and production build pass on the refreshed locks.

- Upgraded the standalone namespace-scoped Nuclio release from chart 0.22.6 / application
  1.16.6 to current chart 0.23.5 / application 1.17.5. Overrode its active Kaniko/GitLab helper
  path with reviewed curl 8.21.0, AWS CLI 2.36.25, BusyBox 1.37.0, and Kaniko 1.24.0 images,
  and consolidated the deployer's duplicated service-account/RBAC reconciliation into one
  owner. Revision 5 is live with both deployments available and the dashboard `/healthz` probe
  returning HTTP 200 from inside the namespace.

- The Splat image-release workflow was temporarily updated to newer GitHub Actions before being
  retired on 2026-09-03. All maintained Splat images now use the repository's in-cluster
  Kaniko-to-archive-to-Skopeo helper. Actionlint 1.7.12 remains part of the documented
  developer prerequisites and `make lint` so any future tracked workflow receives semantic
  validation.

- Upgraded both the local compose server and immutable map frontend build from NGINX 1.29.4
  mainline to current stable NGINX 1.30.4 on Alpine 3.24, pinned to the reviewed upstream
  multi-architecture digest. The frontend build stage now upgrades the Node base's bundled npm
  11.17.0 to current stable npm 12.0.2 before installing the locked application graph.
  Published and rolled out the rebuilt frontend at immutable digest
  `sha256:ea75598b9ec3ff8d4b2a463bc44c99d34b9863b1ae0e6312ea481719166d46f7`; the running Pod
  retained that exact digest and the public map endpoint returned HTTP 200 from NGINX 1.30.4.

- Upgraded Splat's Git clone helper from Git 2.52.0 to stable 2.54.0 and moved its immutable
  multi-architecture image reference into the shared Kubernetes runtime-image owner consumed by
  every Splat, map, and CVAT caller of the common build-job templates. Upgraded the retained
  PVC inspection pod from Ubuntu 22.04 to the current Ubuntu 26.04 LTS image, also pinned by
  multi-architecture digest.

- Consolidated CVAT's duplicated Kubernetes HTTP smoke runtime on the shared
  `scripts/k8s_runtime_images.sh` owner and upgraded its immutable default from curl 8.10.1 to
  current stable curl 8.21.0. Both the full CVAT health check and YOLO26 activation discovery
  now consume the same overrideable, digest-pinned image reference.

- Upgraded the Splat reconstruction runner from the 2023 COLMAP image to stable COLMAP 4.0.4,
  pinning the upstream CUDA-capable base by its multi-architecture digest while retaining the
  repo-owned S3, preprocessing, reconstruction, checkpoint, and persistence layers. The newer
  Ubuntu base no longer packages AWS CLI, so the runner now installs stable AWS CLI 2.36.25
  from its checksum-pinned official archive instead of relying on a distro package. Its
  in-cluster publisher now matches the trainer's two-CPU, 60-minute bounded upload profile
  after the old 200m limit saturated while recompressing the new CUDA layers. Published the
  runner at immutable digest
  `sha256:43ef980ecfe94abfe4134d7f8dada7e9e19e09c1eed72c3278ef3345245674b3`; an exact-image
  cluster smoke reported COLMAP 4.0.4 with CUDA, AWS CLI 2.36.25, PyYAML 6.0.3, a clean Python
  dependency graph, and all repo-owned helpers on an NVIDIA GeForce GTX 1080 Ti.

- Upgraded the field-capture GPU transcription runtime from PyTorch 2.6 to stable PyTorch
  2.13.0 on CUDA 12.6, pinned the base by digest, and replaced its floating NeMo Git checkout
  with stable NeMo Toolkit 3.0.0 plus PEFT 0.20.0. The image now installs application packages
  into a dedicated virtual environment that links only the base's large Torch/CUDA
  distributions, upgrades pip and Setuptools explicitly, excludes unrelated base development
  tools from the application graph, and rejects inconsistent installed dependencies during its
  build. Hugging Face Hub is aligned with the shared 1.28.0 runtime, and the obsolete Git
  client was removed with the development-branch dependency. The field-capture build wrapper
  now allows two hours for large CUDA archive publication instead of misreporting the shared
  20-minute wait as a build failure, while its shared train-image publisher template gives each
  reusable upload attempt 60 minutes instead of restarting a healthy large-layer transfer after
  30 minutes. Published the result as immutable digest
  `sha256:6ec8c81dc3da64f6e6ac7adb6dc048a6fa9579e7718780b992d9204d239410fd`; an exact-image
  cluster smoke reported a clean dependency graph and imported SALM with CUDA on an NVIDIA
  GeForce GTX 1080 Ti. The parked live deployment now retains that digest at zero replicas.

- Refreshed newly released application libraries to current stable versions: lucide-react
  1.32.0 in the map frontend, Hono 4.13.3 in Better Auth, and Hugging Face Hub 1.28.0 across
  the SAM3 notebook and model-mirror runtimes. Both Node dependency graphs remain free of
  reported vulnerabilities.

- Consolidated MCP, map, Splat, CVAT, notebook, and recovery archive pushes on one immutable
  repo-owned publisher image. The shared runtime pins Skopeo 1.22.2 by upstream digest and owns
  serialized uploads, precomputed digests, bounded attempts, registry authentication, and
  terminal completion logs; build templates no longer embed divergent Skopeo loops or mutable
  third-party publisher images. Published and smoke-tested the canonical image at digest
  `sha256:43dcf60dbef1bb25d8f955571025a58eeada3c7b9dd6c191fd36a362e0f66683`.

- Raised the development HTTP/2 client floor to current stable `httpx2` 2.12.0 after resolving
  both maintained Python environments against their latest compatible graphs and upgraded their
  interpreter baseline from Python 3.12 to current stable Python 3.14.7. Added current Mypy
  2.3.1 as a declared development tool and aligned the VS Code Python Environments, Mypy, and
  Ruff extensions on the portable workspace interpreter path. Moved the dependency-incompatible
  Dagster environment from a nested root venv to its owning `map/.venv` subtree and added the
  corresponding checked-in `map/.envrc`; `make all` now discovers every tracked environment
  loader for ShellCheck. Documented the remaining older-looking transitive packages as upstream
  compatibility contracts: FastMCP 3.4 requires MCP SDK <2, Qdrant client 1.19 requires
  portalocker <4, Dagster 1.13 requires coloredlogs <=14, grpcio-health-checking <1.82, and
  Protobuf <7, while Pydantic owns the exact matching `pydantic-core` build.

- Upgraded the MCP GPU runtime from CUDA 12.3 on Ubuntu 22.04 to the newest ONNX Runtime
  GPU-compatible CUDA 12 base, CUDA 12.9.1 with cuDNN on Ubuntu 24.04. CUDA 13 remains outside
  the reviewed ONNX Runtime CUDA 12 package contract. The newer base now installs application
  packages into a dedicated virtual environment with pip 26.2.1 instead of bypassing Ubuntu's
  externally managed system-Python boundary. The then-current rootless builder helper was
  pinned while it remained in service and was superseded on 2026-09-03 by the repository's
  established Kaniko-to-archive-to-Skopeo path. Every maintained MCP image rejects an
  incompatible installed Python dependency graph during its build. The MCP publisher's caller
  wait is also bounded at two hours so large CUDA images can finish without leaving an
  apparently failed but still-running Kubernetes Job, and its model-prefetch smoke is
  explicitly CPU/thread bounded so a CPU-only builder does not emit false CUDA warnings. Its
  Skopeo stage now precomputes reusable digests, serializes layer uploads, and retries bounded
  60-minute attempts in the same pod after live parallel uploads ended with registry connection
  errors and a 30-minute attempt stopped with only 52 MB of one 2.3 GB CUDA layer left in the
  socket buffer. FastMCP's construction-time tool allowlist now bypasses request middleware
  explicitly; FastMCP 3.4 otherwise asked the HTTP access-control layer to authorize a request
  that does not exist during server startup. Published the corrected image at immutable digest
  `sha256:8a598e3e453c08e258621f650ef828b81ffbcf5e8e5622441972c43236b0d778` and synchronized
  the live GPU Deployment and nightly reference-ingest CronJob. The live image reports Python
  3.12.3, FastMCP 3.4.7, Qdrant client 1.19.0, and ONNX Runtime GPU 1.29.0 with CUDA/TensorRT
  providers; its dependency check is clean, authenticated health and search both return HTTP
  200, the persisted collection retains 13,875 points, and logs contain neither the retired
  Authlib deprecation nor a startup traceback.

- Extended the Dagster image publisher's bounded Skopeo attempt window to 30 minutes and its
  caller's overall Kubernetes Job wait to 60 minutes. Large reproducible layers can now finish
  uploading without restarting every eight minutes, while retries and completion remain
  explicitly bounded and regression-tested. Published the Python 3.12.14 runtime through that
  path and synchronized its immutable digest across Dagster run pods, webserver, and daemon.

## 2026-08-17

- Replaced floating Python slim base tags with exact current patch images: Python 3.12.14 for
  first-party services, 3.13.15 for pgSTAC migration, and 3.11.16 for compatibility-bound
  transfer Jobs, all on explicit Debian Trixie variants.

- Upgraded the map frontend and Better Auth production build images from floating Node 22 tags
  to the exact latest Node.js LTS runtime, `node:24.19.0-alpine3.24`. Added an idempotent,
  fail-closed issuer backfill for accounts created before Better Auth 1.7 made that field
  required.

- Removed the unused standalone Kubernetes Dashboard 2.7 manifest after confirming none of its
  Deployment, Service, service account, Role, or RoleBinding objects exist in the live
  namespace. The separate shared-dashboard access policy remains intact.

- Upgraded immutable processing templates to FFmpeg 8.1 and OpenDroneMap 3.6.2, including exact
  CPU and GPU image owners used by generated direct-ODM and full-resolution COG Jobs.

- Pinned Python helper Jobs and CronJobs to the reproducible latest 3.12 patch runtime,
  `python:3.12.14-alpine3.24`, including live storage, dashboard, restart, and failure-logging
  workloads.

- Consolidated restart and Bash failure-logging workloads on `alpine/k8s:1.34.9`, after a live
  capability probe confirmed its Bash, kubectl, Python, AWS CLI, curl, and jq surface. Removed
  the redundant private restart-tools Dockerfile, image builder, manifest renderer, and pull
  dependency while retaining controlled S3 failure-bundle validation.

- Upgraded the Coder control plane from the security-support 2.33 line to the current
  production-stable 2.35.4 Helm chart. Recovered the live service after its old process
  remained stuck following a PostgreSQL failover, and replaced the non-idempotent bootstrap Job
  and credential Secret with Coder's native first-user API.

- Upgraded the maintained map-serving containers to current stable releases: STAC API 6.3.1,
  TiTiler 2.2.1, GDAL 3.13.2, and unprivileged Nginx 1.29.4. Kept Compose, Kubernetes,
  frontend-build, regression, and operator-documentation pins synchronized.

- Upgraded maintained build, transfer, and validation helpers to their newest published stable
  images: Kaniko 1.24.0, Skopeo 1.22.2, Alpine 3.24, alpine/git 2.52.0, AWS CLI 2.36.25, rclone
  1.75.0, BusyBox 1.37.0, and the Python 3.12.13 Alpine 3.24 variant. Consolidated generated
  ScaleODM rclone containers on the shared current image owner and added a repository absence
  gate for the superseded helper tags. Reconciled the active CronJobs and zero-replica CVAT
  shim templates, rolled both WebDAV deployments, read back rclone 1.75.0 in each pod, and
  confirmed their protected public endpoints still return HTTP 401.

- Upgraded the YOLO JupyterHub production base from the April 2024 CUDA 12 snapshot to the
  August 17, 2026 snapshot, inherited its current Jupyter/PyTorch stack, and pinned every added
  Python package to its latest stable compatible release, including Ultralytics 8.4.121 and
  NumPy 2.4.6, the newest release accepted by the base's Numba 0.66. Removed the overlapping
  OpenCV GUI/headless install and added an absence boundary plus local/cluster Dockerfile
  parity coverage. Applied the same current snapshot and exact-package policy to SAM3, upgraded
  the wrapper to Nerfstudio 1.1.5 and JupyterHub 5.5.1, advanced the deployment command to the
  matching JupyterHub 4.4.1 chart, and moved all standard profiles from the April 2024 image
  set to August 17, 2026. Patched only those profile values into the live Helm Secret and
  refreshed the Hub through its detach-aware restart job; the public endpoint returned its
  expected login redirect afterward. The live chart remains on 4.3.3 because the cluster
  utilization admission policy currently rejects Deployment updates.

- Pinned remaining container-only production dependencies to reviewed stable releases,
  including Qdrant 1.19.0, ONNX Runtime GPU 1.29.0, PyYAML 6.0.3, and the latest Setuptools
  84.0.0 after removing the obsolete `pkg_resources` smoke import. Corrected Dockerfile
  discovery so Hadolint now checks all 20 nested Dockerfiles instead of empty stdin, with
  documented exceptions only for intentional base-snapshot and build-layer policy. Rolled the
  singleton Qdrant StatefulSet, corrected its fractional-byte memory limit, and verified that
  the `ihv_chunks` collection retained all 13,875 points across both restarts.

- Upgraded the local and Kubernetes pgSTAC migration runtime from pypgstac 0.9.11 to the latest
  stable 0.9.12 release and kept both execution paths under one regression contract. Reran the
  live migration, read back `pgstac.get_version()` as 0.9.12, and verified all seven retained
  collections through the ready STAC API.

- Added the tracked historical `CHANGELOG.md.bak` archive to explicit Markdown formatting and
  lint discovery instead of letting its backup suffix bypass `make all`.

- Expanded `make all` from curated file lists to tracked first-party Markdown, JavaScript,
  Dockerfile, PowerShell, QGIS XML, property-list template, INI, Nginx, and shell validation.
  Added executable Windows mount coverage and native `rclone` failure propagation, and fixed
  the duplicate `supervisord` section that the new configuration parser gate exposed.

- Upgraded the CVAT Helm chart, server image, SDK, and operator CLI from 2.69.0 to 2.73.0.
  Removed the obsolete incomplete-import metadata monkey patch, built and deployed the retained
  `.insv` MIME hook as immutable server digest
  `sha256:05c9753178a6f71c844be0094fa453bdaeb9507926be8577d3d6f82295c31169`, and verified the
  public version endpoint plus both persisted annotation tasks after every backend worker
  reached readiness.

- Raised maintained Python production, development, Dagster, field-capture, and CVAT-shim
  dependency floors to the latest stable registry releases. `make all` now assigns every
  Dagster test module to the isolated Protobuf-compatible environment exactly once instead of
  reporting dependency-driven skips from the general test environment.

- Upgraded the MCP runtime from FastMCP 2.14 to the supported 3.4 line, migrated public tool
  enumeration to `list_tools()`, and removed the deprecated `authlib.jose` JWT import path.

- Routed ChirpStack Apogee/EM300 and PurpleAir RFC3339-to-Unix-millisecond conversion through
  `scripts.time_helpers`, removing repeated operational timestamp arithmetic.

- Consolidated repeated GDD command-line date parsing and last-complete vineyard-day defaults
  under a shared ThingsBoard owner used by block, hybrid, and KSTS daily-summary workflows.

- Consolidated routine current-UTC report timestamps and aware RFC3339 parsing across
  ChirpStack, InfluxDB, ThingsBoard, map-ingestion, and cluster-audit workflows under
  `scripts.time_helpers`. The Dagster image and in-cluster build context now stage the shared
  dependency directly.

- Consolidated reusable InfluxDB scalar-field and identifier rendering on the shared line-
  protocol owner, removing the PurpleAir sink's local escaping stack and routing fleet backfill
  field values through the same finite/type-preserving boundary. The PurpleAir source ConfigMap
  now stages the direct shared dependency.

- Routed guarded Milesight profile synchronization through the shared ChirpStack device/profile
  manager, removing the duplicate contract-bound gRPC client while retaining exact assignment,
  empty-queue, rollback snapshot, mutation, and persisted-readback guards.

- Converted the checked-in QGIS project from local GeoPackage and memory-layer sources to
  read-only filtered PostGIS layers over the encrypted loopback connection. Restored the
  previous per-block toggles, distinct colors, marker/photo groups, alphabetically ordered
  vineyard blocks, and the bottom-drawn UGCS subgroup without duplicating geometry. The seven
  sensor-block groups now expose all 41 sensors as individually toggleable layers. Sensor
  labels use each record's friendly `label` value, block labels use the live `boundary_name`,
  and both have readable halos. Project variables provide separate shared sensor,
  vineyard-block, and UGCS label-style profiles. The project retains three web basemaps,
  contains no embedded database password or absolute local path, and has regression coverage
  for its connection, filtering, labels, colors, and layer-order contracts.

- Distinguished the indoor and outdoor Office SenseCAP CO₂ devices in the canonical GIS
  inventory, ThingsBoard entity labels, and public sensor map. Renamed the live dashboard to
  `Office CO2 Sensors` and made both chart-card titles resolve `${entityLabel}` dynamically.

- Routed bounded S3 sidecar-object downloads through the repository-wide AWS CLI byte runner,
  removing the last map-local AWS subprocess call while keeping maximum-size admission and
  replacement decoding with the sidecar transport owner.

- Consolidated Dragino primary/standby delete requests on the shared authenticated InfluxDB
  mutation transport, removing the recovery owner's local urllib POST while retaining exact
  JSON content type, timeout, ordering, response-body diagnostics, and HTTP 204 admission. The
  transport response now has one mutation-wide name with no write-only compatibility alias.

- Routed exact PurpleAir historical InfluxDB verification through the shared JSON-dialect Flux
  query and streaming CSV transport, removing its local HTTP/annotated-CSV implementation while
  preserving the verifier's 120-second timeout and domain-specific failure policy.

- Consolidated PurpleAir authorization creation on the shared authenticated InfluxDB JSON
  transport, removing its duplicate urllib request and response-validation path while retaining
  authorization-specific HTTP failure diagnostics.

- Routed Weather.gov and PurpleAir device-token telemetry through the shared ThingsBoard JSON
  transport, removing the remaining local urllib implementation while preserving the bounded
  30-second request policy. Both mounted collector packages now stage the direct transport
  dependency.

- Routed Kubernetes failure-bundle and unsorted-sorter artifacts through the canonical JSON
  writer, removed both subsystem-local writer surfaces, and staged the shared owner in the
  generated failure-logging ConfigMap. Sorter reports retain readable Unicode while failure
  bundles retain stable key ordering.

## 2026-08-16

- Routed the backup pre-upload reconciliation audit through the canonical JSON artifact writer,
  completing routine cross-subsystem two-space, newline-terminated report persistence.

- Consolidated canonical two-space, newline-terminated JSON artifact writing across GIS route
  and schedule outputs, ThingsBoard snapshots and dashboards, i360 attachments, and YOLO26
  provenance under `scripts.json_helpers.write_json`.

- Staged `scripts.json_helpers` in the isolated i360 MediaSDK Dockerfile and in-cluster build
  context after attachment report loading moved to the shared owner. Static image-contract
  coverage now prevents a green repository build from omitting that runtime dependency.

- Reused `scripts.json_helpers.write_json_object_atomically` for PurpleAir history caches and
  reconciliation reports. Both domain writers retain their active APIs and private mode while
  dropping collision-prone fixed temporary paths.

- Routed sorted-mismatch AWS subprocess execution and object-response decoding through
  `scripts.s3_cli`. The correction transport retains its bounded timeout and operation-specific
  error policy without public map-local generic runner wrappers.

- Consolidated object-shaped JSON file loading across dashboard, GIS, sorter, and storage
  workflows under `scripts.json_helpers`. Report and dashboard-source consumers retain their
  schema and recovery policy while sharing one file-decoding and top-level shape boundary.

- Consolidated token-authenticated InfluxDB JSON-dialect query construction and streaming CSV
  decoding under `dashboard.influxdb.query_transport`. Fleet backfill and primary-replica
  replay retain their Flux, timeout, row interpretation, and recovery policy without local HTTP
  stacks.

- Consolidated file-backed map-ingestion report, approval, manifest, and summary loading on
  `scripts.json_helpers`. Workflow readers now share one object-shaped JSON boundary and reject
  array or scalar documents before applying planning or mutation policy.

## 2026-08-14

- Audited and regenerated all 13 sensor notebooks against live InfluxDB device and measurement
  contracts. Added a deliberately public bucket-read-only token and query-only proxy route,
  centralized reusable source/label/ATMOS decoding logic, and verified every notebook
  top-to-bottom with non-empty live results while both public and direct writes return 403.

- Replaced the obsolete one-shot MCP paper-ingest manifest with a 04:00 Pacific direct-S3
  CronJob, durable incremental state, ordered file/folder exclusions, and the requested
  `_reference/research-papers/_datasets` exclusion. The deployed digest raises the shared
  Qdrant timeout and preserves usable pages when one PDF page has malformed font metadata; live
  verification skipped all 513 indexed PDFs with zero failures.

- Audited the relocated S3 reference trees, confirmed the old research-paper and
  sensor-reference prefixes contained only filtered macOS metadata, and removed all 90 legacy
  keys under bucket versioning. Documented why excluded Finder metadata can leave an
  empty-looking legacy prefix without being re-uploaded by the nightly backup.

- Reused canonical S3 parsing when full-resolution COG Jobs translate map source and
  destination URIs to rclone paths. The renderer retains its fixed `ihv-cenic` bucket policy
  without locally splitting S3 locations.

- Reused canonical S3 scheme, bucket, and key parsing in sorted-alignment report validation and
  pre-upload rclone report translation. Each storage adapter retains its own root and transport
  policy without locally splitting S3 URIs.

- Routed the remaining executable S3 URI construction in GIS source loading, sorter media
  localization, and map ingestion through `scripts.s3_uri`. Callers retain their copy, sync,
  retry, and report policy without reconstructing bucket/key locations locally.

- Consolidated local file identity, byte comparison, conflict-path allocation, and empty-tree
  pruning under one storage owner shared by sorted alignment and pre-upload reconciliation.
  Workflow modules retain move and audit policy without forwarding the shared helpers, and the
  installed macOS nightly payload now carries the direct owner.

- Routed sorted-mismatch correction inventories through the shared paginated S3 listing owner.
  The correction transport retains its bounded AWS CLI timeouts and operation-specific errors
  while dropping its duplicate continuation-token loop.

- Consolidated paginated raw S3 listing across UgCS source discovery, local sorted-storage
  alignment, and sorter KMZ selection under `scripts.s3_cli`. Explicit executable and profile
  inputs remain supported, and the installed macOS nightly payload carries the shared
  transport.

- Consolidated Field Capture, embedded-GPS cache, and review-action boto3 construction under a
  typed map-wide client owner. Each consumer retains its runtime policy, and Field Capture and
  Dagster image contexts now stage the shared dependency explicitly.

- Consolidated S3 URI classification, construction, and parsing under the shared operational
  owner. Map artifact, report, derivative, storage-location, and review-action consumers now
  import that contract directly, and the map-local helper module is retired.

- Consolidated EM500 Unix-millisecond report formatting in the pure history-recovery contract;
  retained-history, DR2 correlation, and RF-window owners now reuse one UTC serializer.

- Routed sorting-candidate copies and split-review shared-context reads through the canonical
  map-ingestion mapping normalizer, removing the last report-local shape guard in that seam.

- Consolidated malformed-mapping normalization across split-candidate, spatial-relation, and
  single-block grouping policy owners on `value_helpers.mapping_or_empty`, removing four
  redundant private implementations.

- Split unsorted embedded-GPS cache surfaces, direct S3 reads/writes, best-effort failures, and
  bounded client reuse from extraction coordination and record-projection tests.

- Moved review-action S3 timeout, retry, pool, path-style, and invalid-environment fallback
  coverage from copy/delete execution to the direct configuration and transport test owner.

- Split Weather.gov CronJob manifest, ConfigMap staging, and namespace importability tests from
  reference-device provisioning, historical backfill, and composition-boundary coverage.

- Split Milesight DR2 profile cloning, reconciliation, rollback, reporting-boundary, and ADR
  plugin tests from feature-payload and confirmed-rollout reliability coverage.

- Split direct sorter report surface, waypoint, position, assignment-summary, warning, and
  nearest-block helper tests from composed set-report record behavior.

- Split review-action form and editable-sheet parsing plus retired-vocabulary rejection from
  candidate mutation, safe splitting, artifact writing, and workflow-recursion tests.

- Split pure ThingsBoard-to-Influx fleet packet, source, time, point, and line policy tests
  from effectful execution, replay admission, and direct-owner source-boundary coverage.

- Split Field Capture photo-job completion, S3 key signing, and upload-parent authorization
  from Scout browsing, visibility, route, playback, and source-boundary workflow tests.

- Split sorted-metadata report module surfaces and the standalone S3 text transport contract
  from report assembly, extraction, CLI output, and preview integration tests.

- Split fixture-free live-catalog aggregate, dataset, and pgSTAC surface contracts from schema,
  audited SQL, persistence, read, and geometry-parameter integration tests.

- Split direct sorted-report reconciliation and final payload-summary coverage from fanout set
  discovery, per-set assembly, wrapper deduplication, and daily i360 grouping tests.

- Split grouped ThingsBoard layout, template-payload, and soil widget helper contracts from the
  full metric grouping and template-layout dashboard generator integration test.

- Split direct sorted-set validation/finding boundaries and cross-set relation policy from S3
  listing, extraction, report assembly, and mismatch artifact integration tests.

- Split redacted ThingsBoard dashboard summaries and Markdown rendering from authenticated
  client, REST transport, pagination, entity normalization, and inventory collection tests.

- Split compact/expanded ExifTool GPS text parsing, zero-coordinate rejection, and bounded
  downsampling from command, subprocess, LRV, timeout, and network-path runtime coverage.

- Split sorted-mismatch destination, split-candidate, and lineage-marker planning from direct
  module boundaries and S3 preflight, transport, verification, and deletion-order coverage.

- Split credential-free EM500 status, history, RF, extension, and fleet artifact assertions
  from executable probe and audit contracts into a direct reconciliation-proof suite.

- Split direct spatial-assignment API/record-owner boundaries and KML/KMZ loading from the
  broad point-to-block behavior suite into focused test owners.

- Split the immutable claimed media-job record and database-row conversion from queue
  persistence. The queue repository and worker consume the direct projection owner without
  forwarding its APIs through `media_jobs`.

- Split matched ThingsBoard row reads, packet construction, missing-point selection, and
  per-device planning reports from fleet backfill execution. The workflow consumes the direct
  source-planning owner without forwarding its APIs.

- Split fleet-window Influx frame/payload reads and exact post-write identity comparison from
  ThingsBoard-to-Influx backfill execution. The effectful workflow consumes the direct
  reconciliation owner without forwarding its APIs.

- Split Milesight DR2 pilot evidence construction from read-only fleet and profile planning.
  Guarded execution consumes the direct reporting owner, and the planner no longer forwards the
  retired report API.

- Split display-safe Scout event records, query-row projection, and media JSON normalization
  from visibility-gated SQL execution. Backend callers consume the direct projection owner,
  without forwarding record APIs through the query repository.

- Split credential-free history, reliability, fleet-delivery, and upgrade reconciliation
  artifact assertions from executable ChirpStack recovery tests into a direct proof owner.

- Split confirmed delivery correlation, stale-uplink rejection, bounded range capture, and
  their event-stream clients from history recovery into a direct live-probe test owner.

- Split guarded InfluxDB integration-token mutation, rollback, secret admission, and persisted
  no-mutation proof from the ChirpStack history-recovery tests into a direct test owner.

- Split Milesight DR2 pilot, ADR plugin, and feature-rollout regressions from the broad
  ChirpStack history-recovery test module. Both direct test owners share only the event-stream
  fakes they consume.

- Retired the aggregate MCP retrieval support module. Payload normalization, candidate records,
  BM25 payload conversion, and path-prefix policy now live with their direct owners, without
  forwarding compatibility exports.

- Split environment-backed embedding runtime configuration from FastEmbed execution and cache
  recovery. Indexers and the MCP server import the direct config owner, while the adapter
  exposes only model creation and one-shot embedding.

- Moved generic score normalization from BM25 into the direct retrieval-ranking owner. BM25 now
  exposes only its document and index contracts, with tokenization private and no forwarding
  API.

- Split live InfluxDB bucket/measurement collection and console summary rendering from the
  package command. The stable CLI composes both direct owners without forwarding their APIs.

- Split live InfluxDB variable/tag collection and Markdown rendering from the package command.
  The stable CLI composes both direct owners without forwarding their APIs.

- Split Qdrant client and collection transport from embedded chunk batching and upsert state.
  Runtime, server, JSONL upload, and indexer callers consume their direct owners, and the
  former mixed helper module is retired without forwarding exports.

- Split sensor-sheet inventory overlays, missing-device row synthesis, and ordered merge
  orchestration from EUI/name/hint/family identity selection. The enrichment command consumes
  the direct row owner without forwarding its APIs through the matcher.

- Split Kubernetes timestamp parsing, future-time clamping, UTC display, and human-readable age
  policy from cluster-audit resource projection and table rendering. The summary owner consumes
  the direct time contract without forwarding its APIs.

- Split ThingsBoard comparison-row decoding, PurpleAir/ATMOS transforms, exact alignment,
  error/correlation metrics, and local-hour bias from the durable siting report. The command
  and report consume the direct owners without forwarding series or metrics APIs.

- Split fleet-wide ThingsBoard alias and canonical data-key aggregation from per-dashboard
  redaction. The inventory command consumes both direct owners without forwarding aggregate
  APIs through the dashboard summary module.

- Split namespace-independent KML document queries and feature/container/resource projection
  from retained-payload parsing. The KMZ archive and parser consume the direct owners without
  forwarding path, query, or feature APIs through the parser surface.

- Split vineyard-local timestamp projection, source/year admission, month/day-axis ticks, and
  stable annual GDD series ordering from the JavaScript SVG lifecycle. The controller privately
  composes the direct normalization asset without re-exporting it to the widget owner.

- Split stable JSON/text bundle writes and per-Pod current/previous log materialization from
  Kubernetes workload traversal. Capture and persistence callers consume the direct artifact
  owner without compatibility exports, and the generated ConfigMap stages it explicitly.

- Split in-cluster authentication and read-only Kubernetes API transport from Python
  failure-log bundle capture. Capture and persistence callers consume the direct client without
  retaining a transport export on the artifact owner.

- Split Kubernetes failure-alert local-versus-annotation state selection and persistence
  dispatch from CLI orchestration. The command supplies explicit environment and workload
  values to the direct runtime through private imports without compatibility exports.

- Split Kubernetes failure-alert transition selection, reason policy, captured-stderr
  rendering, and email composition from CLI/state/delivery orchestration. The command consumes
  the direct notification owner through private imports without compatibility exports.

- Split authenticated PurpleAir ThingsBoard and InfluxDB sink provisioning, exact bucket
  resolution, and runtime-environment handoff from the dry-run-first command. The command
  consumes the direct runtime through a private import without compatibility exports.

- Consolidated literal PurpleAir dotenv reads and newline-safe private mode-0600 runtime-file
  writes under the existing environment owner. Live sink provisioning consumes that direct
  contract without retaining a persistence export.

- Split credential-free block/source inventory, native-versus-KSTS coverage, corrected-series
  summaries, and the initial report envelope from the block-GDD live materialization command.
  The command now consumes the direct reporting owner without compatibility exports.

- Split checked namespace-scoped kubectl calls, streamed remote helpers, and private
  reconstruction-resource snapshot writes from the ThingsBoard upgrade-backup command. The
  command now owns only guarded backup sequencing, arguments, diagnostics, and output without
  policy or transport compatibility exports.

- Split fleet-backfill settings and execution-window admission plus credential-free report
  assembly from the live ThingsBoard-to-Influx executor. The command and executor consume the
  direct contract and reporting owners without compatibility exports.

## 2026-08-13

- Classified EM300-DI as a legacy device outside the IHV project scope, closed its remaining
  recovery and source-reconciliation tasks without further network mutation, and documented
  that its existing evidence and tooling remain only until a future device, integration, and
  inventory retirement.

- Audited every `ihv-cenic` Deployment image and ConfigMap reference, rebuilt each repo-owned
  runtime as an immutable registry digest, and refreshed the map, Dagster, MCP, and CVAT
  workloads. CVAT's `.insv` startup hook now ships in a custom server image instead of a
  runtime source ConfigMap; field-capture release automation updates its dormant worker/STT
  images; the image audit also fixed a missing shared environment module, pinned SAM3's direct
  dependencies, split its CUDA runtime into registry-safe layers, made build archives
  reproducible across retries, and gave serialized large-image uploads bounded, digest-reusing
  retries. The audit also refreshed vulnerable frontend/auth lockfile resolutions.

- Split the mixed frontend Field Capture client into inert browser/wire contracts, shared
  authenticated and credential-free transport, capture mutations, and private/public Scout
  request owners. Nine frontend consumers now import their direct owner, and the aggregate is
  removed without a compatibility surface.

- Split public Scout filtering, cancellable requests, selection freshness, route/playback
  loading, and MapLibre projection composition from the control component into a direct hook.
  Shared source inventory and playback view-model policy also moved out of the record-rendering
  component into an inert presentation owner.

- Split authenticated Scout filtering, current-user enforcement, selection, route/playback
  loading, and owner-authorized visibility mutation from the private record panel into a direct
  hook. The panel now owns only owner controls and record-detail presentation.

- Split public-map browser-state validation and loaded-slice snapshot assembly from local
  storage transport. The storage module now exposes only load/persist operations and is the
  sole owner of browser storage access.

- Split Scout audio/video MediaRecorder acquisition, lifecycle cleanup, capture-event creation,
  and signed upload from GPS tracking. The stable Scout-mode hook now owns only track capture
  and composes the direct media-recording hook.

- Split Field Capture coordinate acquisition and per-file attachment upload state from record
  submission. The stable submission hook now owns form validation and event creation while
  composing direct location and upload owners.

- Split the public map's aggregate catalog, boundary, sensor, ordering, and initial-camera
  synchronization hook into direct raster, reference-overlay, and first-fit owners composed by
  the application shell. The former aggregate hook is absent rather than retained as a facade.

- Recovered a five-hour Pending Dagster direct-ODM run and webserver after an obsolete live
  selector pinned both to unavailable `nautilus-it-cpu17.fullerton.edu`; the successful
  replacement run completed on an eligible node and the follow-up health check found no
  launcher issues. Dagster run-pod health alerts now keep pod-specific S3 diagnostics while
  using a stable CronJob identity and narrowly authorized Kubernetes annotation state, so one
  continuing failure does not generate mail from every ten-minute checker pod.

- Consolidated duplicated PurpleAir, Weather.gov, and NOAA/KSTS HTTP GET and response-decoding
  mechanics under one environmental-source transport owner. Domain modules retain exact source
  policy and no longer expose mixed transport APIs; both mounted collector ConfigMaps stage the
  shared owner, and PurpleAir now stages its complete transitive runtime source set.

- Split Python-native failure-log environment, credential, and canonical object-prefix policy
  from direct path-style SigV4 upload transport. Capture and persistence consumers plus the
  generated Kubernetes ConfigMap now import both direct owners without compatibility exports.

- Split fleet-wide ThingsBoard-to-Influx execution from its package command. One typed owner
  now composes live source reads, timestamp-safe planning, optional writes, exact post-write
  identity verification, and the credential-free report; the command retains no moved live
  dependencies or compatibility exports.

- Consolidated sorted cross-set review findings with the existing path, classification, split,
  and spatial findings owner. Spatial relation discovery now owns annotations only, and the
  merge pipeline imports the direct findings owner without retaining the former public surface.

- Consolidated duplicate sorted and unsorted single-block source grouping. One typed policy
  owner now defines readiness and block agreement, stable identities and lineage, and merged
  spatial evidence; one record owner applies it to both report/path projections, and the
  redundant sorted module is removed without a forwarding surface.

- Split the live PostGIS catalog's 24 ordered DDL statements from cursor execution. An
  immutable plan now owns object, migration, and index ordering, while initialization retains
  only transaction-bound execution without forwarding plan exports.

- Split Pillow-backed image metadata from optional Tesseract/BLIP text extraction. Image and
  video indexers now import the direct text owner, while the mixed extractor, standalone
  backend APIs, and unconsumed base64 encoder are removed without compatibility exports.

- Split immutable emoji scan policy, filesystem discovery, and text matching from terminal
  argument and result rendering. The package command now consumes one typed request/result
  owner and exposes no compatibility exports for moved scan helpers.

- Split dense Qdrant and keyword BM25 candidate collection from cached hybrid-search
  orchestration. Search now owns only BM25 cache lifecycle, score fusion, deduplication,
  reranking, and result formatting, without compatibility exports for the moved collectors.

- Split the shared sorted-alignment move contract and audit reporting from local target
  planning. CLI, pre-upload, execution, and shell consumers now import their direct owners; the
  planner exposes only its two plan builders without compatibility exports.

- Split MCP chunk source identity and preparation from canonical record construction. Five
  production consumers now import direct owners, the mixed utility module is removed, and four
  unused public ID/normalization helpers are retired without compatibility exports.

- Split shared Qdrant chunk serialization from modality-specific payload factories. JSONL point
  generation now depends only on the base serializer, while paper, code, image, and video
  indexers import their direct hierarchy and retrieval-metadata owner without compatibility
  exports.

- Split sorted split-media assignment from route-safety plan assembly. A typed direct owner now
  inventories media and sidecars, groups capture points, and resolves section evidence, while
  the plan owner retains route and combination gates, status priority, lineage markers, and
  stable review payloads.

## 2026-08-12

- Split UgCS route-segment interpretation from CSV row assembly. A typed direct owner now
  normalizes waypoint, polygon, pattern, altitude, camera, and action payloads, while the row
  module retains mission, route, and vehicle field selection plus stable cell rendering.

- Split PurpleAir historical request planning and private cache lifecycle from throttled API
  download. Command, replay, and verification consumers now import their direct owners, and the
  effectful source module no longer exposes moved policy or filesystem operations.

- Split shared daily GDD device/calendar policy and pure ATMOS/KSTS record serialization from
  ThingsBoard aggregate reads. Ten production consumers now import only their direct owner, the
  effectful backfill module no longer exposes moved policy/builders, and the base-temperature
  threshold has one canonical definition.

- Centralize the exact Dagster runtime stack in `requirements-dagster.txt`: Dagster and
  dagster-webserver 1.13.17 plus the dagster-k8s and dagster-postgres 0.29.17 libraries. The
  local definitions environment and next image build now consume that one owner, and the image
  verifies its installed dependency graph instead of repeating the former 1.8/0.24 pins.

- Split sequential production report-stage execution from pure typed result shaping. The
  standalone workflow and Dagster stage-eight asset now consume their direct owners, and the
  mixed pipeline-results module is removed without compatibility exports.

- Split shared Kubernetes batch support into direct Job identity, generic manifest/Pod
  fragment, and rclone-container owners. Seven direct-ODM, full-resolution COG, and I360 stage
  renderers now import only the primitives they use, and the mixed support aggregate is removed
  without compatibility exports.

- Split shared Dagster media environment policy from direct sorted-media and unsorted-intake
  defaults. Seven production consumers now import only their workflow owner, and the mixed
  defaults aggregate plus its misleading unsorted-only shared limit name are removed without
  compatibility exports.

- Split Dagster asset-job construction from report/direct-ODM schedule policy. The optional
  definitions root now composes both direct owners with the watcher sensor, and the mixed job
  aggregate is removed without compatibility exports. Dedicated local requirements now install
  dagster-k8s with Dagster so Kubernetes run config cannot fall back to the multiprocess
  executor or conflict with the general environment's ChirpStack Protobuf runtime.

- Split I360 metadata-attachment contracts, deterministic encoding, and decode/readback
  validation into direct owners. Runtime, generated processor, and MediaSDK image packaging now
  consume those owners directly, and the mixed codec is removed without compatibility exports.

- Add pytest-xdist to the reproducible development environment so focused serial runs may use
  the same explicit worker-control option as xdist-enabled validation environments.

- Split initial STAC collection definitions/IDs from dataset item, geometry, and asset
  serialization. Pipeline and search consumers now import their direct owners, and the mixed
  serialization module is removed without compatibility exports.

- Split bounded GPS capture-path/footprint construction from dataset-facing spatial-record
  projection and stable IDs. Four production consumers now import their direct owner, and the
  mixed spatial geometry module is removed without compatibility exports.

- Split Dagster preview rendering into direct media-report, sorted-registration, and full
  validation owners. Five production asset/job modules now import only their materialization's
  renderer, and the mixed preview aggregate is removed without compatibility exports.

- Split dataset lifecycle/search CLI adapters from report-driven catalog ingestion,
  registration, and publication. Parser and dispatcher composition now consume both direct
  registry owners, and the mixed catalog command module is removed without compatibility
  exports.

- Split full sorted metadata reporting from per-set discovery/cache/fan-out/merge and shared
  object-to-envelope assembly. Serial, parallel, and selected-set consumers now import their
  direct owners without compatibility exports from the full-report module.

- Split sorted-media acquisition, unsorted-intake acquisition, and prepared-report workflow CLI
  adapters into direct parser/runner registry owners. Both composition roots now consume those
  owners directly, and the mixed intake command module is removed without compatibility
  exports.

- Split per-object mounted/S3-temporary extractor recording from threaded mutation of report
  file collections. Sorted file records now import the object owner directly, while unsorted
  set assembly retains the collection attachment owner without compatibility exports.

- Split immutable extractor recording options, S3 materializer typing, and config construction
  from temporary-download and threaded attachment effects. Configuration consumers now import
  the lightweight owner directly without compatibility exports from the runtime module.

- Split pure extractor status/tool aggregation from local command and Rasterio execution. Three
  report consumers now import the lightweight summary owner directly, and the runtime owner no
  longer exposes the moved aggregation helper.

- Split pure sorting approval/rollback plan composition from report loading and manifest
  writes. CLI and review-action orchestration now import the direct filesystem workflow owner,
  while policy consumers retain the inert plan owner without compatibility exports.

- Split injectable extractor runner, Rasterio-reader, and execution-config contracts from local
  command execution and output aggregation. Configuration and report-entrypoint consumers now
  import the lightweight contract owner without loading subprocess or Rasterio policy.

- Split metadata-report extension sets, sidecar-loader typing, and file role/kind policy from
  extractor-backed file records and sidecar relation payloads. Type-only, inventory, and role
  consumers now import the lightweight contract owner without loading extractor execution.

- Split the canonical sorted-media source and immutable scan-result records from S3 execution.
  Configuration, classification, path, and validation consumers now import the lightweight
  contract owner directly, while the scanner exposes only effectful inventory construction.

- Split unsorted-intake URI/prefix defaults and its immutable options record from S3 discovery,
  per-set assembly, caching, and report merging. Configuration and spatial consumers now import
  the lightweight options owner directly, and orchestration no longer re-exports that contract.

- Split the lightweight Dagster intermediate-artifact root from sorted and unsorted media
  defaults. Operational and review publishers now avoid importing the media-intake stack, media
  consumers import their direct defaults owner, and the mixed config module is absent.

- Split generic KML ElementTree queries from in-place mutations. Twelve GIS and field-capture
  consumers now import their direct traversal or mutation owner, and the mixed tree helper is
  removed without compatibility exports.

- Split generated ThingsBoard datasource/data-key payload construction from deterministic
  widget shell, layout, and ID construction. Fourteen dashboard consumers now import their
  direct owner, and the high-fan-out aggregate helper is removed without compatibility exports.

- Split ThingsBoard telemetry snapshots from bounded historical reads. Inventory and GIS
  consumers now use the direct key/latest-value owner, while replay, audit, PurpleAir, and GDD
  consumers use the direct window-planning and row-normalization owner; the mixed reader is
  removed without compatibility exports.

- Moved capture-source normalization and dataset review-reason policy out of the dataset schema
  contract. Path classifiers and catalog writers now import direct owners, while the contract
  module exposes only allowed values, its typed record, and validation.

- Split spatial boundary-label classification from capture-specific polygon scope. Eighteen
  production consumers now import direct label or source/altitude policy owners, sorting-review
  details live with their sole consumer, and the obsolete mixed route-boundary module is
  absent.

- Replaced the high-fan-out mixed sorter KML block module with direct polygon-lookup and
  block-hit-summary owners. Sorter, GIS, and map-ingestion consumers now import only their
  required geometry or reporting contract, and the obsolete mixed module is absent.

- Split strict ThingsBoard template traversal from composite chart-template selection.
  Generated dashboard consumers now import required widget, layout, datasource, and data-key
  readers from the direct payload owner, while the template selector exposes only its
  chart-parts contract.

- Moved generic map-ingestion S3 object adaptation and listing contracts out of the
  sorted-media scanner. Eighteen sorted and unsorted production consumers now use the direct
  `s3_media_objects` owner, while the scanner retains only sorted filtering, grouping, and
  summary construction without forwarding the retired names.

- Split repository-wide GPS coordinate validation from CSV, GPX, and SRT sidecar parsing.
  Sorter discovery, local/S3 localization, ExifTool, and map ingestion now import the direct
  owner for their contract, the mixed parser module is removed without forwarding exports, and
  focused coverage guards its absence.

- Split ThingsBoard device inventory reads from telemetry reads. The device-query owner now
  retains only device pagination, identity, server attributes, and authenticated snapshots;
  telemetry-key discovery and latest-value normalization moved to the existing windowed-read
  owner, and dashboard, ChirpStack, PurpleAir, GIS, and test consumers import it directly
  without forwarding exports.

- Bounded failure-log pod-owner discovery to one fail-soft kubectl request before falling back
  to the supplied pod target. Wrapper fallback tests now install an isolated kubectl double,
  and portable unique stderr files are removed after alert delivery instead of leaving a
  literal macOS template path that could be shared across runs.

- Split the high-fan-out ThingsBoard API facade into direct authentication, JSON transport, and
  entity-ID owners. Dashboard, telemetry, ChirpStack audit, PurpleAir, and test consumers now
  import only their required contract; the mixed module is removed with an absence guard while
  API-key, static-JWT, username/password, session, request, and nested-ID behavior remains
  unchanged.

## 2026-08-11

- Split typed fleet source-packet projection and canonical Influx serialization from safe
  correlation planning. Direct packet, planning, and serialization owners now separate
  ThingsBoard column adaptation, frame-counter timestamp selection, missing-point policy, and
  field/tag rendering; all production consumers import their current owner directly, and
  runtime absence guards reject the retired planning exports.

- Split Dragino numeric packet planning and ThingsBoard cursor mechanics from artifact
  materialization. A dependency-free owner now holds numeric schema, frame-correlated timestamp
  admission, and typed line plans; a direct source owner holds bounded merged server-side
  cursors; and the materializer retains discovery, concurrency, gzip assembly, hashing,
  invariants, and credential-free reporting without forwarding exports.

- Split deterministic ATMOS41 payload recovery planning from live-service orchestration. The
  direct plan owner now holds the exact source window, timestamp-parity gates, typed line
  rendering, exclusions, and credential-free report schema; the live command retains only
  ThingsBoard/ChirpStack discovery, guarded Influx writes, report persistence, and diagnostics
  without forwarding exports.

- Consolidated six authenticated InfluxDB line-write request implementations behind one direct
  transport owner. ChirpStack token probes, ATMOS/fleet/Dragino recovery, primary-replica
  replay, and PurpleAir collection now share authorization, content type, POST construction,
  and rejected response capture while retaining their existing endpoints, precision, batching,
  caller-specific status interpretation, and reports without compatibility exports.

- Split the mixed Dragino numeric rebuild command into read-only artifact materialization and
  destructive Influx mutation owners, reducing the public CLI from 558 to 103 lines. Typed
  settings now make each mode's service and artifact contract explicit; apply/replay retain
  report-state, SHA-256, count, delete-order, and HTTP-status guards without compatibility
  exports.

- Split the 808-line fleet Influx backfill command into direct planning, ChirpStack/ThingsBoard
  source, and Influx transport owners. The command now retains CLI/report orchestration, the
  Dragino numeric rebuild consumes public owners instead of command-private helpers, and the
  primary-replica replay shares the same recovery defaults without compatibility exports.

- Consolidated duplicate Influx line-protocol measurement/tag escaping and ordered tag
  rendering in one direct owner. The ATMOS gap backfill, fleet backfill, Dragino numeric
  rebuild, and primary-replica replay commands now consume that contract without local helpers
  or forwarding aliases; direct owner and existing consumer tests preserve their emitted lines.

- Standardized the live Dragino SE01/SE0X decoder contract on JavaScript numbers, matching
  ThingsBoard's numeric storage and Influx floats instead of retaining a float/string split. A
  verified backup preceded the exact primary/standby rebuild of 14,212,738 historical soil
  points. The fleet recovery then replayed 895,613 ThingsBoard-retained payload points and
  859,576 canonical primary Influx device fields, including uplink RF/status rows that
  ThingsBoard cannot reconstruct. Native direct replication now has zero pending bytes, exact
  859,576-point/72-series primary-standby parity for the affected window, and no type conflict;
  the temporary normalization proxy was removed. A current 49-key ThingsBoard/Influx payload
  type comparison found zero mismatches. The live watchdog now checks freshness only for the
  canonical `ihv` ingest bucket instead of failing on the dormant `ihv-lsn50` recovery bucket;
  its post-repair run passed all eight health, replication, snapshot, and ingest checks.

- Backfilled the bounded ATMOS InfluxDB authentication gap from retained ThingsBoard packet
  telemetry. Pre-upgrade timestamp pairs had exact millisecond parity and post-upgrade sink lag
  was non-constant, so no synthetic offset was applied. The guarded backfill wrote and exactly
  reread 52,430 canonical payload points across five measurements. It intentionally did not
  fabricate `device_uplink` rows because their per-packet frequency tags were not retained.

- Eliminated the final three exact production-function duplicate groups. Upload-watcher
  snapshot and cursor owners now share strict optional-string normalization through
  `value_helpers`; sorted reporting, scanning, and intake grouping share `path_helpers`; and
  copy plus rollback report paths share bounded selection through `s3_operation_reports`.
  Existing owner tests cover the direct boundaries without adding duplicate scenarios.

- Consolidated the byte-identical Field Capture and live-catalog psycopg JSON adapters in
  `map.postgres_json`. Every PostGIS writer and runtime image now consumes that map-wide owner
  directly, the two domain-local definitions are gone without forwarding aliases, and their
  duplicate driver-contract tests are replaced by one direct owner test.

- Consolidated duplicated map-ingestion and sorter AWS CLI command construction, checked JSON
  decoding, and paginated raw-object listing in `scripts.s3_cli`. All map consumers and sorter
  S3 runtime paths now import the repository-wide owner directly, both runtime images stage it,
  and the two map-local modules plus sorter-local transport copies are removed without
  forwarding aliases while consumer-specific placeholder filtering remains unchanged.

- Consolidated the byte-identical PurpleAir and Weather.gov kubectl subprocess wrappers in one
  dashboard transport owner. Both deployment commands now share checked output capture and
  stdin-only rendered-manifest application without forwarding aliases while retaining their
  domain-specific ConfigMap, Secret, manifest, and temporary-token policy.

- Removed the final standalone canonical S3 URI parser calls from consumer test suites. Sorted
  scanning, sorter runtime setup, and UgCS loading continue to prove bucket/prefix parsing
  through their scanner, runtime-context, and AWS-command integration paths, while direct
  parser inputs and failures remain solely in the canonical S3 URI suite.

- Removed three canonical S3 URI parsing cases that remained in the map-local path suite after
  parser ownership moved to `scripts.s3_uri`. Normalization, delimiter preservation, and
  malformed-root rejection stay covered once by the direct parser suite; the map suite now
  tests only its case-sensitive classification and URI construction helpers.

- Removed two sorter-owned ExifTool text-parser tests that remained in the map-ingestion CSV
  adapter suite after the parser ownership refactor. Invalid compact-coordinate coverage now
  lives with the direct parser owner, and the duplicated Insta360 full-stream downsampling
  scenario is gone; the map suite tests only its CSV GPS and altitude contract.

- Audited the reference-device test cluster after lifecycle consolidation. Shared creation,
  exact-name reuse, ID, attribute, token, and public-assignment behavior now has one direct
  test owner; the PurpleAir and Weather.gov suites retain only their source profiles and
  composition contracts, removing two redundant scenarios and more than one hundred lines of
  repeated setup.

- Consolidated duplicated PurpleAir and Weather.gov ThingsBoard exact-device lookup, idempotent
  creation, ID extraction, server-attribute transport, device-token retrieval, and
  Public-customer assignment in one direct reference-device lifecycle owner. PurpleAir and KSTS
  modules now retain only their immutable device profiles and source-specific attributes;
  provisioning, readback, dashboard, comparison, and historical-backfill consumers use the
  shared owner directly without lifecycle forwarding exports.

- Consolidated duplicated exact-name CVAT task lookup and semantic image-task submission from
  the M3M and I360 seed creators in one direct client owner. Both documented creators now run
  as package-module entrypoints and retain their source-specific discovery/planning while the
  shared client preserves label, quality, segmentation, cache, organization, share, and remote
  cloud-storage command contracts without creator-level forwarding exports or import fallbacks.

- Split SMTP environment validation, connection security, authentication, and delivery from
  Kubernetes failure-alert transition, state, and message policy. The alert command and
  generated failure-logging ConfigMap now consume the direct SMTP owner without forwarding
  exports while preserving missing-configuration soft skips, recovery suppression, message
  contents, envelope addresses, timeouts, and `none`, STARTTLS, and implicit-TLS delivery.

- Split bounded STT MIME/upload admission, ffprobe duration enforcement, ffmpeg normalization,
  and WAV segment discovery from Canary CUDA model lifecycle and inference. The model runtime
  and HTTP server now consume the direct audio-preparation owner without forwarding exports
  while preserving validation order, byte/duration/segment limits, media commands, temporary
  paths, client-safe errors, model readiness, transcript ordering, image contents, and the
  internal OpenAI-compatible endpoint; focused tests now cover the previously untested media
  preparation path.

- Split unauthenticated Registry v2 challenge probing/classification and GitLab API v4
  project/repository/tag transport from the registry diagnosis command. The CLI now composes
  both direct owners without forwarding exports while preserving URL quoting, private-token
  headers, repository matching, Bearer guidance, skip behavior, operator output, and the public
  command; focused transport coverage now exercises the HEAD challenge and three-step v4
  lookup.

- Split shared UgCS local/S3 CLI argument defaults and output-path sanitization from JSON
  source loading. Boundary and summary entrypoints now consume the direct argument owner, while
  the output planner directly owns readable safe path components; the source loader retains
  only its payload contract, deterministic local/S3 discovery, and configured-source dispatch
  without forwarding exports while preserving flags, environment overrides, ignored sidecars,
  pagination, paths, manifests, and both public commands.

- Split live Apogee UV ChirpStack retained-event, ThingsBoard latest-telemetry, and InfluxDB
  token-probe acquisition from pure cross-sink correlation and CLI/report composition. The
  audit command now consumes the direct runtime-source owner without forwarding exports while
  preserving device selection, event ordering, requested telemetry keys, non-writing token
  probes, correlation thresholds, credential-redacted report schema, failure handling, and the
  public command.

- Split the direct-ODM aggregate Kubernetes Job renderer into shared namespace/PVC/name,
  high-resource processor, and low-resource source/workspace transfer owners. Lifecycle,
  publication, retry, COG, and ownership tests now consume only their direct stage owners; the
  mixed Job module is removed without compatibility exports while stable names, manifests,
  resource profiles, scripts, transitions, and retry behavior remain unchanged.

- Split shared embedded-GPS cache identity, metadata envelopes, local JSON persistence, and
  local/S3 dispatch from bounded direct-S3 transport. The cache now delegates URI validation,
  pooled boto3 client configuration, streaming-body cleanup, stable PUT serialization, and S3
  error translation to the direct transport owner without compatibility exports while cache
  keys, payloads, best-effort misses and writes, timeout/retry settings, and callers remain
  unchanged.

- Split backup pre-upload local move, verified duplicate removal, conflict naming, and empty
  directory pruning from ephemeral rclone S3 environment, URI, prefix, and subprocess policy.
  Every sorted/unsorted workflow consumer and the installed macOS payload now use the two
  direct owners; the mixed runtime module is removed without a compatibility surface while dry
  runs, audit rows, Ceph checksum defaults, report retrieval, and local mutation behavior
  remain unchanged.

- Split sorted metadata partial-report deduplication and cross-set reconciliation from final
  report envelope and summary construction. The direct merge owner now composes spatial and
  combination relations, source grouping, sibling split suppression, and duplicate lineage
  before invoking the focused payload owner; report composition and tests consume that owner
  without compatibility exports while report ordering, findings, counts, and schemas remain
  unchanged.

- Split the exact Milesight fleet inventory and documented reliability command/reply bytes from
  authenticated concurrent feature rollout execution. Read-only audits, DR2 planning, the
  reliability CLI, and rollout tests now consume the two direct owners; the mixed feature
  module is removed without compatibility exports while target selection, queue safeguards,
  confirmed delivery, correlated evidence, report schemas, and command behavior remain
  unchanged.

- Split persisted public-map application state and catalog lifecycle from shell/render
  composition. `MapApp.tsx` now consumes the direct `useMapAppState` hook without storage or
  catalog forwarding exports while preserving restored preferences, loaded-slice persistence,
  valid timeline fallback, overlay placement, imagery browsing, sensor visibility, basemap and
  viewport changes, derived legend/layer gates, MapLibre synchronization, and the public route.

- Split ThingsBoard upgrade-backup request validation and live Pod/reconstruction-resource
  selection from kubectl, remote-helper, and CLI execution. The command now consumes the typed
  direct policy owner without forwarding exports while preserving numeric target pinning,
  backup-PVC confinement, existing-bundle drill guards, sole-ready-Pod selection, deduplicated
  Kubernetes snapshots, consistent dump/restore/migration execution, and the public Make
  target.

- Split checked-in sensor-sanitizer script loading and pure root-rule-chain reconciliation from
  authenticated tenant tests, snapshots, apply, and CLI output. The synchronizer now consumes
  the direct planner without forwarding exports while preserving sentinel policy, idempotent
  node/script/connection updates, fail-closed telemetry-path replacement, guarded obsolete
  TEROS-route removal, dry runs, snapshot-required mutation, and the public command.

- Split soil-by-block existing-dashboard reconciliation and widget construction from final
  layout composition, replaced the tuple-shaped existing lookup with a typed direct-owner
  record, removed the underspecified dashboard-generation helper, and migrated the CLI and
  tests without compatibility exports. Stable IDs, grouped ordering, datasource labels,
  existing grid settings, dimensions and positions, deployment-neutral generated content, and
  the tracked ThingsBoard dashboard remain unchanged.

- Split block-GDD air/soil overview charts from per-block five-line detail charts, consolidated
  their cumulative-line styling in the existing GDD series owner, removed the mixed chart
  module, and migrated dashboard composition and tests to the direct owners without
  compatibility exports. Stable widget IDs, source and reference ordering, labels, colors,
  solid/dashed policy, layout, and the tracked ThingsBoard dashboard remain unchanged.

- Split processed-unsorted local candidate inventory and verified historical-duplicate cleanup
  from typed plan execution, removed the mixed reconcile owner, and migrated the backup
  coordinator and macOS installed payload to the direct report, candidate, and execution
  modules without compatibility aliases. Report filtering, safe-path validation, current-first
  candidate order, byte-identity guards, dry runs, canonical moves, conflict quarantine,
  idempotent audit rows, and empty-directory pruning remain unchanged.

- Split sorted-mismatch execution context and destination inventory/conflict backups from the
  later copy/verify/marker/delete transaction, and removed the execution module's context
  export. The report coordinator and focused tests now consume the two direct owners without a
  compatibility alias while preserving dry-run evidence, size-conflict and reserved-marker
  backups, backup verification, repair ordering, and verify-before-delete source cleanup.

- Split required Nerfstudio checkpoint/GPU/training execution and optional artifact exports
  from the public mode runner into direct owners staged only in the precomputed-COLMAP trainer
  image. `run_train.sh` now retains mode, input, checkpoint-loop, provenance, upload, and
  cleanup composition without compatibility wrappers while preserving checkpoint flag probing,
  old-GPU eager mode, training arguments and failure reporting, best-effort exports, paths, and
  phase order.

- Split COLMAP S3 acquisition and video frame extraction from image downscaling and decode
  validation, then removed `colmap_input_helpers.sh`. The pipeline root, runtime image, local
  archive, and in-cluster image-build context now compose the two direct owners without a
  compatibility wrapper while preserving source filters, multi-prefix downloads, frame
  settings, original-image retention, invalid-image quarantine, and the existing phase order.

- Split shared Coder command and ignored-environment-file mechanics plus deployment-only
  admission/readiness policy from the deployment and verification entrypoints. Both commands
  now consume direct owners without compatibility wrappers or duplicate env decoding while
  preserving exact-key credentials, atomic mode-0600 password persistence, wildcard server dry
  runs, bounded PostgreSQL/rollout/public-health checks, Helm/Secret/bootstrap sequencing,
  public API verification, and existing Make targets.

- Split placeholder/Kaniko manifest text rendering from Kubernetes apply, ConfigMap, delete,
  and Job-wait lifecycle, removed `common_manifest_jobs.sh`, and migrated every caller to the
  direct owners without a compatibility wrapper. Render-only image builders and sorter
  launchers no longer load cluster-mutation functions; operational entrypoints explicitly
  compose both owners while preserving templates, temporary-manifest cleanup, apply order,
  idempotent Job replacement, wait modes, and public commands.

- Split GPU-preflight node placement and Job rendering from Kubernetes diagnostics, polling,
  cleanup, and retry execution, removed `scene_gpu_preflight.sh`, and migrated scene submission
  to both direct owners without a compatibility wrapper. The manifest owner now preserves YAML
  separators across multiple selectors, pull secrets, and failed-node retry affinity and keeps
  the CUDA probe inside its command block; polling reads succeeded/failed state in one request
  per cycle. Public scene commands, preflight toggles, retry limits, bounded Job names, CUDA
  checks, diagnostics, and failed-node avoidance remain unchanged.

- Split read-only Splat run-verification Kubernetes transport from runner, COLMAP, training,
  and upload policy, leaving `verify_run.sh` as the public configuration and result-summary
  root without compatibility wrappers. Each selected Job now uses one combined status query and
  one immutable bounded log snapshot instead of three status-field requests plus one log
  request per marker, while stage selection, optional runner handling, marker policy,
  diagnostics, failure counts, bounded Job names, arguments, and `VERIFY_*` settings remain
  unchanged.

- Split COLMAP preset/GPU policy and ordered reconstruction commands from the public pipeline
  root into a direct shell owner, and consolidated the preset load plus ten scalar-decoding
  subprocesses into one validated Python pass. `run_colmap.sh` now retains input, scratch,
  skip, and persistence composition; the runtime image, local archive, and in-cluster staging
  Job all include the direct reconstruction owner without a wrapper. Preset overrides, CPU-only
  GPU fallback, feature/matching flags, incremental/global mapping, optional undistortion,
  phase checkpoints, logs, timings, and output paths remain unchanged.

- Split in-cluster Splat image-build context/authentication policy and Kaniko manifest
  rendering into direct shell owners, leaving `build_images_in_k8s.sh` as the documented public
  configuration and Job-sequencing root without compatibility wrappers. Git-before-S3 auto
  selection, SSH/HTTPS credentials, archive roots, image-tar PVCs, build arguments, three-Job
  ordering, waits, tracking guidance, and export output remain unchanged.

- Split kubectl installation/in-cluster configuration, cross-namespace Secret synchronization,
  storage-Job bootstrap, and Nerfstudio submit RBAC validation into four direct shell owners,
  removed `kubernetes_environment.sh`, and migrated every caller without a compatibility shim.
  Cached kubectl setup, projected service-account auth, namespace fallback, sanitized Secret
  copies, required storage inputs, stable run IDs, and permission diagnostics remain unchanged.

- Split approved copy/tagging report selection and guarded rollback reporting into direct
  request owners, leaving `review_action_execution_reports.py` as the workflow artifact root
  without compatibility exports. Copy limits, marker prerequisites, dry runs, concurrency,
  copy-then-delete ordering, destination-only rollback, failure rows, and report summaries
  remain unchanged.

- Split optional scene build-context staging, direct local stage-Job execution, and delegated
  server-runner execution into three lifecycle owners. `submit_scene.sh` is now the documented
  configuration/dispatch composition root without compatibility wrappers while preserving its
  public modes, manifest rendering, Secret sync, GPU preflights, deterministic Job names,
  render-only output, wait policy, stage order, and tracking guidance.

- Split rclone credential/config generation, mount-point handling, and canonical command
  execution from root/import-export mount policy, then removed the mixed mount helper. The
  local S3 CLI now consumes the direct mode owner without a compatibility shim while preserving
  PATH-resolved rclone execution, Ceph credentials, VFS caching, macOS metadata and volume
  labels, read-only imports, daemon behavior, and error guidance.

- Split Nerfstudio command/checkpoint policy, shared precomputed-COLMAP input and processed
  dataset lifecycle, and output/finalization policy into three direct shell owners, then
  removed the mixed helper modules. `run_train.sh` now delegates the duplicated standard/custom
  input resolution while retaining mode, training, export, and upload orchestration; the
  trainer image stages all three owners and the standalone ConfigMap stages only the
  command/output owners it consumes. Command fallback, fullest-model selection, source-image
  isolation, cache repair, validation retries, diagnostics, S3 destinations, checkpoint
  scheduling, and guarded cleanup remain unchanged without compatibility wrappers.

- Split versioned browser UI-state decoding/persistence from catalog-record restoration and
  removed the mixed state aggregate. `MapApp` now consumes the direct storage owner while the
  catalog-record owner privately restores selection, draw order, vegetation indices, and RGB
  rendering without compatibility exports, preserving the storage key and stale-catalog guard.

- Split Field Capture standalone/session record state, browser geolocation, event creation, and
  attachment-upload lifecycle from submission-form presentation. The form now consumes the
  direct lifecycle hook without forwarding exports while preserving tracked Scout coordinates,
  manual/current GPS, record metadata, validation, per-file status, and every existing message.

- Split Field Capture account modes, Better Auth commands, credential state, and account-scoped
  messages from the unauthenticated account-card presentation. The card now consumes the direct
  lifecycle hook without forwarding exports while preserving native sign-in, registration,
  email verification, password recovery/reset, CILogon, and every existing field-workspace
  message and form state.

- Split COLMAP S3 input staging and image preflight from runtime metadata, phase checkpoints,
  S3 output selection, and PVC persistence, then removed the mixed helper module. The runtime,
  container, local archive, and in-cluster build context now consume both direct owners without
  a compatibility shim; both context producers also stage the required shared runtime and the
  current frame-extractor source instead of the retired `scripts/python/` path. The local
  minimal archive now uses the top-level `splat/` tree consumed by the cluster build job.

- Consolidated exact chart-template selection with strict ThingsBoard template extraction,
  split generated-export normalization and widget/layout replacement into a direct owner, and
  removed the mixed generated-dashboard helper. Block GDD, vineyard GDD, device-health,
  PurpleAir, soil, matric, and CO2 builders now import the applicable owners privately without
  compatibility exports, while their tracked dashboard artifacts remain unchanged.

- Split Nerfstudio notebook Job submission, Kubernetes monitoring, and S3 output inspection
  into direct cell owners, and removed the mixed run-cell module. The notebook spec now
  composes all three phases through private imports without compatibility exports, while the
  generated 22-cell notebook, stable cell IDs, and serialized artifact remain byte-identical.

- Split grouped lineage-marker writes, destination copies, and verify-before-delete source
  cleanup from review-action report assembly, and removed the mixed copy/move module. Copy and
  rollback report orchestration now share the direct report owner, while S3 side effects use a
  direct execution owner without compatibility exports, preserving operation limits, marker
  prerequisites, dry runs, bounded concurrency, stable row ordering, partial-selection source
  retention, duplicate destinations, failure reporting, and the copy-then-delete move sequence
  required by general-purpose S3 regardless of bucket versioning.

## 2026-08-10

- Split forward sorting-approval candidate/copy planning from approved-candidate selection and
  guarded rollback destination deletes, and removed the mixed operation module. The manifest
  composer and tests now import the two direct owners without forwarding exports while
  preserving ready/skipped ordering, explicit approval, duplicate and split lineage metadata,
  copy tags, verify-before-delete preflights, generated markers, and rollback operation order.

- Split upload-watcher environment settings from durable cursor decoding and pure queue/scale
  decisions, and removed the mixed core module. The Dagster sensor and tests now import the
  direct settings and state owners without compatibility exports while preserving bounded
  marker configuration, stable cursor JSON, first-observation arming, fingerprint change
  detection, idle cooldowns, idempotent replica decisions, and daemon-only runtime imports.

- Split asset and processed-product reads from audited mutations across both filesystem and
  PostGIS catalog backends, and removed the mixed local and live related-record modules. The
  shared backend protocol, composition roots, lifecycle pipeline, and tests now consume direct
  query and write owners without compatibility properties or public function exports while
  preserving local JSON paths, stable read ordering, SQL upserts, Postgres URIs, transaction
  boundaries, previous-state lookup, audit actions, and STAC snapshot contents.

- Split dataset load/list queries from audited save/update mutations across both filesystem and
  PostGIS catalog backends, and removed the mixed local and live dataset modules. The shared
  backend protocol, composition roots, pipeline, publish service, sorted-media registration,
  and tests now consume direct query and write owners without compatibility properties or the
  former public save helper while preserving validation, local JSON paths, review queueing,
  geometry side tables, audit history, search ordering, and lifecycle behavior.

- Split owner/public Scout event queries from owner-authorized visibility mutation and removed
  the former mixed event repository. The persistence composition root, capture and Scout route
  registrars, tests, and architecture docs now consume direct query and visibility owners
  without compatibility exports while preserving display-safe projection, filter ordering,
  public/private predicates, transaction completion, live-connection rebinding, owner-only
  updates, and non-enumerating not-found behavior.

- Split review-action boto3 client reuse and source inspection from guarded copy, delete,
  lineage-marker, and rollback mutations, and removed the former aggregate Python S3 owner.
  Runtime and test consumers now import the direct transport and operation owners without
  compatibility exports while preserving bounded retries, ETag guards, idempotent reruns,
  destination verification, marker prerequisites, and copy-before-delete ordering. The sorting
  contract now distinguishes mandatory non-versioned loss prevention from the same ordering's
  consistency role for versioned buckets, and scopes atomic rename to unsupported S3 Express
  One Zone directory buckets.

- Split GDD widget construction from stable main-layout placement and removed the typed
  widget/layout aggregate bundle. The dashboard generator and tests compose both direct owners
  without re-exports while preserving widget IDs, selector overlays, chart positions, and the
  tracked ThingsBoard dashboard artifact exactly.

- Split sorted-mismatch AWS process/object transport from correction-specific destination
  verification and removed the former aggregate S3 owner. Report coordination, guarded
  execution, and tests now import the two direct owners without compatibility exports while
  preserving root parsing, pagination, backups, repairs, marker writes, verify-before-delete
  ordering, source cleanup, AWS timeouts, and report evidence.

- Split Apogee UV exact-device discovery, first-retained timestamp lookup, bounded dual-key
  history reads, row-limit protection, and missing-record chunk planning from replay writes and
  checkpoint orchestration. The command and tests import the acquisition owner directly without
  forwarding exports while preserving missing-only batches, retries, failures, and reports.

- Split the live-only boundary, sensor, and complete GIS-reference CLI loaders from dataset
  catalog commands. The parser and dispatcher now compose the live-reference owner directly
  without forwarding exports while preserving all 20 command identities, stable order,
  defaults, payloads, and explicit live-store guards.

- Split field-capture drone calibration, block priority, and per-block effort estimates from
  cumulative tier totals and weekly cadence scenarios, then removed the aggregate schedule
  planner. The analyzer and tests compose both direct owners without forwarding exports while
  preserving every field in the checked-in 39-block planning payload.

- Made the tracked Nerfstudio notebook generator reproducible by finalizing unique cell IDs
  from stable position, type, and source content instead of random UUIDs. Regeneration
  reconciles drifted source cells and kernel metadata to the direct source spec, clears two
  newly exposed notebook lint defects, and makes tests require consecutive builds plus the
  serialized `.ipynb` artifact to match byte for byte.

- Split Nerfstudio notebook environment bootstrap from run configuration, credentials, and S3
  input validation, and removed the former setup-cell aggregate. The notebook spec and tests
  consume both direct owners without compatibility exports while preserving cell order,
  content, metadata, and the tracked generated notebook byte for byte.

- Split block-GDD telemetry key families, the plan contract, and deterministic per-device
  record merging from source-specific corrected-series planning. Backfill, chart, telemetry,
  and test consumers now import the materialization owner directly without forwarding exports,
  while preserving block/slope placement, provenance, timestamps, and record ordering.

- Split the multi-year GDD widget's accessible HTML/CSS presentation from its JavaScript SVG
  controller and removed the former aggregate renderer module. Widget assembly and tests now
  import both direct owners without compatibility exports, while preserving the exact tenant
  widget payload and dependency-free rendering behavior.

- Split recursive KML geometry recognition, GeoJSON conversion, coordinate parsing, and
  coordinate counting from GIS reference document normalization. The hierarchy/metadata
  composer now uses the direct geometry owner without forwarding exports, while preserving
  feature projections and the byte-exact KMZ-to-PostGIS migration contract.

- Split the 472-line Milesight profile synchronizer into direct contract, ChirpStack gRPC, and
  decoder owners plus a guarded transaction/CLI composition root. Device commands and tests now
  import those owners directly without compatibility exports, while preserving decoder hashes,
  retained-payload validation, assignment/queue guards, snapshots, rollback, readback, reports,
  and command behavior.

- Split the static local-alignment Bash template and approved-move serialization from
  executable artifact output. The writer composes the direct shell renderer without forwarding
  its API, while preserving generated bytes, escaping, dry-run behavior, conflicts,
  inventories, cleanup, move counts, directories, and executable permissions.

- Split the mixed Scout owner-scope workflow regression into direct private/public behavior and
  backend/frontend source-boundary tests. Deterministic module-level repository and presigner
  doubles retain every event, route, visibility, playback, SQL, API, and browser assertion
  while removing the final repository-wide complexity finding.

- Split shared CVAT shim contracts and discovery, invocation, and health route registrars from
  application lifecycle/backend composition. SAM3 and YOLO26 now import their contract owner
  directly, both image contexts stage every new runtime dependency, and the factory exposes no
  compatibility exports while preserving all routes, statuses, headers, preload, and logging.

- Split ExifTool GPS command, return-code, and expanded-track selection policy from runtime
  filesystem choice and subprocess handling. The runtime composes the direct policy owner
  without forwarding its APIs, while preserving compact and expanded argument order, warning
  exit acceptance, timeout diagnostics, INSV LRV use, sampling, and longer-track preference.

- Split i360 embedded-field category and generic-format inference from summary-row assembly.
  The summary now composes a table-driven direct policy owner without forwarding its APIs,
  while preserving every checked-in catalog classification, format label, description, scope,
  sample, occurrence count, and primary group.

- Split GitLab registry v2 probe acquisition from deterministic report rendering. The command
  now composes a typed direct report owner without forwarding its API, while preserving Secret
  loading, Bearer exchange, manifest-digest fallback, blob order and limits, trace truncation,
  operator output, and failure exit behavior.

- Split Field Capture public-media playback from authenticated upload, completion, and playback
  routes. Application assembly now composes both direct registrars and removes the mixed media
  route module without a forwarding surface, while preserving URLs, auth dependencies, status
  codes, not-found behavior, validation errors, and service calls.

- Split Weather.gov observation-page schema decoding from bounded history orchestration. The
  collector now imports the direct page owner without forwarding it, and the Kubernetes source
  bundle mounts that dependency while preserving response errors, malformed-feature filtering,
  pagination safety, timestamp deduplication, source order, and rolling collector behavior.

- Split grouped ThingsBoard layout reuse into direct exact-position and default-grid owners.
  The metric generator no longer imports the removed mixed placement module, while preserving
  source-title matches, canonical block/slope order, reused columns, synthetic two-column
  fallback, occupied rows, widget spacing, and generated dashboard output.

- Split ThingsBoard device-block live identity projection and operator-preview rendering from
  the sync command. The CLI now composes direct inventory, planning, preview, and execution
  owners without forwarding their APIs, while preserving attribute reads, non-IHV exclusions,
  plan text, cleanup-key visibility, dry-run output, and mutation order.

- Decomposed corrected block GDD construction into daily component resolution, provenance
  labeling, and point materialization. Native/fallback precedence, rounding, cumulative totals,
  correction dates, complete-until-gap output, and later unresolved-date auditing remain
  unchanged while the former series complexity violation is removed.

- Split PurpleAir local sensor telemetry from real-time and historical API record ownership.
  Sync and replay now import the direct API owner, both formats share only finite-number
  normalization, and the local module no longer forwards API functions while preserving field
  names, numeric types, timestamps, validation errors, placement, uptime, and A/B channels.

- Split dashboard sensor-location identity resolution and coordinate-drift classification from
  CLI file I/O and reporting. The command composes the direct policy owner without forwarding
  its API, preserving canonical-name/EUI precedence, missing-coordinate reasons, tolerance,
  mismatch ordering, and the human-readable report contract.

- Split i360 calibration inputs into direct sorter-report and ffprobe-duration owners and
  removed their aggregate source module. The report parser now decomposes set sections from
  point-chunk records while preserving candidate order, first-record precedence, optional-file
  behavior, normalized records, and duration payloads.

- Split sorter timestamp and GPS seam-boundary measurement from hard block-transition summary
  policy. The summary composes the direct analysis owner without forwarding its API, while
  independent timestamp/GPS scans preserve first-largest selection, rounded report fields,
  unreadable-file tolerance, and the former output payloads.

- Split unsorted-intake capture grouping from path identity and migrated inventory, set
  assembly, and exact-set filtering to the direct owner without a forwarding export. The
  grouping policy now removes its unreachable Mini folder branch, retains strict DJI-key
  rejection, and the sorting guide no longer documents that retired fallback.

- Split MCP code-file metadata from Python AST symbol extraction and removed the aggregate
  extraction module. The Python owner now emits the canonical chunk symbol record directly,
  eliminating the duplicate symbol dataclass and indexer conversion while preserving metadata,
  symbol ordering, classification, source spans, and fail-soft behavior.

- Split KSTS NOAA CSV parsing, unit conversion, and hourly-to-daily recovery into a typed daily
  observation owner. Telemetry normalization now retains only local timestamps, stable keys,
  rounding, and cumulative GDD serialization without forwarding observation APIs;
  representative LCDv1/LCDv2 records remain byte-identical and the former complexity violation
  is removed.

- Split I360 stitch manifest validation, dataset grouping, and required-stage ordering from
  kubectl orchestration behind typed planned Jobs. The runtime now consumes validated metadata
  without decoding it again, does not forward execution-plan APIs, and preserves ordered
  manifests, kubectl calls, summaries, and validation errors byte for byte.

- Split sensor-sheet source matching from output-field projection behind a typed enrichment
  reference. The command now bundles ThingsBoard, PostGIS, and vineyard geometry once, row
  enrichment consumes normalized evidence without six parallel lookup arguments, and the former
  complexity violation is removed without changing enriched-row payloads.

- Promoted sorted-mismatch mutable plan state and collision-safe generated text objects to
  direct contracts shared by split and combination marker planners. Split-child object routing
  and reciprocal combination-lineage annotation now use focused helpers, removing both former
  complexity violations while preserving correction plans and report payloads byte for byte.

- Consolidated duplicated PostGIS GeoJSON polygon decoding in a typed map-owned contract.
  Direct map reference reads now project exterior rings from the shared groups, while the
  sorter preserves holes and GeometryCollection members without local parsing helpers; both
  former complexity violations are removed and the representative KMZ remains byte-identical.

- Split polygon interior search from KML parsing and shared planar primitives without
  forwarding exports. Label placement now plans one placemark at a time through dedicated
  anchor, rotated, and stacked-label helpers, removing both former complexity violations while
  preserving the archived 46-label KMZ byte for byte.

- Split the pure I360 metadata-attachment codec and validation contract from filesystem and CLI
  orchestration. Generated processor validation now imports the decoder directly, the MediaSDK
  image and build context package both owners, and the runtime no longer forwards schema or
  codec APIs while preserving byte-identical attachment JSON.

- Split the immutable soil-block widget entry contract from template discovery and quad-device
  enrichment. Strict datasource-list decoding is now shared, live widget/layout-map assembly
  belongs to the layout owner, and the CLI retains export orchestration; all four former
  complexity violations in this dashboard path are removed without changing its generated
  payload.

- Split the immutable spatial-assignment contract and stable optional-field report serializer
  from review, block, and route-boundary decision builders. Sorted and unsorted single-block
  groupers now consume the direct contract, the former complex `to_dict` method is removed, and
  the payload owner no longer re-exports `BlockAssignment`.

- Split unsorted embedded-GPS file eligibility and canonical extracted, oversized, and
  sidecar-satisfied metadata from cache and loader orchestration. The coordinator now consumes
  typed extraction settings, retains bounded cache plus single/batch dispatch, and no longer
  forwards record policy; the per-set owner and tests import both direct owners.

- Split I360 MediaSDK sizing, model selection, codec/bitrate validation, and command assembly
  from runtime adapter orchestration behind typed settings. The generated Job and processor
  image now consume the direct owner, the adapter retains only environment, ffprobe,
  subprocess, and CLI behavior, and ignored projection, metadata, and quality options were
  removed end to end without forwarding exports.

- Consolidated duplicated ATMOS 41 filter and transform node reconciliation in a direct
  rule-chain plan owner. Checked-in scripts, fail-closed filtering, typed node specifications,
  idempotent upserts, and required connections are now separate from tenant testing,
  snapshot-protected mutation, and CLI output, removing the prior complexity violation without
  forwarding exports.

- Split pure Apogee UV response decoding and missing-record planning from bounded ThingsBoard
  replay. The runtime now uses typed replay settings and direct record ownership, preserves
  failure checkpoints through isolated plan/write phases, and removes all three prior
  complexity violations from the record, runtime, and command path without changing the CLI.

- Split EM500 DR2 uplink capture and exact ThingsBoard correlation from extension runtime
  orchestration. A direct evidence owner now handles bounded retained-event selection, RF
  matching, delivery-lag checks, and evaluation boundaries; the command retains live profile,
  inventory, queue, target, and report admission without forwarding exports.

- Split shared EM500 RF window analysis and the unit-6/unit-8 extension audit from command
  orchestration. Direct owners now handle safety-limited ThingsBoard collection, counter-loss
  and radio summaries, correlated extension boundaries, and extension conclusions; the command
  retains unit-5 policy and report dispatch without forwarding exports.

- Split PurpleAir historical replay and live-tail restoration from command orchestration.
  Direct owners now handle cache projection, bounded two-sink replay, typed ThingsBoard
  readback, and exact InfluxDB restoration; the command module retains CLI and report
  coordination without forwarding exports or changing replay behavior.

- Split EM500 status stream lifecycle and retained-report resume ownership from new-query fleet
  orchestration. The CLI now delegates bounded event capture, completion policy, and queue-item
  reconnection to direct documented modules without forwarding exports or changing query,
  resume, or report behavior.

- Split direct-ODM orthophoto recovery into validated dispatch, shared GDAL preflight,
  sequential-band rendering, and spatially tiled mesh/render owners. Ordinary and recovery
  callers now import their direct implementations without compatibility exports, while both
  generated recovery scripts remain byte-identical.

- Split EM500 local-history comparison and queued-capture resume ownership from fleet query
  orchestration. ThingsBoard projection, exact device-record matching, and retained queue
  reconnection now have direct documented modules; the existing dry-run, query, resume, and
  report command behavior remains unchanged without forwarding exports.

- Split review-action mutation into direct candidate-update and split-child materialization
  owners. The top-level decision loop now retains only ignore, override, split, and rejection
  routing without forwarding exports; approval manifests, split lineage, and guarded write
  behavior remain unchanged.

- Split route-footprint evidence from split-candidate payload assembly. A direct spatial-route
  owner now expands ordered section windows, measures independent target containment, and
  recognizes disconnected fully contained field blocks; the report owner retains eligibility,
  overlap policy, shared context, and payload composition without forwarding exports.

- Split guarded sorted-mismatch S3 plan execution from report lifecycle coordination. A typed
  execution owner now preserves conflict backups, prefix sync, copy and marker verification,
  and delete-after-verification ordering while the correction entry point retains input,
  planning, summary, failure, and durable report ownership without forwarding exports.

- Split immutable PurpleAir chart specifications from mutable ThingsBoard dashboard generation.
  Dashboard identity, telemetry bindings, display corrections, and grid placement now have one
  typed owner consumed directly by generation, provisioning, commands, and tests without
  compatibility exports; the tracked seven-chart payload remains reproducible.

- Split the direct-ODM publication state machine into direct observation, automatic-retry, and
  verified-registration owners. The durable state registry now delegates bounded retry history
  and replacement submission plus public COG evidence and catalog writes without forwarding
  exports or changing manifest states, report schemas, or Job behavior.

- Split corrected block-GDD mathematics from per-device materialization planning. The numerical
  core now owns only finite-value, KSTS fallback, provenance, and cumulative-series policy;
  typed key families and decomposed air/soil placement live in a direct plan owner consumed by
  the backfill, verifier, dashboard charts, and tests without compatibility exports.

- Split GIS reference KML normalization from KMZ archive retention. A typed KML owner now
  builds hierarchy, feature geometry, metadata, and resource-reference projections, while the
  archive owner retains ZIP validation, binary parity, manifests, and embedded payloads behind
  the unchanged migration and PostGIS contract.

- Split Dagster run-pod health classification from its deployed command owner. Kubernetes
  pod/event policy now remains a pure importable module, while the colocated CLI exclusively
  owns JSON loading, diagnostics, and process status; the health-check ConfigMap mounts both
  files without changing probe behavior.

- Consolidated the duplicated EM300-DI and EM500-PP profile synchronization transactions into
  one contract-driven ChirpStack owner. Device commands now retain only their exact identity
  and payload validation while shared discovery, decoder execution, mutation guards, rollback,
  and readback preserve the existing CLI and evidence schemas without forwarding exports.

- Split the mixed live-catalog SQL aggregate into direct audit, current-record query, and
  boundary/sensor persistence owners. Dataset, related-record, GIS-reference, STAC, and store
  composition callers now import those canonical modules directly; duplicate previous-record
  wrappers and the old aggregate module are gone without changing PostGIS or pgSTAC behavior.

- Consolidated PurpleAir, device-health, block-GDD, and vineyard-GDD export composition behind
  the shared generated-dashboard owner. Exact chart-template selection and server-assigned
  field removal now have one documented contract; duplicate template parsing, export-shell
  construction, and per-builder field lists are gone while all tracked payloads remain
  reproducible.

## 2026-08-09

- Split the 468-line block-GDD dashboard widget builder into direct chart, static-guide, and
  layout-composition owners. Air and soil overview construction now shares one canonical chart
  path, moved APIs are absent from the composition surface, and the tracked dashboard export
  remains exactly reproducible.
- Retired the completed ATMOS 41 historical replay and legacy calculated-field reconciliation
  stack. The one-time command, orchestration, packet-planning, shifted-row matcher, and their
  implementation-specific tests are gone; shared telemetry-write coverage now lives with its
  active transport owner, source-absence coverage protects the boundary, and the deployed
  JavaScript normalizer plus durable replay evidence remain canonical.
- Retired review-sheet action compatibility aliases and implicit approval behavior. The
  operator decision parser now accepts only `approve`, `ignore`, `reject`, `set_block`, and
  `split`; blank or noncanonical actions make no decision, refresh filtering uses that same
  exact contract, and the map operator guide documents the complete active vocabulary.
- Retired the completed SE0X strict-JavaScript and Apogee UV legacy-codec migration commands.
  Current Apogee identities and its canonical field now live in one direct contract owner used
  by runtime auditing and historical replay; source-absence coverage prevents either old-codec
  transformation path from returning while durable rollout evidence remains tracked.
- Completed the physical EM500-CO2 calibration audit from Milesight ToolBox NFC screenshots.
  All eight identified units have CO2 and barometric-pressure compensation enabled, with Auto
  Background Calibration, Numerical Calibration, and all three numerical offset channels
  disabled. Retained the screenshot names, capture times, and hashes without copying sensitive
  network screens; no manual/factory action history was inferred and no physical or OTA
  calibration write was applied.
- Synchronized the isolated Iron Horse EM500-PP profile to Milesight's pinned current decoder
  and corrected its declared cadence from 3,600 to 600 seconds. The guarded apply validates
  current battery/pressure telemetry, stored-history timestamps, device metadata, and
  reset/status payloads; retains complete rollback state; and rereads the exact decoder,
  assignment, empty queue, and interval after the update. Correlated the first post-update
  pressure frame across ChirpStack, ThingsBoard, and InfluxDB, and verified that every retained
  raw payload decodes identically under the legacy and current codecs, so no historical rewrite
  or duplicate-producing backfill was applied.
- Restored ChirpStack-to-InfluxDB delivery with the replacement bucket-write token across all
  11 applications, verified exact write/read behavior through the least-privilege token/owner
  split, and correlated fresh EM500-CO2, ATMOS 41, and Apogee values and frame counters in both
  sinks. Bounded the ATMOS authentication gap at 10,486 ThingsBoard-only raw packets plus one
  status packet; no timestamp-drifting replay was applied without original ChirpStack event
  times. A fresh EM300-DI audit found that decoded ThingsBoard uplinks resumed after a
  frame-counter reset, then isolated their different application ID from the repaired tenant.
  The audit now reports this active-source routing split explicitly instead of clearing
  InfluxDB delivery merely because the configured but bypassed integration accepts writes.
- Synchronized the isolated Iron Horse EM300-DI profile to Milesight's pinned current decoder
  and corrected its declared cadence from 3,600 to 600 seconds. The guarded apply validates the
  official telemetry/history sample plus deployed conversion and reboot/status payloads,
  retains rollback state, and rereads the exact codec and interval. Live delivery still comes
  from a different ChirpStack application, so the source route must move into Iron Horse before
  end-to-end InfluxDB recovery can be claimed.
- Used authenticated ChirpStack global-admin readback to rule out an unassigned local EM300-DI:
  the server has one Iron Horse tenant, global search resolves the DevEUI only to its canonical
  application, and the live ThingsBoard application UUID returns `Object does not exist`.
  Retained the credential-free proof and narrowed the remaining repair to the second
  ChirpStack/gateway route or a physical OTAA reprovision after that route is disabled.
- Completed the unit-6 and unit-8 DR2 gates with 24-hour loss improvements from 14.19% to
  10.49% and 16.89% to 14.08%, respectively. Added a current 72-hour RF audit across all 27
  LoRaWAN registrations, including counter loss, RSSI/SNR, DR, profile/ADR assignment, the
  actual-power observability limit, and sole-gateway frequency balance. The evidence finds no
  fleet-wide interference signature but leaves eight weak paths, reinforcing the existing
  nearer/second-gateway recommendation without widening the approved DR2 allowlist.
- Added canonical `make format`, `make lint`, `make build`, and `make all` validation targets;
  the aggregate gate runs formatting, linting, the frontend build checks, and tests in that
  order. Explicit dependency, SDK, reference, runtime-data, and vendor exclusions keep the
  tools on repository-owned files; Better Auth checks and the standalone shell tests are also
  part of the canonical gate. Restored formatter compliance across Markdown, JSON/GeoJSON, and
  Python, resolved ShellCheck warnings, and fixed the COLMAP local-scratch destination plus
  CephFS password-obscuring exit propagation found by the expanded lint gate.
- Removed the final `IHV_UPLOAD/_sorted_data` compatibility paths from backup upload and local
  sorted-report alignment. The uploader now validates only the canonical `IHV/SORTED` tree, and
  completed correction rows outside the configured canonical root are rejected uniformly
  instead of silently accepting retired-prefix history.
- Consolidated ChirpStack device-event parsing, fail-closed freshness validation, base64
  decoding, and exact queue-item delivery correlation behind one shared production boundary.
  Split the duplicated initial/resume EM500 status state machine from CLI and fleet
  orchestration, migrated Milesight history and reliability commands to the same event
  contract, and preserved the durable status report schema while deduplicating resumed
  evidence.

## 2026-08-05

- Hardened the backup Mac's two-way `IHV-UPLOAD` agent against active camera-file races and
  macOS removable-volume privacy failures. The wrapper now defers files until they have been
  unchanged for 30 minutes and performs external state, quarantine-directory, initialization
  marker, and bootstrap-quarantine operations through the approved rclone executable.
- Added and published the public `Block Growing Degree Days` dashboard. Each of B North, F,
  Ca-Cc, and P now compares corrected upslope CO2-temperature GDD, upslope soil-temperature
  GDD, downslope CO2-temperature GDD, downslope soil-temperature GDD, and Weather Station GDD;
  one overview compares all four block-air averages with ATMOS 41 and KSTS, and a second
  compares the corrected block-soil averages with the same references. Air-derived curves are
  dashed, soil curves are solid, and a bottom guide describes every corrected line.
  Materialized 216 complete vineyard-local days across eight CO2 and eight soil devices (3,456
  records) with zero readback mismatches. CO2 units 5, 7, 6, and 8 begin March 26 and use 84
  days of KSTS + 0 °C pre-start baseline; units 3, 4, 2, and 1 begin January 1 and use none.
  The report records each exact native start and baseline interval. Later air gaps also use
  KSTS + 0 °C, while all summer soil gaps use the intentionally simple `KSTS + 4 °C` correction
  selected from the combined May–July +4.18 °C median/mean and retain explicit
  `KSTS-corrected(+4C)` provenance. Recovered the July 20–21 KSTS handoff gap from official
  NCEI daily summaries and refreshed both existing GDD sources through August 4.
- Embedded synchronized season-year dropdowns directly in both single-season GDD cards and
  removed the standalone year card. The multi-year comparison now highlights the focused or
  hovered line, mutes its peers, and exposes accessible per-line visibility toggles.
  Provisioned both tenant widget revisions, updated the live dashboard, and verified selector
  sync, highlight state, toggling, and anonymous rendering in the browser.
- Planned the active nested-Compose ThingsBoard CE upgrade from 4.2.1 to 4.3.1.3 against the
  official direct-upgrade contract. Added a guarded no-downtime backup command, active
  Kubernetes/Compose configuration snapshot, SHA-256 evidence, complete PostgreSQL restore, and
  isolated `UPGRADE_TB=true` rehearsal. The 608 MB dump restored successfully, all tenant
  entity counts and both tenant widget types survived migration, and the expected system widget
  catalog changed from 682 to 1,047 entries. Production remained on 4.2.1 and HTTP 200. Added
  the staged Angular 20 browser gate, precise production sequence, and database-aware rollback
  runbook; the existing live-file `rsync` is explicitly disqualified as a consistent database
  backup.
- Re-ran the read-only EM300-DI audit after advancing the task queue. No newer join or uplink
  exists: ThingsBoard still ends at `2026-07-31T18:36:15.588Z`, the server-side contract
  remains healthy, no downlink is queued, and physical Milesight ToolBox recovery remains
  required.
- Completed the unit-5 DR2 gate with an exact matched 24-hour improvement from 25/147 missing
  frame-counter uplinks at DR3 (17.01%) to 13/149 at DR2 (8.72%). Added transactional
  reconciliation for a drifted isolated profile, synchronized its five new `history_1_*`
  measurement declarations, and extended it only to EM500-CO2 units 6 and 8 after a clean
  preflight. ChirpStack and ThingsBoard correlated frame 4038 at DR2 for both devices, all nine
  Milesight queues are empty, and independent 24-hour evaluations are gated until
  `2026-08-06T18:50:06.070Z` for unit 8 and `2026-08-06T18:52:39.112Z` for unit 6.

## 2026-08-04

- Added the Apogee device to the canonical PostGIS sensor projection as `Apogee SU-221 UV`,
  co-located with ATMOS 41 in block `I` at 62.264 m NAVD88 ASL, with label `UV Sensor`,
  description `Apogee SU-221 UV Sensor`, and fix `RTK`. Renamed and synchronized the live
  ThingsBoard entity with the same GIS-backed metadata, then regenerated the CSV, telemetry
  inventory, dashboard mapping, and map GeoJSON. Also established a shared exclusion for
  `RS485-LS-US915` and `WT201-915M`, which are deployed at another location; workbook
  enrichment, CSV refresh, PostGIS adapters, dashboard-map generation, and ThingsBoard block
  sync now omit them by name or immutable DevEUI while preserving the source workbook.
- Converted the live PostGIS sensor-height contract and `GIS/IHV Sensors.csv` from ambiguous
  GPS ellipsoid heights to explicit NAVD88 altitude above sea level. NOAA GEOID18 corrections
  now produce 38 measured `altitude_asl_m` values. Apogee derives altitude from its co-mounted
  ATMOS 41, while `EM500-PP-4842` and `SenseCAP-S2103-CO2-1` derive 60.537 m from the nearby
  `SenseCAP-S2103-CO2-2` Office reference because their archived heights were zero
  placeholders. Only the two operational inventory-only devices remain `unknown`. Operational
  records retain measured or derived datum provenance, and the legacy altitude contract has
  been removed.
- Corrected the global GIS boundary taxonomy: the live 44-feature PostGIS projection now has 39
  physical `vineyard_block` rows and five `ugcs_route_boundary` mission envelopes for Big 1–4
  and C High PG. Nearest-block enrichment, field planning, and sorting exclude route envelopes;
  route evidence uses dedicated IDs/counts and cannot populate a block assignment. Removed the
  sorter boundary-type override, added a defensive mixed-source filter and audited loader
  reconciliation, regenerated the sensor CSV and typed frontend GeoJSON, and verified the live
  sorter export contains 39 blocks with no route-boundary leaks.
- Audited and regenerated `GIS/IHV Sensors.csv` from live PostGIS and ThingsBoard. All 43
  operational inventory rows now carry populated ASL-altitude and firmware columns; 41
  field-deployed rows have PostGIS coordinates and the two operational devices without a field
  fix use `unknown`. Corrected the stale SDI-12 units 2/3 placemark-name swap by immutable EUID
  and verified all dashboard-map locations match. Migrated the complete 13,788,996-byte June 24
  KMZ snapshot to PostGIS with byte-hash parity: 228 3D placemark features, 55 embedded
  resource payloads, 293 styles/style maps, 39 schemas, and 76 document/folder containers.
  Operational GIS consumers now read PostGIS; the checked-in KMZ is an archive-only migration
  artifact.
- Added live EM500-CO2 calibration, RF-pilot, retained-history, and device-local-history
  audits. Confirmed status exchanges on all eight nodes show that deployed `ff28ff` replies
  expose measurements but not calibration configuration; the current setting therefore still
  needs a physical ToolBox read unless an operator deliberately writes a known value. The
  18.1-hour interim DR2 result improved unit 5's matched 12-hour loss from 11/76 to 1/72 but
  remains gated until 24 hours, with 7/114 missing over the full available span. All 181,113
  retained ThingsBoard observations have exact four-measurement timestamp parity and no
  duplicates, and bounded `20ce` readbacks matched current device-local records across all
  eight sensors.
- Deployed a dedicated Coder 2.33.11 control plane at `https://ihv-cenic-coder.nrp-nautilus.io`
  with a three-instance operator-managed PostgreSQL cluster, TLS-required database connection
  Secret, generated ignored-file owner password, one-time Secret-backed owner bootstrap, and
  public login verification. The live path-based ingress avoids the absent NRP wildcard
  exception; a guarded wildcard overlay is ready after NRP supplies the ingress, certificate,
  and permanent-service exceptions.
  - Replaced the synthetic bootstrap address with the real `ihvcenic@gmail.com` owner login
    while preserving the generated password, and made `CODER_EMAIL` explicit in `.env`.
- Split the 421-line spatial boundary-fit module into direct footprint-construction and
  boundary-geometry owners. Spatial-record assembly now imports convex-footprint geometry from
  its canonical module, while the fit owner retains only report composition and best-match
  policy without a compatibility re-export.
- Split the complexity-16 Milesight history probe into guarded queue/stream orchestration and a
  direct correlated-event capture owner. Retained-uplink rejection, matching delivery evidence,
  command-response decoding, and terminal-state policy are now explicit production state
  transitions without changing the dry-run command, queue safeguards, or report schema.
- Split the complexity-18 ATMOS legacy-shift reconciliation function into a direct pure
  matching owner. Retained-row normalization, one-to-one near-window matching, delayed-value
  candidate indexing, and bounded delayed matching are now explicit stages, while packet
  decoding and missing-record planning retain their direct owner and the replay command and
  report contract remain unchanged.
- Split the complexity-23 Milesight DR2 pilot function into typed read-only planning and
  guarded execution owners. Fleet/profile validation and stable report construction now
  complete before mutation, while profile creation, allowlisted assignment, full
  persisted-state verification, and reverse-order rollback remain transactional without
  changing the CLI or report schema.
- Split the 428-line spatial assignment orchestrator into direct drone-footprint and point-vote
  policy owners. The public assignment API now only validates inputs, collects shared polygon
  evidence, and dispatches decisions while preserving assignment payloads, confidence rules,
  nearest-boundary review, route-boundary safeguards, and single-block source behavior.
- Split processed-unsorted pre-upload reconciliation into a typed, non-mutating report planner
  and a direct local executor. Completed sorting operations and safe relative paths are now
  resolved before filesystem mutation, while the executor keeps candidate ordering, idempotent
  destination handling, byte-verified duplicate removal, conflict quarantine, and dry-run
  behavior unchanged. The macOS nightly payload now installs both owners.
- Retired the completed ATMOS 41 air-temperature audit and correction stack after its tracked
  post-apply verification found zero remaining disagreements. Removed six one-time production
  modules and their correction-specific tests while retaining the live normalizer,
  missing-value replay, pre-correction snapshot, inverse-record apply report, and final
  verification artifact.
- Stopped the live ThingsBoard rule engine from invoking the obsolete `TEROS-22` child after
  every successful telemetry save. Its JavaScript transform consumed a stale `temperature` key
  and returned no transform envelope, producing one failure per message across unrelated
  devices. The existing snapshot-protected sensor-sanitizer synchronizer now disconnects only
  that exact post-save route, rejects unexpected topology, and preserves the canonical
  sanitizer-to-timeseries path.
- Split the 506-line EM300-DI audit into direct ChirpStack, ThingsBoard, InfluxDB, and pure
  report-policy owners. The executable module now only composes those providers and persists
  the redacted report; callers use the direct contract without compatibility exports, while the
  command, report schema, and read-only runtime behavior remain unchanged.
- Split the 639-line Milesight reliability command into direct ChirpStack device/profile
  management, isolated DR2 pilot policy, device-feature delivery/proof capture, and thin CLI
  coordination. Migrated the SE0X codec command away from the Milesight-specific owner and
  moved all programmatic consumers to the canonical modules without changing commands or live
  mutation behavior.

## 2026-08-03

- Added a full-width `UV-A Irradiance` history card to the live `Weather Station` dashboard.
  The generated card reads the canonical backfilled `data_uv_a_irradiance_w_m2` series directly
  from the dedicated Apogee ThingsBoard device in W/m² while preserving every existing
  user-arranged weather widget position. Assigned that source device to the dashboard's
  existing read-only Public customer so anonymous viewers receive telemetry; live browser proof
  rendered the seven-day curve and current summary values with no console warnings or errors.
- Repaired the live Apogee SU-221 decoder on its isolated ChirpStack profile. The node was
  already transmitting, but Dragino control bytes made the old byte-3 test unreachable, so only
  raw SDI-12 text reached the sinks. The guarded replacement preserves that text, removes the
  one-character sensor address, and emits canonical `uv_a_irradiance_w_m2` values in the W/m²
  units documented by Apogee. Retained positive and negative uplinks pass in JavaScript, the
  live profile update has a complete rollback snapshot and readback proof, and a reusable
  runtime audit correlates the canonical ChirpStack object with ThingsBoard. Re-decoded and
  wrote all 150,210 missing historical values from 150,239 retained raw rows, preserving their
  exact May 28–August 4 timestamps; the complete reread found zero remaining decodable gaps.
  The 28 omitted address-only responses carry no measurement, and the current ThingsBoard
  entity has no earlier source because it was created 47.834 seconds before its first packet.
  The same decoded object maps to `device_frmpayload_data_uv_a_irradiance_w_m2` for InfluxDB,
  whose write remains blocked by the previously identified fleet-wide shared-token HTTP 401.
- Added a read-only EM300-DI delivery audit and retained its credential-redacted live result.
  ThingsBoard has 5,770 frame-counter rows newer than the migrated ChirpStack database's stale
  2025-12-20 last-seen value, proving the device continued through 2026-07-31 before going
  silent. Verified that its enabled US915/OTAA server profile, keys, unique ThingsBoard token,
  empty queue, and all three application integrations are intact; the InfluxDB HTTP 401 is the
  existing fleet-wide shared-token failure. Documented the required Class A field recovery and
  explicitly guarded against a latent downlink or factory reset.
- Installed and configured the unbounded ChirpStack Python client dependency without extra
  lower pins on its generated-stub runtime, then added a guarded Milesight history probe and
  timestamp-idempotent ThingsBoard reconciler. A live fleet audit found no retained replay
  packet after either outage. A controlled EM500-CO2 repeat distinguished the original
  gateway-only `txack` from device receipt: the confirmed query produced `acknowledged=true`
  plus the documented `fc6b02` no-data response for a known recent ThingsBoard observation.
  Extended that proof to all eight EM500-CO2 devices and the active EM500-PP: every confirmed
  exact point returned `fc6b02`, and every hard-limited 20-minute range returned `fc6c02` with
  a matching device ACK and empty queue. The probe now rejects retained pre-query events and
  any diagnostic range over 20 minutes. A frame-counter and link audit also established that
  apparent 20-60 minute gaps are lost ten-minute uplinks concentrated on the weakest
  single-gateway links, not different report intervals or ThingsBoard delay. Applied an
  isolated profile to unit 5 without changing the shared profile. Live MAC-command evidence
  proved its initial supported-rate override did not constrain default ADR, so that misleading
  override was removed and a v4.19-default-equivalent custom algorithm is now the sole
  per-profile DR2 ceiling. A correlated ChirpStack acknowledgement and ThingsBoard readback
  then proved unit 5's frame-counter 3789 uplink at DR2 and started its 24-hour pilot window.
  Also confirmed that all nine active EM500 devices accepted Data Storage, Data Retransmission,
  and Rejoin Mode through correlated gateway transmissions, confirmed ACKs, exact device-side
  replies, and empty queues. Added a dry-run-first InfluxDB v2 token synchronizer after the
  upgraded server proved that all 11 applications use token authentication rather than the
  previously assumed v1 password contract. It preflights an empty write, preserves every
  non-token field, rolls back partial updates, and verifies all applications after apply. A
  credential-free fleet audit also confirmed current ChirpStack and ThingsBoard delivery for
  all 25 active devices, classified the stale EM300-DI and never-joined seismic device, and
  proved that the shared InfluxDB v2 token and current operator Flux query both fail with HTTP
  401; InfluxDB ingestion is therefore not restored. A user-authorized, bucket-write-only token
  creation attempt then received HTTP 401 before token issuance, proving the configured
  operator session lacks authorization-management permission; no ChirpStack application was
  changed. The synchronizer now also rolls every updated application back if post-apply token
  verification fails.
- Corrected the non-Milesight storage audit and applied the supported Dragino future-outage
  contract. Confirmed `SYNCMOD=1`, status activation, and `PNACKMD=1` commands on SDI-12 units
  4-6 and SE01 units 1-4 produced device ACKs, status packets, and the documented switch to
  confirmed uplinks. Restored all 14 active Dragino devices to a 1,200-second interval with 13
  timer ACKs plus frame-counter-aware behavioral proof for one missed RF slot, empty queues,
  and matching ThingsBoard delivery. SDI-12 units 1-3 remain below the datalog firmware
  minimum; SE0X has no documented storage contract; and the SenseCAP guide's offline `0x7f`
  examples are scoped to S2107 rather than the deployed S2103 devices. Retained the FPort 3
  replay guard until the deployed Dragino codecs preserve embedded timestamps.
- Upgraded the backup Mac's live ChirpStack service from 4.13.0 to 4.19.0 with a clean database
  migration and preserved rollback image/configuration/PostgreSQL/Redis bundle. Migrated Docker
  Desktop, its VM disk and socket, the Compose checkout, and every live bind mount from
  `johngraham` to admin account `ihv`; seven containers, tenant API, all 11 application
  integration contracts, all 27 devices, and fresh gateway uplinks passed after the move.
  Configured `ihv` macOS automatic login and Docker autostart, while recording that the login
  has not yet been reboot-tested and that FileVault is necessarily off. Patched the live SE0X
  codec's undeclared variables before the upgrade and verified all seven active codecs under
  strict JavaScript without changing the retained sample decode.
- Published the read-only `PurpleAir — Iron Horse Vineyards` ThingsBoard dashboard and its
  source devices through the tenant's Public customer. The tracked seven-chart export preserves
  PM1.0, PM2.5, and PM10 A/B channels and compares raw PurpleAir temperature/humidity,
  generalized estimated-ambient corrections, and proximal ATMOS 41 references over seven days.
  The aligned 336-sample audit found that the simple corrections leave 7.052°F temperature and
  28.394-point humidity mean absolute errors; a corrected 6.448°F overnight temperature bias
  grows to 15.939°F at 5–7 p.m., consistent with a solar or siting effect. An anonymous browser
  run rendered every live comparison value with no console errors or warnings.
- Added the vineyard PurpleAir integration around cloud sensor `286076`, with direct LAN
  discovery at `192.168.1.32`, raw A/B and confidence preservation, a dedicated ThingsBoard
  device, a bucket-write-only InfluxDB authorization, and a non-root ten-minute Kubernetes
  collector. Completed the user-directed, A/B-preserving historical replay with five
  rate-spaced coarse-to-fine API calls: 12,983 unique daily, hourly, and ten-minute
  observations from 2025-08-28 through the first live point were written to each sink with zero
  retries. Nine pre-migration live points were restored to InfluxDB, exact timestamp/value
  parity passed for every historical point in both sinks, and the resumed scheduled collector
  wrote its next point successfully to both.
- Removed three sources of noisy Kubernetes failure mail. Dagster run-pod health now exits
  before its five-minute Job deadline can revoke a delayed pod token, ignores generic Pending
  capacity queues without a concrete failure signal, and treats registry/network image-pull
  errors such as HTTP 503 as recoverable. Direct kubectl restart jobs now refresh their
  in-cluster credential across bounded retries, and a final alert includes the captured command
  stderr instead of `No captured stderr details were provided`. Python-wrapper CronJobs now
  launch the mounted `scripts` package as a module so regenerated ConfigMaps retain resolvable
  package imports.
- Applied the reviewed sorted-media decisions without overwriting the retained derivatives.
  Deleted the versioned Cd copy of `DJI_202512161124_005` after verifying all 1,324 direct
  objects against Ce, and deleted the versioned H5 copy of `DJI_202601081557_002` after
  verifying all 1,724 direct objects against H4. The rejected prefixes are empty; Ce and H4
  retain their independent derivative trees.
- Accepted the Ce `DJI_202512161124_005` / `DJI_202512161206_006` continuation by writing and
  verifying reciprocal plaintext markers. Sorted merge-time lineage detection now requires both
  marker files before classifying the relation as `tracked_combination`; accepted members
  become ready and no longer request marker creation. Immutable Dagster image
  `0afa6a2f5bf5...530c` was built by `build-ihv-map-dagster-20260803-combo-acceptance-013630`,
  deployed across the webserver, daemon, and launched run pods, and verified by sorted run
  `815d987e-8ff2-41c1-b81e-ae6ff7c0d0ee`. All 125 steps succeeded; the final report has 99
  ready sets, zero review-needed sets, zero mismatch rows, and two tracked Ce combination rows.

## 2026-08-02

- Hardened footprint assignment and set-relation reporting after live mismatch review. A lone
  contained field now remains the direct target despite normal adjacent-block overlap; an
  incomplete flight uses a strict GPS point majority instead of incomparable partial-boundary
  ratios. Ordered multi-route evidence now builds an independent footprint per section, and a
  split cannot execute until every media file has one destination and each partial section is
  completed by adjacent-set combination evidence. Complete sidecars are duplicated, child sets
  receive verified plaintext lineage markers, and split media carry source-lineage tags.
  Combination-only findings moved out of the mismatch artifact into
  `sorted-media-set-relations.*`, which also distinguishes tracked split/combination siblings,
  untracked legacy splits, and exact relative-path/byte-size true duplicates. Multipart-copy
  ETag layout differences no longer make a byte-for-byte inventory copy look like a legacy
  split.
- Invalidated both sorted and unsorted per-set report caches for the containment-first,
  strict-majority, route-footprint, lineage, and duplicate-classification semantics so live
  regeneration cannot reuse pre-refactor block suggestions.
- Deployed the final route-footprint/lineage runtime as immutable digest `4297a1f72788...21f3`
  from build Job `build-ihv-map-dagster-20260802-route-lineage-v3-221120`. Final sorted run
  `bc0bcd12-6931-4d5c-8e7c-ec024eedb6b7` and unsorted run
  `b157cff2-3e32-444f-8cb0-9e7c5b3fddc8` both succeeded. Live artifacts now keep the false-G
  flight on F, omit combination-only Ce continuation evidence from mismatch rows, retain only
  the true H4-majority H5 mismatch, and classify the 1,324-file Cd/Ce copy as a true duplicate
  using paths and sizes. The unsorted report contains 18 combination candidates, 31 split
  candidates, and 17 mixed candidates; none currently has safe ordered split sections, so no
  actionable split rows are emitted. Single-block I360, phone, and glasses records have no
  split candidates.

- Reworked sorted and unsorted media reports around capture-footprint containment. Drone sets
  now rank the smallest field or UgCS boundary fully contained by their GPS footprint, retain
  partial coverage for time-adjacent combination review, mark physically nonadjacent contained
  fields as split candidates, and preserve mixed combination-plus-split outcomes on the same
  source set. Footprints now segment implausible GPS jumps, trim short detached and H2/H4/I
  launch/landing endpoints, and keep substantive disconnected runs as separate hulls instead of
  bridging them with one convex polygon. I360, iPhone, phone, and glasses media is analyzed
  individually and then grouped into exactly one source/day/block action set; the former
  15-minute I360 grouping owners are retired. Report caches, review queues/tables, and sorted
  mismatch findings carry the resulting evidence consistently. The final immutable
  `a1e6cf09189f...35e4b` Dagster image is deployed. The regenerated unsorted queue exposes 18
  combination-candidate sets, 31 nonadjacent-boundary split candidates, and 17 mixed
  combination-plus-split sets, with no split candidates from single-block-only sources. The
  sorted report now suggests F instead of G for `F/2026-06-05/m3m/DJI_202606051257_004` after
  excluding its short launch and terminal GPS segments from footprint construction while
  preserving all 226 raw points as evidence.

## 2026-07-31

- Revalidated the recovered InfluxDB service and documented its rotated authentication
  contract. The local operator probe now targets the restored organization, while live ATMOS
  comparison isolated a ChirpStack integration-password cutoff from the still-current
  ThingsBoard series and records both credential owners required for recovery.

- Split ThingsBoard device-block synchronization into typed planning and authenticated
  execution owners. Target selection, GIS-backed update construction, ordered attribute
  cleanup/write, and conditional entity-label mutation no longer live in the CLI command or
  cross a string-keyed worklist, without changing flags, preview output, endpoint order, or
  live mutation behavior.

- Retired the mixed unsorted-media sorter runtime module. CLI construction and local defaults
  now have a direct owner, while source normalization, path validation, inventory timestamps,
  and ExifTool selection live with their discovery, run-setup, inventory, and GPS-settings
  owners. The one-use runtime record and aggregate import surface are removed without changing
  CLI flags, local/S3 routing, reports, or embedded-metadata fallback behavior.

- Normalized the previously tracked Prettier drift in `map/SCALEODM.md`, restoring the
  repository-wide documentation formatting gate.

- Refreshed four vulnerable transitive dependencies in the public-frontend build lockfile. The
  build toolchain now passes `npm audit` with zero findings, and its replacement immutable
  static image is deployed without changing the browser bundle.

- Removed the deprecated `@mui/base` dependency from the public map. Its sole timeline Slider
  consumer now uses a styled native range input with the same discrete date marks, labels,
  keyboard behavior, and accessible value updates; the audit-clean static image was rebuilt and
  deployed by immutable digest.

- Refreshed the field-capture planning cache from its canonical GIS sensor source after
  confirming the SDI-12 Cc/Weather Station assignments against the device inventory and live
  ChirpStack metadata; unassigned devices no longer appear as a vineyard block.

- Moved Dagster and nightly-sorter product source out of mutable Kubernetes ConfigMaps and into
  their immutable runtime images. Dagster now carries ingestion, shared MCP helpers, sorter/GIS
  packages, and fixtures in one artifact; sorter Jobs no longer reconstruct Python packages at
  startup. Both in-cluster builders resolve pushed tags to registry digests before rollout. The
  current Dagster, sorter, and public frontend artifacts were deployed by immutable digest, and
  28 unreferenced historical source ConfigMaps were removed after a live workload audit.

- Split map-ingestion CLI command ownership into direct catalog, intake, and derivative owners.
  Argument specifications and thin request adapters now live together by workflow, parser and
  dispatcher modules only compose their registries, and shared JSON result shaping has one
  focused owner. The mixed report-command facade is retired without changing the 19 command
  names, help text, flags, defaults, catalog-initialization phases, or output payloads.

- Split public-map dataset interpretation from raster rendering policy. STAC metadata, asset
  eligibility, stable naming, and render capabilities now live in a direct metadata owner,
  while labels, selectable indices, vegetation guidance, and TiTiler URL construction live in a
  direct rendering owner; catalog, state, browsing, and controls no longer import the retired
  mixed dataset module, without changing public routes, stored state, labels, or tile requests.

- Retired the aggregate MCP retrieval runtime. Shared settings now live in a direct config
  contract, cached dense/BM25 fusion and reranking live in a focused hybrid-search owner, and
  the MCP server composes search with parent-aware fetch directly. The former search/fetch
  facade and its compatibility surface are removed without changing tools, HTTP routes,
  ranking, path scoping, or result payloads.

- Split Dagster artifact S3 transport from generic location dispatch. JSON upload/download,
  same-parent batch reads, final report publication, endpoint handling, and bounded AWS retries
  now live in one direct transport owner; local JSON paths, remote dispatch, and best-effort
  cache behavior remain in the format-neutral artifact IO owner without changing artifact
  paths, payloads, or operator configuration.

- Split sorter media discovery into direct filesystem traversal, S3 key traversal, and shared
  source-to-set policy owners. Source filtering now happens before lazy media loading, and
  I360, Mini, M3M, generic routing, and run-wide set limits no longer have duplicated local/S3
  state machines; the mixed aggregate module is retired without changing discovered-set order
  or grouping.

- Consolidated the direct-ODM publication lifecycle under one documented state owner.
  Workspace-upload and COG observation, bounded automatic retries, public evidence, and catalog
  registration no longer live partly in the ordinary download/processor transition registry;
  both owners share one typed transition contract, while reusable range/TiTiler/spatial COG
  verification now stays with the existing sorted-ODM publication policy owner. Durable states
  and rendered Jobs remain unchanged.

- Split filesystem and live catalog persistence into typed dataset, related-record, STAC, and
  audit components. Shared ingestion flows now call those direct owners, the local and live
  roots retain only composition/lifecycle responsibilities, and the former aggregate store
  methods and mixed local support module are retired without changing CLI or persisted record
  formats.

- Consolidated duplicated Scout record browsing across the authenticated workspace and public
  map. Source inventory, filter fields, record summaries, media actions, transcripts, and
  playback now have one documented presentational owner, while each surface retains its
  distinct authentication, selection, route, and visibility policy.

- Split field-capture schedule policy from cached-payload orchestration. Drone calibration,
  block ranking, priority-tier aggregation, and weekly cadence scenarios now live in a
  documented pure owner; the command retains checked-in source loading and JSON persistence,
  preserves the generated planning payload, and no longer executes its entrypoint twice.

## 2026-07-30

- Split i360 schedule calibration into direct evidence-policy and reporting owners. Checked-in
  report timings and maintained manual observations now share one typed eligibility inventory;
  per-block overrides, exclusions, and acreage-rate aggregation are assembled separately while
  the planner composition root and generated payload remain unchanged.

- Split the public map's aggregate MapLibre configuration into direct basemap, catalog-raster,
  GeoJSON-source, reference-layer, and public-Scout specification owners. Runtime and
  synchronization consumers now import only their matching contract, while source IDs, layer
  styles, draw order, and public behavior remain unchanged.

- Consolidated MCP artifact indexer configuration behind immutable typed requests. Code, image,
  paper, and video entrypoints now receive one shared source/Qdrant/execution settings object;
  artifact extraction and chunking options remain in focused requests without changing CLI
  flags, summaries, discovery, or persisted index configuration.

- Split ATMOS 41 air-temperature correction planning from authenticated execution. Strict
  snapshot validation, ambiguity exclusion, and reversible record construction now live in a
  pure owner, while bounded retry writes and durable progress use a direct transport owner; the
  mixed correction module is retired without changing the CLI or serialized reports.

- Consolidated ThingsBoard telemetry partitioning in one pure direct owner. Authenticated
  replay/correction and device-token Weather.gov uploads now share positive-size validation and
  order-preserving slicing, while their HTTP transports retain only their distinct
  authentication and retry behavior.

- Split Weather Station telemetry-series specifications from mutable chart payload policy.
  Immutable series, imperial conversion, and axis contracts now live in a documented direct
  owner, while exported-template validation and widget mutation remain in a focused policy
  module without an aggregate re-export surface.

- Consolidated COLMAP and Nerfstudio runtime S3 upload policy in their shared pipeline helper.
  Upload enablement, destination construction, endpoint-aware retry dispatch, failure
  propagation, and successful-transfer timing now have one documented owner, while each stage
  helper retains only its artifact and log tree selection.

- Split Kubernetes resource-ratio manifest policy from its developer CLI. Recursive maintained
  manifest discovery, resource-block evaluation, and quantity normalization now live in a
  documented direct owner; the package command retains only arguments and terminal reporting,
  and both Make and the staged-manifest hook use its import-safe module entrypoint.

- Split authenticated ThingsBoard timeseries reads from ATMOS replay and hybrid-GDD domain
  ownership. Inclusive window planning, device query construction, HTTP dispatch, and row
  normalization now live in one documented direct owner; replay, read-only temperature audit,
  and daily GDD aggregation no longer import transport through another workflow or maintain a
  duplicate aggregate-query builder.

- Retired the inactive ScaleODM API submission seam from map ingestion. The public CLI no
  longer exposes `scaleodm-submit`, and the selected-set ODM Dagster job now connects its
  canonical plan directly to public-COG-gated STAC registration in a two-stage graph. Obsolete
  HTTP/report owners and submission config are removed while historical deployment manifests
  remain documented operational evidence.

- Split sensor-sheet row enrichment policy from authenticated source and CSV orchestration.
  Header normalization, ThingsBoard coordinate formatting, and application of KMZ, fix-quality,
  and block evidence now live in a documented direct owner, while the package command retains
  source loading and file writes without compatibility exports or CLI changes.

- Split the mixed Field Capture versioned-route module into direct capture, Scout, and media
  HTTP owners. The FastAPI composition root now registers each domain explicitly, shared HTTP
  policy is limited to the identity-dependency and non-enumerating 404 contracts, and the
  retired aggregate route module cannot return without a boundary-test failure.

- Split dashboard import payload policy from authenticated endpoint ownership. Create/update
  merging and Weather Station layout preservation now live in a pure direct owner, while
  dashboard title lookup and saves use the shared dashboard API owner; import, rename/replace,
  and comparison commands no longer route through an aggregate command facade.

- Split ATMOS 41 air-temperature matching from authenticated history auditing. Retained-packet
  decoding, one-to-one stored-row assignment, disagreement classification, and correction
  evidence now live in a pure direct owner, while the history owner retains only bounded
  ThingsBoard reads and checkpoint aggregation without changing the CLI or serialized reports.

- Split ordinary direct-ODM processor-script ownership from exceptional orthophoto recovery
  rendering. The batch process owner now retains only the standard full-workspace invocation
  and strategy dispatch, while a documented direct recovery owner validates measured settings,
  renders sequential or spatially tiled bands, and owns the embedded OBJ mesh tiler without
  changing generated Kubernetes Job scripts.

- Split the mixed ThingsBoard device inventory runtime into direct endpoint-query, normalized
  attribute-record, and telemetry-report owners. GIS loaders, device-block sync, and the
  telemetry-key command now import only their matching owner, and the aggregate module is
  retired without changing package commands or live API paths.

- Split the KSTS historical archive aggregate into direct source and normalization owners. NOAA
  version/URL selection, downloads, year ranges, and coverage reports are now separate from
  pure LCD parsing, unit conversion, daily fallback, and telemetry-key policy; the backfill and
  hybrid-GDD consumers no longer route through the retired mixed import module.

- Retired the completed ATMOS 41 one-time cleanup surfaces. The repository no longer ships
  predecessor decoder definitions, calculated-field deletion requests, the destructive
  normalizer CLI flag, or the obsolete persisted-rainfall branch remover; source-absence
  coverage protects the remaining script-test and snapshot-protected root-chain installation
  contract.

- Split Weather.gov reference-device lifecycle from Kubernetes collector deployment. The
  package command now composes direct ThingsBoard and secret-bearing kubectl owners, while the
  historical KSTS backfill reads its scoped token from the device owner without routing through
  the provisioner; the CLI, device, and generated cluster-resource contracts remain unchanged.

- Split Weather.gov station discovery and telemetry adaptation from observation HTTP ownership.
  The hourly collector now composes direct station, bounded source, finite measurement, and
  device-write owners staged in its ConfigMap without changing its CLI, telemetry keys, or
  report contract.

- Split I360 Kubernetes Job rendering into direct stage owners. Low-resource source download
  and verified publication now share a transfer owner, the GPU-scheduled Media SDK processor
  has an independent owner, and the manifest composes both through a narrow invariant module
  without the former aggregate renderer or any change to generated Jobs and CLI behavior.

- Split full-resolution COG Job rendering from direct-ODM workspace execution. The new direct
  COG owner now renders orthophoto download, bounded GDAL conversion, and verified upload
  containers, while direct-ODM Job rendering retains source transfer, processing, and workspace
  publication without changing generated manifests or scheduler behavior.

- Split derivative product policy from derivative-report orchestration. The new direct product
  owner now defines supported asset-class rules, deterministic planned Job rows, and I360
  MediaSDK output and processing contracts, while the report planner retains set eligibility,
  source extraction, metadata updates, events, and summaries without changing the CLI or
  generated report schema.

- Split Dagster run-pod freshness classification from pod/event health analysis. The shell
  transport now invokes separate documented policy owners for schedule/token trust and
  Kubernetes health diagnostics, while manifest coverage is isolated from shell integration
  tests and every maintained production Python module remains below 500 lines.

- Added a live CILogon callback verifier to the protected Field Capture deployment. The stack
  deployer now derives the exact redirect from Better Auth and fails when CILogon returns its
  HTTP-200 invalid-redirect page, while the operator guide records that the active JupyterHub
  callback must be preserved when support adds the map callback.

- Hardened `map-dagster-run-pod-health` against obsolete pods whose newly projected
  service-account token is already revoked. The checker now derives the CronJob schedule from
  the controller-assigned Job label and skips runs more than one cadence old before Kubernetes
  access, while current-run credential failures remain alertable. Live proof covered both an
  obsolete invocation that skipped before API access and a current invocation that completed
  the authenticated pod list with no launcher issues.

- Consolidated the two GDD widget-type provisioners into one documented persistence and CLI
  owner. The year-selector and multi-year package commands now supply only their distinct
  payload factories while sharing authentication, idempotent save-response validation, and
  durable report behavior without changing either command.

- Split the multi-year GDD tenant renderer assets from widget payload assembly. HTML, CSS, and
  JavaScript now live in one documented direct owner, while the widget owner retains the fixed
  timewindow, default configuration, widget-type descriptor, and dashboard-instance assembly
  without changing generated ThingsBoard payloads.

- Extracted Dagster run-pod health policy from the Kubernetes shell wrapper. A documented
  standard-library Python owner now classifies projected tokens, evaluates pod and Warning
  event payloads, and renders diagnostics, while the smaller Bash owner retains in-cluster
  kubeconfig, bounded kubectl retries, and temporary files. Deployment instructions now mount
  both owners without changing alert thresholds or output.

- Split Field Capture account handling from the authenticated workspace shell. Native and
  CILogon sign-in, registration, verification, password recovery/reset, and account messages
  now live in a direct account-card owner, while the workspace retains the session gate,
  guarded sign-out, and Scout capture composition without changing the field-workspace UI.

- Split Weather Station chart-series policy from widget composition. Typed series and axis
  specifications, imperial conversion scripts, cloned data-key construction, and rainfall
  semantics now live in one documented direct owner, while the widget owner retains stable IDs,
  titles, live-template composition, and the unchanged generated dashboard contract.

- Split GDD chart-series policy from widget and layout assembly. Post-processing scripts,
  telemetry data-key construction, and axis configuration now live in one documented direct
  owner, while the widget owner retains IDs, datasource binding, chart payloads, and layout
  cells without changing the generated dashboard.

- Split the mixed Weather.gov collector into direct observation-source and ThingsBoard
  device-token sink owners. The rolling collector is now a thin package command, the
  provisioner and historical KSTS backfill import their direct owners, and the ConfigMap stages
  the complete namespace package for the unchanged hourly collection contract.

## 2026-07-29

- Added the first guard against false `map-dagster-run-pod-health` authentication alerts from
  delayed terminating pods. The checker skips API access when its projected bound token is
  older than the five-minute Job deadline, and replacement concurrency prevents an
  unreachable-node pod from blocking every later ten-minute check. The narrow ConfigMap/CronJob
  update went live; automatic catch-up Job `map-dagster-run-pod-health-29756550` and the next
  regular 06:40 UTC run both completed successfully.

- Rechecked the blocked InfluxDB side of the ATMOS 41 audit. The authenticated inventory probe
  and independent health, ping, and sign-in requests all return HTTP 503 before authentication,
  confirming that deployment recovery—not a repository credential or query change—is required
  before the live series can be verified.

- Promoted process-environment normalization from the ingestion package to the map-wide
  `map.environment` owner. The upload watcher, Field Capture service settings, media worker,
  and STT runtime now share one strict bounded-integer parser while retaining their
  subsystem-specific configuration exceptions, and boundary coverage prevents the retired
  ingestion module or four local parser copies from returning.

- Split the mixed Field Capture `scout_records` persistence surface into direct `scout_events`
  and `scout_routes` owners, and moved public playback storage authorization to the existing
  `media_records` owner. API and media callers now select the owner matching the operation,
  while focused boundary coverage keeps the retired module absent and preserves the
  private-owner and explicit-public visibility predicates.

- Split Weather Station widget construction from dashboard export composition. Imperial
  conversion functions, telemetry-series policy, axes, rainfall accumulation, and widget
  assembly now live in a documented direct owner, while the smaller generator retains source
  validation, the unaggregated time window, saved-layout preservation, and CLI output without
  changing the generated dashboard contract.

- Split the oversized Growing Degree Days dashboard generator into direct widget-content and
  export-composition owners. GDD data-key policy, datasource binding, axes, chart payloads, and
  layout cells now live behind one typed widget/layout bundle, while the package command
  retains timewindow and JSON export ownership without changing the checked-in dashboard.

- Decomposed the 950-line mixed ATMOS replay implementation into direct replay-planning,
  temperature-audit, replay-orchestration, and shared telemetry-write owners, all below the
  500-line hotspot threshold. Temperature correction and hybrid GDD now use the shared bounded
  write owner directly, and boundary coverage prevents the retired aggregate exports from
  returning without changing any package command.

- Reconciled the current repository-wide formatting baseline across all 24 Prettier findings
  and the remaining notebook Ruff finding. Dashboard exports and documentation were formatted
  without semantic changes, while the YOLO26 vineyard workflow now documents the single
  repository-local import that must follow its mounted-path injection.

- Corrected all 3,468 existing ATMOS 41 `airTemperature` disagreements against their uniquely
  mapped retained raw packets. The set includes 3,414 proven retired plus-only splitter defects
  and 54 investigated cross-packet values that each have exactly one source packet within the
  10-second calculated-field write window. Seven snapshot-bound batches completed without a
  retry or failure, every original value remains in the rollback report, and a fresh
  full-history audit found zero remaining nearby-value disagreements.

- Revalidated the ChirpStack outage-gap recovery boundary. The tenant API still authenticates
  and all 11 applications retain InfluxDB, ThingsBoard, and global MQTT integrations, but its
  frame/event methods accept no selected historical window and retained nothing from the outage
  period. The configured InfluxDB query still returns HTTP 503, so payload-preserving recovery
  remains blocked on an operator-side frame-log or integration-archive export.

- Completed the final missing-only ATMOS 41 replay for `Solar`, `windSpeed`, `windDirection`,
  and `airTemperature`. Legacy calculated-field rows were reconciled with bounded timestamp and
  delayed-value matching so shifted or duplicate rows did not become false gaps. The run wrote
  6,687 values across 3,413 source timestamps with zero retries; an independent full-range pass
  found zero missing values across all 17 replay keys and 608,615 decodable packets.
  Existing-but-disagreeing temperature values were preserved for a separate snapshot-backed
  correction audit.

- Completed the idempotent ATMOS 41 historical replay for the clean `atmos41Precipitation` key.
  It wrote 477,311 previously missing timestamp-preserving values with zero retries, and a
  fresh full-range pass found zero remaining gaps across 608,530 decodable retained packets.
  February now has all 77,630 decoded points, with exact timestamp and value agreement totaling
  146.217 mm / 5.756575 in; genuine source-outage periods remain absent rather than being
  synthesized.

- Restored all 13 live ThingsBoard dashboards to their pre-change definitions and removed the
  unused custom date-range widget type. The 12 standard dashboards again expose the native
  toolbar picker; GDD retains its requested season-year selector. Added a v4.2.1 frontend patch
  that keeps the native picker while changing its inputs and fixed-range label to U.S.
  month/day/year formatting; rollout remains with the `nrp-thingsboard` deployment owner
  because the current Kubernetes identity has no workload access in that namespace.

- Added an independent multi-year cumulative GDD card to the public ThingsBoard dashboard. It
  overlays January 1–September 30 KSTS lines for 2020–2026 and a dashed corrected-ATMOS line
  for 2026, the only year with in-season vineyard coverage. The native SVG widget uses the full
  historical subscription regardless of the selected dashboard year and introduces no external
  chart-library dependency.

- Converted the public ThingsBoard `Weather Station` dashboard to imperial display units while
  preserving metric source telemetry: temperatures now render in °F, wind in mph, pressure in
  inHg, rainfall in inches, and lightning distance in miles. The selected-window rainfall
  function converts each raw millimetre interval before accumulating it, and the fresh live
  export matches the tracked definition.

- Added the public ThingsBoard `Growing Degree Days` dashboard with a 2020–2026 season-year
  dropdown and a January 1–September 30 view that excludes October 1. Historical years without
  vineyard telemetry plot KSTS alone; 2026 compares corrected ATMOS and independent KSTS
  cumulative base-50 °F lines, with matching daily GDD bars. Corrected ATMOS materializes 209
  complete days through July 28, preferring 186 vineyard daily means and explicitly filling 23
  gaps from KSTS. Each point also stores its selected mean temperature and source, and the
  fresh live export matches the tracked definition.

- Added the nearest KSTS comparison archive to a dedicated public ThingsBoard device. The
  official NOAA Local Climatological Data files contribute 2,392 daily records from 2020
  through July 19, 2026, including temperature, relative humidity, precipitation, and trace
  rain state. KSTS ASOS has no UV measurement, so the importer records that limitation instead
  of inventing telemetry. The KSTS cumulative GDD line contains all 200 contiguous 2026 archive
  days and stops before the current July 20–21 handoff gap between the lagging LCD file and
  rolling Weather.gov window rather than understating later totals.

- Extended the least-privilege hourly Weather.gov KSTS collector to preserve both Celsius
  temperature and relative humidity. Its verification Job wrote 2,166 observations from the
  API's rolling July 22–29 window, and the hourly Kubernetes CronJob keeps that separate
  reference device current for future archive reconciliation.

- Split the ATMOS 41 historical replay implementation from its package command. A documented
  direct owner now handles raw-packet decoding, missing-value reconciliation, chunk progress,
  and bounded ThingsBoard write retries, while the entrypoint retains authentication, argument
  validation, durable report persistence, and exit status without re-exporting the retired
  implementation surface.

- Consolidated map-ingestion process-environment normalization in one documented direct owner.
  Dagster configuration and standalone previews retain their strict boolean, integer, and
  store-root contracts, while review-action and embedded-GPS S3 clients now share the bounded
  positive-integer fallback instead of carrying duplicate parsers.

- Split optional STAC dataset enrichment from required metadata assembly. The base owner now
  handles readiness, required fields, identity, and source metadata, while a documented direct
  enrichment owner preserves geometry precedence, spatial evidence, I360 grouping and embedded
  telemetry, derivative jobs, and multispectral vegetation-index links.

- Moved editable review-sheet CSV parsing into a typed direct owner. Review-action input
  merging now consumes `ReviewSheetActions` instead of a loose dictionary, while direct form
  parsing stays in its smaller owner and every accept, approval, ignore, rejection,
  block-override, and split alias retains its established workflow behavior.

- Split split-candidate spatial matching and policy selection from report payload assembly. A
  documented typed analysis owner now handles preferred boundaries, route evidence, home-point
  context, dominance, and minimum-count gates while preserving I360 exclusion, section limits,
  overlap thresholds, and the serialized operator-review contract.

- Split direct-ODM execution-state advancement from per-entry planning and plan persistence. A
  documented transition registry now owns queued download, ODM, workspace-upload, COG,
  publication-retry, and registration states while preserving the direct Kubernetes fallback
  and every durable manifest state.

- Moved map-ingestion command registration, backend selection, and core request adaptation into
  a documented `cli_commands` owner. The process entrypoint now only parses arguments, invokes
  the selected owner, and renders JSON; all 20 command contracts retain their established
  catalog-initialization order without the test-only `run_with_args` facade.

- Split Field Capture versioned HTTP route binding from application assembly. The FastAPI
  composition root now owns only configuration, authentication, middleware, health, and
  lifecycle wiring, while a documented direct route owner retains every protected and public
  endpoint contract without restoring an aggregate service facade.

- Finished decomposing the Field Capture aggregate persistence repository into connection-bound
  direct owners. Session, track-point, and event writes now live in `capture_records`; private
  media identity and parent authorization live in `media_records`; and the aggregate retains
  only reconnection and schema composition without forwarding business persistence methods.

- Consolidated shared UgCS route CLI wiring in its direct source, coordinate, and output
  owners. The boundary and summary package commands retain their local/S3, endpoint,
  coordinate, and output behavior without duplicating option construction or importing defaults
  from one command into the other.

- Consolidated ThingsBoard rule-chain missing-connection insertion and JavaScript test-engine
  execution in direct shared owners. The ATMOS normalizer and documented-sentinel sanitizer
  retain their branch-specific scripts, messages, device metadata, and graph policies without
  duplicating endpoint payload or result validation.

## 2026-07-28

- Consolidated guarded one-decimal percentage calculation in the shared map-ingestion value
  owner. Best-fit analysis, split-section payloads, split-candidate messages, and sorted
  mismatch rows now share the same rounding primitive while retaining their established
  numeric-zero and blank-cell behavior for unavailable totals.

- Split the 517-line mixed review-table regression module into documented row-summary/owner-
  boundary, split-policy, and Markdown-rendering suites. The 10 prior contracts remain
  collected, every focused module stays below the 500-line hotspot threshold, and a
  source-boundary regression prevents the retired mixed suite from returning.

- Split the 549-line mixed live-catalog regression module into documented PostGIS/pgSTAC store,
  boundary/sensor source-adapter, CLI-option, and STAC serialization suites. All 21 prior
  contracts remain collected, every focused replacement stays below the 500-line hotspot
  threshold, and a source-boundary regression prevents the retired mixed suite from returning.

- Expanded local sorted-tree alignment and the backup pre-upload reconcile from the
  `IHV/SORTED/BLOCKS` child to the canonical `IHV/SORTED` parent. Applied mismatch reports can
  now move reviewed files into sibling `OFFICE` and `CREEK` destinations, including
  `/Volumes/ihv-s3/IHV/SORTED/CREEK/`, without treating them as outside the guarded root.

- Split the 558-line mixed Dagster run-config regression module into documented
  default/environment, per-set step, and top-level validation/smoke job suites. All 15 prior
  contracts remain collected, every replacement stays below the 500-line hotspot threshold, and
  a source-boundary regression prevents the retired mixed suite from returning. The
  documentation closeout also wrapped the map asset-organizer module summary, restoring the
  maintained-source Ruff gate.

- Split the 584-line mixed unsorted-intake regression module into documented path, metadata,
  cache, top-level workflow, set-record, I360, and Dagster-preview owner coverage below the
  500-line hotspot threshold. All 27 prior contracts remain collected without introducing an
  aggregate test-support facade.

- Split the 593-line mixed map catalog regression module into documented ownership-boundary,
  dataset/note contract, local catalog-store, and CLI suites below the 500-line hotspot
  threshold. All 19 prior contracts remain collected without an aggregate test-support facade,
  and a new boundary regression prevents the retired mixed suite from returning.

- Split the 674-line mixed direct-ODM batch-runner regression module into documented lifecycle,
  publication/operator-retry, and owner-boundary suites below the 500-line hotspot threshold. A
  focused Kubernetes/report test-support owner preserves all 13 prior contracts, and a new
  boundary regression prevents the retired mixed suite from returning.

- Split the 740-line mixed map frontend regression module into documented deployment, private
  Field Capture, public interaction, and catalog-rendering suites below the 500-line hotspot
  threshold. All 17 prior contracts remain collected without an aggregate frontend test-support
  facade.

- Split the 1,150-line mixed Field Capture regression module into documented configuration,
  persistence, media-workflow, and deployment suites below the 500-line hotspot threshold. A
  focused settings fixture now supplies their shared valid environment without rebuilding an
  aggregate test facade, and all 23 prior contracts remain collected.

- Consolidated S3 ETag cleanup and Finder/repository-placeholder filtering in one documented
  operational owner. Map inventory and review actions, sorter inventory and reuse, and storage
  alignment now share the same metadata contract, with the helper staged in Dagster,
  sort-unsorted, and installed macOS runtime bundles.

- Retired the catch-all Field Capture service facade. FastAPI now calls session, event, route,
  visibility, and Scout-query persistence owners directly, while the documented
  `FieldCaptureMediaService` retains only PostGIS/S3/media-queue orchestration. The deleted
  `map.field_capture.service` path is protected by an absence regression.

- Consolidated filename capture-token parsing, date/timestamp rendering, and stable file
  ordering in one documented map-ingestion owner. Sorted and unsorted scanners, review tables,
  split evidence, and split plans now share that contract without local parser or ordering
  helpers.

- Replaced per-object AWS CLI GET and PUT subprocesses in the shared sorted/unsorted
  embedded-GPS cache with one reusable direct-S3 client. Cache I/O now has bounded connection,
  request, retry, and pool settings while retaining local-cache behavior and best-effort S3
  miss/write semantics. Immutable image
  `sha256:9760c6f298082274c92428fe9d8dc850fa626c765e0634eb1f51ef79d5384f78` is live on the
  webserver, daemon, and run launcher. It read all 437 existing `Ce/2025-12-15/mini/images`
  cache objects in 55.714 seconds through one client, and cache-forced Dagster run
  `75eddd13-c3b9-41f6-a167-63687f896c01` rebuilt the 437-file set in a 65-second extraction
  step before publishing byte-matching nonempty proof reports.

- Applied the five reviewed sorted-media tag corrections: the two December image sets now share
  `BLOCKS/Ce`, the accepted Q set is under `BLOCKS/P`, and the two non-block sets are under the
  sibling `IHV/SORTED/OFFICE` root. The correction planner now routes both `OFFICE` and `CREEK`
  outside `BLOCKS` while preserving ordinary block destinations. Immutable Dagster image
  `sha256:0bc48c34c30a44e42c6cebdd3ea8251fa7e7df00a6d7aea6d7928aebfe9eb10f` is live on the
  webserver, daemon, and run pods. Sorted-metadata verification run
  `6bca43b7-d2a3-4649-bc81-a356a32dad06` regenerated byte-matching local and S3 artifacts with
  `flagged_count=0`, 125 ready sets, and zero review-needed sets.

- Closed the capacity-gated direct-S3 bisync follow-up on the backup Mac. The NVMe volume now
  has 3,356 GiB free, but the guarded reassessment proved the old agents should be retired
  instead of activated: the canonical sorted root has moved off NVMe, and the raw preview would
  compete with the external-volume upload owner. Both agents remained unloaded, the no-write
  preview was stopped, and their plists, wrapper, logs, and state were removed from active
  paths into a recoverable timestamped archive without changing local or S3 media. The separate
  initialized external↔NVMe upload agent was restored after live TCC attribution identified
  rclone as the denied client. Its binary mode and removable-volume approval are now correct;
  conflict scans and moves run through the same approved executable, scan failures propagate,
  both roots contain zero stranded conflict artifacts, and the hardened launchd run exited 0.

- Recovered the Dagster backlog after the CephFS/CSI stall and deployed immutable image
  `sha256:9a0fc58d99b97a784f2a8509d1b598dbdce83b65de3b11600d1217933a17458c`. Run monitoring now
  reconciles expired launcher Jobs, the direct-ODM schedule skips while an earlier run is
  active, and Kubernetes step health waits for terminal Job conditions rather than treating a
  retryable failed pod as a failed Dagster step. The bad-node exclusion now covers the
  run-worker and step affinity paths, including the node with the broken NVIDIA runtime. Live
  operator-review retry `4b866442-50c7-4c47-85c0-57ccf09e94ec` completed all 257 steps without
  failure and republished the local and S3 intake/review artifacts. Sorted-metadata retry
  `703f58f4-2545-4b99-ac8f-a3f38db57e18` then completed all 133 Kubernetes Jobs with zero
  failures and published byte-matching local and S3 metadata/mismatch reports. The run-pod
  health CronJob now replaces exit-255 or disrupted pods without repeating genuine checker
  failures, so isolated node/runtime loss does not discard an otherwise healthy check.

- Completed the live Dagster surface audit and deployed the current definitions as immutable
  image `sha256:40ef0054a6195af631acbdd93e18f69ac7ecaf45d0cc2d10880882f2de5d6554`. The UI now
  exposes 21 assets across eight purpose-specific groups, with the single-use operator-guide
  asset removed and the eight-stage production sequence retained. The mounted shared scripts
  contract now stages the canonical `s3_uri` owner; a scheduled direct-ODM run completed
  successfully on the replacement image.

- Made Dagster run-pod health alerts root-cause-bearing. Old Pending launcher Pods now inherit
  their newest Kubernetes Warning reason and message, so CephFS mount failures and similar
  pre-container stalls are reported as `FailedMount` instead of generic `Pending`. Live Dagster
  history confirmed the two July 24 alert runs later succeeded after the shared-volume stall
  cleared, and a deployed manual health Job passed against current cluster state.

- Completed the I360 raw-video derivative pipeline with split source-download, MediaSDK stitch,
  and publish Jobs. MediaSDK now uses software HEVC codec paths where Nautilus' isolated GPU
  allocation lacks NVENC while retaining GPU stitching and FlowState; multi-part sets are
  losslessly concat-copied after segment stitching. ExifTool 13.59 packages the complete source
  trailer into a deterministic, digest-verified XMP attachment. A live 7,680x3,840 HEVC/AAC
  proof from a GPS-bearing INSV published a nonempty 35,468,515-byte MP4 whose embedded 42 GPS
  fixes and 4,384 accelerometer/angular-velocity samples passed exact readback and decode
  validation.

- Normalized the tracked repository Prettier baseline across documentation, Playwright
  snapshots, dashboard and map data, frontend sources, and maintained manifests. Parsed
  JSON/GeoJSON/YAML values remain unchanged, and the formatted frontend and Python suite retain
  their existing behavior.

- Consolidated YOLO26 checkpoint SHA-256 calculation in the model-artifact owner. Provenance
  generation and detector activation now stream each checkpoint through the same
  implementation, and the in-cluster image build stages that owner with the runtime backend.

- Consolidated sorted-report mapping, false-like text, and non-negative integer coercion in the
  shared map-ingestion value owner. Metadata merging, I360 grouping, split planning, and
  mismatch artifacts retain their report contracts without local normalization helpers.

- Consolidated split-candidate and spatial-analysis positive-count parsing in the map-ingestion
  value owner. Malformed, zero, and negative payload values still resolve to zero before report
  filtering, while the six local helper copies are retired.

- Retired Field Capture's aggregate media-job forwarding facade. The service and worker now use
  the connection-bound queue owner directly, while the aggregate repository retains only
  connection, authorization, session, event, and upload-parent responsibilities.

- Consolidated Kubernetes Job stage labels, including optional scheduler resource-profile
  labels, in the shared map-ingestion support owner. Direct-ODM and I360 renderers retain their
  pipeline-specific names, stages, and resource choices without local label wrappers.

- Consolidated standard MCP indexer completion summaries in the shared CLI run specification.
  Code, image, and video commands retain the multiline `Indexing complete` output while PDF
  indexing keeps its compact `Indexed PDFs` summary explicitly.

- Consolidated CVAT base64 request-image decoding in the shared model-shim protocol owner. SAM3
  and YOLO26 retain independent inference backends and their established invalid-image message
  while no longer carrying duplicate Pillow conversion helpers.

- Consolidated scalar enum and ISO-8601 timestamp validation in the direct map-ingestion
  contract-validation owner. Dataset and operator-note contracts retain their independent
  schemas, public exports, and established error messages without local duplicate helpers.

- Consolidated ExifTool's missing-GPS sentinel handling in the sorter coordinate owner. Compact
  and expanded telemetry parsing retain their parsing and sampling behavior while sharing one
  documented `0,0` predicate; the former expanded-parser duplicate is covered as absent.

- Consolidated shared CVAT/Nuclio shim HTTP route registration. SAM3 and YOLO26 retain their
  independent app entrypoints, backends, metadata, and opt-in preload settings, while one
  documented FastAPI lifespan owner now provides discovery, invocation, error, and health
  behavior. Both image build paths stage that owner, and focused HTTP contracts run from the
  explicit FastAPI development test dependency.

- Consolidated common S3 URI parsing in `scripts.s3_uri`. Map ingestion, the sorter, UgCS
  source loading, and storage alignment retain their caller-specific listing and operation
  policies without local parser facades; the macOS nightly installer now stages the shared
  package dependency.

- Retired the Dagster review-table payload facade. Parallel-intake and operator-review assets
  now call the documented review-table artifact writer directly without changing generated
  files or materialization metadata.

- Retired the direct-ODM publication JSON-writer callback. Its publication owner now persists
  COG verification and registration evidence through the shared atomic JSON-object writer, so
  entry state transitions no longer carry an invariant writer dependency.

- Retired the direct-ODM JSON document facade. Batch lifecycle code now uses the repository
  JSON owner directly, whose documented atomic object writer preserves concurrent manifest,
  plan, and report persistence without a shared temporary filename.

- Consolidated ThingsBoard root-rule-chain metadata reads and graph primitives. The ATMOS
  normalizer and telemetry sanitizer retain their branch-specific updates while sharing root
  discovery, node construction, and connection checks without importing one synchronizer from
  the other.

- Consolidated ThingsBoard dashboard pagination in the direct dashboard client. Import matching
  and inventory/variable probes now traverse the complete tenant collection through one
  documented read owner, while the importer-local page scanner is retired.

- Consolidated Field Capture session and event ownership predicates in the persistence
  boundary. Aggregate, Scout, and media-parent authorization retain their private not-found
  behavior while no longer maintaining duplicate session SQL checks.

- Consolidated ThingsBoard device-inventory reads through the authenticated session request
  boundary. Inventory, GIS, and device-block consumers retain their public results, while
  paginated device, telemetry-key, and attribute requests no longer unpack connection fields.

- Consolidated the ThingsBoard device-block sync through the authenticated session request
  boundary. The preview and apply CLI contracts are unchanged, while the flattened transport
  wrapper and repeated base-URL, header, and TLS arguments are gone.

- Split review-action storage-alignment shell rendering from approval-plan artifact assembly.
  The generated executable retains its dry-run, conflict, path, and exit contracts and now
  documents its purpose, usage, environment variables, and exit outcomes in its header.

- Consolidated Dagster's repeated unsorted and sorted embedded-GPS environment defaults through
  one private scoped builder. Their public default dictionaries, environment-variable prefixes,
  cache roots, and distinct media-byte limits are unchanged.

- Consolidated artifact S3 URI classification and parsing in `s3_paths`. Dagster report
  transport and its direct report-writer and embedded-GPS cache consumers retain their local/S3
  behavior, while artifact batching preserves its object-key validation without a private
  parser.

- Removed the implicit direct-ODM publication-retry fallback. Only workspace-upload and COG
  retry states can render replacements; malformed manifest state now fails before any
  Kubernetes side effect.

- Consolidated per-set derivative source facts before product-rule expansion. Planned product
  rows retain their existing source, asset-class, set-ID, and destination contracts without
  repeatedly rebuilding them for every rule.

- Unified I360 exact-file and prefix-wide source downloads behind one rclone container renderer
  and a documented filter-script owner. The selected-input and broad-source filter contracts
  are unchanged, and the redundant selected-source container wrapper is gone.

- Consolidated the invariant rclone image, credential, shell, configuration-bootstrap, and
  mount envelope in `kubernetes_job_support`. Direct-ODM and I360 renderers retain their own
  commands, resource profiles, PVC choices, and COG init-stage configuration.

- Split direct-ODM per-entry source download, processing, workspace upload, COG/retry, and
  registration advancement from durable batch-manifest persistence. The runner now supplies a
  typed tick context while retaining the manifest and aggregate-report contract.

- Split bounded S3 ready-marker snapshot transport from the upload watcher's settings and
  durable cursor state. The Dagster adapter now imports each direct owner, and marker-trigger
  and queue scaling behavior is unchanged.

- Consolidated map-ingestion S3 URI parsing in `s3_paths`. Scanner, ready-marker watcher, and
  sorted-mismatch callers now use the direct owner while preserving their prefix and error
  contracts.

- Consolidated optional sorted and unsorted per-set cache JSON transport in
  `dagster_artifact_io`. Their cache signatures and raw or wrapped payload contracts are
  unchanged, while unavailable cache entries still fall back to fresh report generation.

- Consolidated selected ODM, selected extractor, and direct-ODM batch run-config envelopes
  through the shared Dagster `ops_run_config` owner. Their safe defaults and direct-ODM
  override contract are unchanged, and the builders no longer leak imported typing names.

- Retired the single-purpose `map_ingestion_00_start_here` Dagster guide asset and its
  synthetic dependency before intake. The production job now exposes only its eight numbered
  report stages; their stage previews still list the separate standalone operator jobs.

- Consolidated repeated default-to-Dagster-Field adapters for direct ODM, selected sorted ODM,
  and selected full-media extraction assets. Their local field sets and defaults are unchanged;
  the shared lazy schema owner now constructs the common Dagster configuration contract.

- Consolidated the I360 15-minute timestamp-adjacency rule in one typed ingestion owner. Sorted
  validation and unsorted action reports now adapt their distinct record evidence to that
  owner, while retaining their separate action identities, payloads, and file-parent behavior.

## 2026-07-27

- Split sorted-report I360 validation grouping from generic metadata payload assembly. The new
  owner now contains only timestamp clustering, grouped validation/action evidence, and grouped
  file-parent rewrites; report envelope construction and sibling split-finding suppression
  remain direct payload responsibilities.

- Split the ATMOS 41 legacy calculated-field audit and guarded deletion path into
  `atmos41_calculated_fields`. The normalizer CLI retains its existing flag and snapshot gate,
  while the focused owner prevents duplicate deletion requests for an exact selected decoder.

- Split Field Capture Scout visibility and route-query persistence into a focused
  `scout_records` owner. The aggregate repository remains the reconnect-aware composition root,
  while the service now consumes the focused owner directly for private/public event filters,
  visibility changes, public playback authorization, and bounded route context.

- Split Field Capture media-job persistence into dedicated `media_jobs` and shared
  `persistence` owners. The aggregate repository continues to compose the reconnect-aware
  connection and stable worker-facing API, while the queue owner now exclusively performs job
  enqueue, atomic leasing, completion, failure, and stale-lease recovery. API exception
  handling and the worker value type import their direct owners, and focused coverage protects
  the atomic `SKIP LOCKED` claim seam.

- Consolidated the shared CVAT/Nuclio function document, dashboard-version payload, and
  full-image mask RLE encoding used by the independently deployed SAM3 and YOLO26 shims. Both
  image contexts now stage the same documented protocol owner while their model-specific
  annotations, labels, and handlers remain separate.

- Consolidated the repeated Kubernetes Job envelope, resource requirements, rclone bootstrap,
  volume-mount, label, and bounded-name mechanics for direct-ODM and I360 MediaSDK manifests.
  Stage-specific renderers retain their distinct container contracts, resource profiles, PVC
  handling, and scheduling policies; focused regression coverage protects the owner boundary.

- Added an explicit I360 `--scratch-claim` / `MAP_I360_STITCH_SCRATCH_CLAIM` recovery override.
  It directs the source, GPU, and publication stages to the same validated alternate RWX
  workspace, so a bounded proof can bypass a separately unhealthy default claim without mixing
  stage state.

- Documented the I360 live-proof safety gate: a Bound CephFS claim is not mount proof, and a
  new stitch batch must wait for cluster CSI recovery when fresh events show multi-volume
  `MountDevice` failures. The current I360 source Job did not start its container, so no
  MediaSDK or artifact result was inferred from its failed Kubernetes Job.

- Retired the four legacy ATMOS calculated-field decoders (`solar`, `windSpeed`,
  `windDirection`, and `airTemperature`) after confirming they were exact partial duplicates of
  the live Gen2 normalizer. The snapshot-backed retirement path refuses to delete customized
  same-named fields, and the live normalizer remains the single decoder for all four outputs.

- Corrected Weather Station rainfall presentation without altering the ATMOS source scale. The
  global window now uses unaggregated telemetry, and the dedicated three-decimal millimetre
  rainfall axis exposes the selected-window total alongside the maximum individual interval.
  Lightning counts and distance now use separate axes. A raw-packet audit confirmed the
  documented 0.017 mm resolution and matching stored values, including a 1.224 mm interval.

- Preserved the user-arranged Weather Station dashboard layout in the checked-in live export.
  The generator and routine dashboard imports now retain live widget coordinates by default;
  `--replace-layout` is the explicit override for an authorized layout revision.

- Hardened the ATMOS historical ThingsBoard replay with bounded exponential retries for
  transient write failures. Its durable report now records retry counts plus the failed chunk
  and error before exiting, making every incomplete run safely diagnosable and resumable.

- Restored the Cc soil-matric probe to the live `Matric Sensors by Block` dashboard. The
  regenerated `Ca-Cc` card now binds its `matric_potential` series to `SDI-12-LS-US915-2`,
  matching the corrected device/block identity map and preventing the Cc assignment from being
  interpreted as the weather station.

- Added the Weather Station Rainfall card's programmatic selected-window cumulative total. The
  card uses the clean ATMOS interval source twice and applies a data-key post-processing sum in
  the browser, so it follows the global time range without writing derived telemetry or running
  a rainfall backfill. The interval and cumulative lines retain separate millimetre axes and
  the user-arranged layout.

- Guarded all ThingsBoard telemetry writes against documented unavailable/error sentinels.
  Dragino SE01/SE0X `0x0CCC / 10` now records an explicit unavailable status instead of a false
  327.6 C temperature; missing soil probes are likewise withheld. The same root-chain transform
  blocks TEROS 22, EM500-CO2, and EM500-PP error encodings. The ATMOS normalizer now omits all
  four Gen2 error codes while retaining the raw SDI-12 response for diagnosis. Live natural
  uplinks proved the new Dragino behavior, and the root-chain update is idempotent with
  snapshots kept in `tmp/`.

- Restored the complete ATMOS 41 Gen2 `R0!` telemetry contract in ThingsBoard. The scoped,
  versioned normalizer decodes the raw Dragino response into gust, vapor and atmospheric
  pressure, humidity, humidity-sensor temperature, both orientation axes, and north/east wind
  components while preserving valid zeroes. It passed the tenant's JavaScript engine and a
  natural uplink; the live Weather Station dashboard now exposes those values in dedicated
  widgets.

- Corrected the ATMOS 41 identity pair in the GIS/ThingsBoard device map, added a checked-in
  Weather Station dashboard export, and fixed rainfall presentation from an incorrect rounded
  `mm/hr` rate to two-decimal `mm / interval` accumulation. The metadata sync now supports
  targeted device-name writes, so this pair can be repaired without mutating the whole fleet.

## 2026-07-26

- Added the I360 Media SDK stitching execution path for planned panorama derivatives. The
  derivative report now records the `i360_media_sdk` processor contract, stabilized MP4 and
  validation sidecar outputs, and the source-download / Media-SDK-stitch / publish stage split.
  A new `i360-stitch-jobs` CLI writes directly applicable Kubernetes Jobs that keep heavy,
  GPU-scheduled SDK processing separate from S3 transfers, group common `_00_`/`_10_` raw INSV
  tracks as one SDK segment, and validate GPS/gyro metadata before publication. Its optional
  `--apply` execution path uses batch-isolated Job names and waits for each stage in order, so
  a GPU is never retained during transfer-only work and an old completed batch cannot be
  mistaken for a retry. An optional transfer-node pin can keep the two CephFS transfer stages
  off a transiently unhealthy worker without constraining GPU placement. The new I360 MediaSDK
  image build helper stages the Linux SDK zip from the local S3 mount, installs the packaged
  MediaSDK deb, compiles the packaged sample stitcher, and emits an immutable
  `MAP_I360_STITCH_IMAGE` digest.

- Hardened the local macOS S3 mount for bidirectional Finder and terminal transfers. The
  LaunchAgent now defaults to rclone `--vfs-cache-mode full` with a configurable 20G cache, and
  the root mountpoint watchdog recreates the unmounted `/Volumes/ihv-s3` directory before
  restarting rclone so macFUSE `Resource busy` leftovers do not strand the mountpoint.

## 2026-07-25

- Reworked the private field-capture workspace for long forms: its route now scrolls, sign-out
  is visible in the signed-in header, and standalone field notes gain a draggable/clickable GPS
  picker that keeps its numeric coordinates synchronized. The picker deliberately loads no
  catalog imagery while showing the vineyard-block and sensor reference layers; active Scout
  records still follow their live tracked point.

- Added and documented a pinned, authenticated `cvat-cli==2.69.0` operator path for the
  deployed CVAT 2.69.0 service. The reusable wrapper reads its dedicated API access token only
  from the namespace Secret, while the guarded configurator revokes and replaces only its
  dedicated owner token. Created the first semantic seed-label task, CVAT `6`, with 180
  selected rectilinear M3M RGB images across March, May, and July flights and editable canopy,
  ground/soil, sky/road, and trellis-row labels. The initial import remains an asynchronous
  CVAT worker operation. Paused the direct raw-I360 task imports after empty tasks `7` and `8`
  showed that CVAT's high-resolution video decoder is not a reliable sampler. The dedicated
  import worker now reserves 4 CPU/8 GiB and receives a post-Helm 60-second, five-failure
  liveness patch. Added a standalone raw-fisheye sampler that selects every 300th source frame
  outside CVAT, verifies and publishes 178 lossless PNGs plus a manifest under the existing
  `_cvat` S3 storage, then creates the CVAT seed task from those explicit cloud-storage images.

- Verified the live prerequisite for the first YOLO26m-sem training run. CVAT task `test` has
  zero annotations and no reviewed semantic dataset exists on the shared CVAT PVC or under the
  `_cvat/` S3 prefix, so the GPU training gate remains closed until a block/date-diverse
  PNG-mask seed set is reviewed and exported.

- Started the vineyard semantic-to-instance YOLO26 pipeline. The GPU JupyterHub image now pins
  Ultralytics 8.4.104 and packages a dry-run-safe `yolo26m-sem` workflow plus a reusable
  dataset validator. The first semantic contract uses lossless pixel masks for background,
  canopy, ground/soil, sky/road, and trellis-row, and rejects block/date leakage before
  training. A direct CVAT serverless gateway now aggregates the existing SAM3 interactor with
  independently staged YOLO26 detector services. Semantic predictions are explicitly recorded
  as review candidates, not synthesized instance labels for the later YOLO26m-seg unattended
  detector.

## 2026-07-24

- Fixed CVAT task creation at Helm revision 19 for large I360 source video. The 40 GiB,
  3840x3840 HEVC `.insv` import exhausted the former 2 GiB import-worker limit while CVAT built
  its default concurrent 36-frame chunks, which abandoned the RQ job. The single import worker
  now requests and limits 8 GiB while the server and other long-lived workers remain at the
  1-CPU/2-GiB baseline. The `.insv` startup hook now uses Python's standard MIME registry
  instead of importing CVAT before Django is initialized, eliminating the worker-startup error
  that could reject source media.

- Fixed the CVAT 2.69 task-page `data/meta` endpoint during an in-progress video import. Its
  handler left `media` undefined until a media type was assigned, causing HTTP 500 despite a
  healthy RQ decoder. The server startup hook now supplies empty metadata only for that
  transient state; server-only Helm revision 21 rolls the API independently of the active
  import worker.

- Tuned the live CVAT server Pod at Helm revision 17 to request exactly 1 CPU/2 GiB and limit
  CPU/memory to 1.2 CPU/2.4 GiB. The colocated nginx sidecar retains only the namespace-minimum
  1m CPU/5 MiB scheduling request, while CVAT's backend preserves its 1 CPU/2 GiB active limit.
  The in-cluster smoke request and public CVAT API both returned `200` after rollout.

- Completed the canonical sorted-media S3 cutover. The backup Mac checked 214,040 retained
  legacy-prefix files against its new local canonical tree with zero differences, copied 2.919
  TiB to `IHV/SORTED/`, and verified the canonical S3 prefix. Its updated no-delete nightly
  uploader is loaded and its full dry-run now reconciles safely before uploading `IHV_UPLOAD/`
  and `IHV/SORTED/` separately. It skips historical correction rows wholly inside the retired
  prefix while keeping mixed or noncanonical rows as hard errors. Direct two-way S3 jobs remain
  off because their no-write previews require more backup-disk headroom than is safely
  available.

- Rolled the Dagster webserver, daemon, and future run pods to immutable image
  `sha256:8a04de45530e04a46ea7a454ed2e1f006562e23d9844296a53e8ddd6b7d478df`. The live source is
  `s3://ihv-cenic/IHV/SORTED/BLOCKS/`; final in-cluster S3 verification found 214,141 objects
  (3,210,013,984,088 bytes) under `IHV/SORTED/`, including 211,777 objects (3,174,451,045,588
  bytes) in the runtime `BLOCKS/` subtree, zero retired-prefix objects, and healthy
  frontend/TiTiler endpoints. The latest `ihv-s3-to-cephfs-nightly` mirror also completed
  successfully. The capacity-gated direct-S3 bisync jobs remain intentionally unloaded and are
  now tracked as a follow-up rather than a cutover blocker.

- Refreshed backup-machine proof over the VPN hostname `ihv-mac-studio`. The live no-delete
  nightly uploader dry-run reconciled without local moves and resolved both raw `IHV_UPLOAD/`
  and canonical `IHV/SORTED/` destinations. Its external mirror has 12 TiB free, but the direct
  bisync roots use the separate `ihv-cenic-nvme` volume, which has only 367 GiB free. The two
  bisync agents remain unloaded: a guarded bootstrap dry-run showed pending copies and modtime
  updates, then was stopped without changing local or S3 data.

- Made every in-cluster Skopeo push emit `OK: image push complete: …` only after its copy and
  manifest write succeed. Recovery relays now also accept the archive's source image reference
  separately from their destination tag, permitting a verified archive to be retagged without a
  rebuild.

- Published and runtime-validated the YOLO JupyterHub image. Its baseline-resource smoke Pod
  verified the three packaged workflows in `/usr/local/share/ihv-notebooks`, all required
  packages, `jupyterhub-singleuser`, and both mounted data roots; single-user startup links
  that directory to `/home/jovyan/ihv-notebooks` for the JupyterLab file browser.

- Reduced CVAT's idle capacity at Helm revision 16: the server, all persistent queue workers,
  and the initializer use the 1-CPU/2-GiB baseline, while SAM3 is parked at zero until an
  annotation session explicitly needs its 4-CPU/24-GiB GPU model process. The initializer,
  in-cluster smoke test, and public API all completed successfully after rollout.

## 2026-07-23

- Made original Insta360 dual-fisheye `.insv` files usable as CVAT video tasks without
  transcoding: CVAT now registers the extension as `video/mp4`, and every backend pod mounts
  the authoritative IHV CephFS hierarchy read-only at its standard server-file path.

- Restored the CVAT SAM3 serverless path as a tracked, live deployment. Model artifacts now
  live at `_cvat/models/sam3/`, synchronize directly to node-local storage from S3, and the
  runtime has read-only IHV and CVAT CephFS mounts. CVAT reaches the shim through its
  configured serverless endpoint; capability-aware scheduling prevents unsupported legacy GPUs,
  and live function discovery plus a real box-prompt mask invocation succeeded.

- Hardened the Dagster run-pod health probe against transient cluster conditions. In-cluster
  runs now always use their projected ServiceAccount credential instead of any baked `kubectl`
  context, API listing has a bounded retry policy, and recoverable image-pull backoff waits for
  the existing pending threshold before alerting. This preserves alerts for genuinely stuck
  pods while avoiding false failures from short registry TLS retries.

- Began the guarded canonical sorted-media cutover: identity-verified local moves and a
  capacity-bounded S3 backfill populate `IHV/SORTED`, SHA-256-confirmed quarantine duplicates
  are reclaimed only after audit, and a continuation gates the retained-prefix S3 copy on local
  parity. Direct-S3 bisync jobs are staged but remain disabled pending both parity checks.

- Made Finder metadata non-media across the storage workflow: `.DS_Store` and AppleDouble `._*`
  files are excluded from alignment inventories, uploads, S3/CephFS copies, live cutover, and
  direct-S3 bisync, with no option to reintroduce them into a move plan.

## 2026-07-22

- Split local Splat video-frame processing from its CLI entrypoint. The documented direct owner
  now validates frame-selection settings, builds ffmpeg/ffprobe commands, parses probe
  metadata, and creates collision-free multi-video prefixes; the unchanged command retains
  argument handling, progress, and process reporting.

- Consolidated optional Pillow handling for MCP image extraction. Metadata, OCR, local
  captions, and base64 conversion use one documented dependency guard while preserving direct
  errors and the combined extractor's optional-OCR fallback.

- Moved map KML coordinate-ring extraction to the shared polygon geometry owner. The generic
  ElementTree helper and map forwarding wrapper are gone; KML, KMZ, sorter, and map consumers
  now use one documented ring-parsing contract.

- Split normalized KMZ point loading from sensor-sheet matching. XML/KMZ reads and point
  records now have a documented direct owner, while matching, formatting, fix-quality
  selection, and SE0X row expansion retain their sensor-sheet contract.

- Split i360 checked-in report and ffprobe-dump parsing from field-capture calibration policy.
  The schedule planner retains manual observations, rate selection, and summary assembly while
  a documented direct source owner supplies normalized evidence records.

- Consolidated root and import/export rclone mount command assembly. One documented helper now
  retains shared cache, macOS metadata, daemon, and error-reporting flags, while each mode
  retains only its path, cache, read-only, and volume-label policy.

- Split generic KML polygon parsing and planar geometry from KMZ label placement. The sorter
  now consumes the direct containment/bounds owner, while label anchors and guide lines retain
  their existing output without leaking polygon primitives through a label facade.

- Split MCP HTTP request processing from FastMCP route registration. The route owner keeps
  health, redirect, search, and fetch bindings, while a documented direct module owns
  authenticated field parsing and JSON response shaping without changing public HTTP responses.

- Split parent-aware MCP Qdrant fetch resolution from the cached hybrid retrieval runtime. The
  public runtime method retains its fetch contract while a documented direct owner handles
  parent promotion, path scope, payload shaping, and retrieval failures.

- Retired local image-build validation and name/tag cleanup from the splat image builder. It
  now sources the shared image-build helper used by other in-cluster builders, preserving
  required input validation and generated image/job naming behavior.

- Consolidated COLMAP and Nerfstudio periodic checkpoint scheduling under the shared image
  runtime helper. Both stages retain their existing interval environment variables, safety
  minimums, and stage-specific S3 upload behavior.

- Retired the aggregate splat shell facade. Entrypoints and indirect storage/sorter consumers
  now source direct scene identity/config, Kubernetes environment, and manifest Job owners;
  focused regressions keep the deleted facade absent.

- Split Direct ODM batch Kubernetes transport and COG publication from batch-tick coordination.
  The runner now retains durable manifest/tick and download-to-ODM decisions, while direct
  modules own Job API normalization, bounded publication retries, verification evidence,
  registration, atomic batch documents, and explicit retry/audit behavior without changing
  commands or deployment behavior.

- Split Python failure-log command orchestration from the wrapped-process owner. Target
  resolution, package environment, persistence, and alert invocation now have one documented
  direct module that is included in minimal-image ConfigMaps; the wrapper retains stream and
  temporary-bundle lifecycle only.

- Split generic ThingsBoard variable JSON traversal and data-key normalization into a
  documented direct owner. Dashboard summaries now retain only alias and reporting contracts,
  without re-exporting the traversal surface.

- Consolidated authenticated ThingsBoard dashboard reads and writes on the typed session
  request boundary. Inventory, variable, export, import, and replacement commands no longer
  rebuild URL, header, and TLS arguments after login.

- Replaced the duplicate ThingsBoard device-info session mapping with a typed inventory
  snapshot that retains the canonical authenticated session. Inventory requests and block sync
  now pass that session directly instead of rebuilding base URL, header, and TLS argument
  bundles.

- Consolidated InfluxDB inventory and variable probes onto one typed request context. Shared
  authentication/session bootstrap, organization selection, and JSON/Flux transport replace
  duplicated setup and long request-argument bundles.

- Retired the sorter’s generic drone-set dispatch and the legacy per-video M3M branch. Mini now
  calls its timestamp owner directly, while M3M stills and videos in one immediate child folder
  remain in the documented `folder-set`.

- Reconciled the public-map vegetation-guide regression with its legend-scale owner. The
  focused guard now verifies the control's ARIA association, click handler, and current CSS
  hook rather than the retired `MapApp` surface.

## 2026-07-21

- Retired the forwarding ThingsBoard dashboard JSON I/O facade. The device-health, block, and
  block/slope generators now use the repository's canonical JSON validation and writer
  directly.

- Split the mixed UgCS route geometry module into direct point-normalization, polygon-boundary,
  and block-coverage owners. Boundary KML export and route-summary CSV consumers now import
  only their required contracts, with regression coverage preventing the catch-all module from
  returning.

- Split the unified upload watcher into framework-free snapshot/cursor and queue-scaling owners
  plus its Dagster adapter. The adapter remains the only daemon/runtime owner, while direct
  tests protect the durable contracts and absence of the legacy mixed module.

- Consolidated the optional Scout-event date, type, severity, and source filters in the
  field-capture repository. Owner and explicit-public predicates remain at their separate query
  entry points, with regression coverage for filter order and the access-control boundary.

- Split direct-ODM Job rendering into focused manifest, resource-profile, and processor-script
  modules. The shared manifest envelope retains each stage's scheduling contract, while focused
  regression coverage protects manifest outputs, profile selection, and recovery scripts.

- Prepared the canonical sorted-media migration to `IHV/SORTED/BLOCKS/` without deploying it.
  Map ingestion, static ODM manifests, local reconciliation, backup-machine scaffolding,
  fixtures, operator documentation, and notebooks now agree on the target prefix. The staged
  uploader syncs the sibling `IHV/SORTED` tree separately, fails before either sync if the
  backup directory has not been migrated, and remains intentionally undeployed until the
  synchronized rollout.

- Deployed immutable field-capture API
  `sha256:c9d9ca1237eb246986c860a55877083034e4e386faefa3c42f8bb367a18675d1`, so the service now
  reconnects after a dropped process-owned PostGIS connection. The live health route and
  unauthenticated public Scout listing both return `200` after the rollout.

- Widened the public Scout accordion to match its three-column controls without horizontal
  scrolling, and grouped point visibility plus all record filters in an expandable **Filters**
  section.

- Added a consistently styled **Selection** label above the imagery, boundary, and sensor bulk
  action groups.

- Added UTC minute precision to imagery timestamps in the layer browser and active-layer stack,
  while retaining date-level grouping and timeline filters.

- Moved the vegetation-index guide's round **?** into the visible legend title, keeping its
  dialog control alongside the scale it explains.

- Made the field-capture repository reopen a dropped process-owned PostgreSQL connection before
  public or authenticated work resumes, preventing an idle database disconnect from turning the
  public Scout listing into a `500`.

- Made macOS storage-installer summaries aware of a preserved `upload.env`. Reinstalls now
  report that the existing configuration was retained and omit fresh-setup instructions; newly
  created credential scaffolds continue to show the required next steps.

- Fixed the macOS S3 mount watchdog's no-mount recovery path. A clean rclone exit after sleep
  or a network transition now causes the minute-level root watchdog to restart the user mount
  agent, rather than only recreating the empty `/Volumes/ihv-s3` directory; regression coverage
  protects both absent and stale-FUSE recovery.

- Pinned CPU direct-ODM processors to the verified `opendronemap/odm:3.5.6` GDAL toolchain
  after the H4 tiled-recovery renderer completed but the floating image lacked `gdalbuildvrt`.
  Every processor now preflights `gdalbuildvrt`, `gdal_translate`, and `gdalinfo`; the new
  explicit targeted-retry command creates a distinct Job, preserves failed-job evidence, reuses
  CephFS, and records the selected-set retry in the durable batch manifest and audit report.
  The H4 retry `map-odm-retry-drone-multispectral-20251216-h4-dji-2025-bba65695` is Running on
  `stratus1` after logging the verified tool paths.

- Restored the orphaned `ihv-cenic` NodeODM Service as a maintained, internal Deployment. The
  pinned upstream worker exposes the standard `/info` health API, persists API-owned task data
  on `nodeodm-results-pvc`, processes one explicitly submitted set at a time, and caps
  admission at 512 images, four ODM workers, and a 12-hour runtime. Its matching 4-CPU/16-GiB
  request and limit keeps the service bounded; large or multispectral sets continue through the
  size-tiered direct-ODM Job path. The unrelated raw `nodeodm-images-pvc` archive remains
  unmounted so it is not accidentally treated as a task.

## 2026-07-20

- Added an operator-selected spatially tiled ODM recovery for a measured four-band raster that
  exceeds NRP's 1-TiB per-Pod limit even one band at a time. It tiles each verified aligned
  Red, Green, NIR, and RedEdge mesh at the original GSD, mosaics each band, then streams the
  canonical four-band TIFF.

- Added the explicit `maximum-memory` direct-ODM recovery tier for a measured
  184-billion-pixel, four-band orthophoto: the NRP per-Pod ceiling of 16 CPU/1 TiB with the
  8-GiB GDAL cache cap and 16-way concurrency. It remains an operator-selected exception, never
  a source-inventory inference.

- Bounded direct-ODM's GDAL cache per size tier after a 32-CPU/160-GiB H4 run inherited a
  471-GiB host-memory cache target and was OOM-killed while rendering its orthophoto. Compact,
  balanced, and full profiles now cap that cache at 4, 8, and 16 GiB while preserving their
  matching 8-, 16-, and 32-way ODM concurrency.

- Added an explicit high-memory direct-ODM recovery tier for a confirmed orthophoto OOM after
  the normal cache-bounded profile: 16 CPU/192 GiB, 16-way concurrency, and the 8-GiB cache
  cap. It is operator-selected in the already approved manifest, never inferred for new work.

- Split direct-ODM source transfer into its own low-resource CephFS Job, so the size-tiered
  processing Job does not reserve compute while downloading. Complete small inventories now use
  8 CPU/48 GiB or 16 CPU/96 GiB profiles, while large or incomplete inventories retain the
  proven 32 CPU/160 GiB profile; ODM concurrency follows the selected CPU tier.

- Fixed direct-ODM COG recovery so conversion is an init stage rather than an uploader sidecar
  dependency: an OOM now fails the Job promptly instead of leaving upload waiting for an
  unwritten status file. The COG profile uses a 64-GiB, bounded-eight-thread GDAL worker, and
  the durable runner automatically retries failed or missing workspace-upload and COG stages
  twice before recording an explicit exhausted-retry failure; costly direct-ODM retries remain
  operator-controlled.

- Refreshed the approved direct-ODM tracker from live Kubernetes state: 42 of 45 direct-ODM
  Jobs succeeded, and the manifest had 36 complete public COG/STAC publications plus nine
  terminal failures. Retried all nine exact failed stages under audited manifest updates: three
  H4/F ODM Jobs, five COG-publication Jobs, and one workspace-upload Job. At
  `2026-07-20T19:35Z`, all replacements were running; successful ODM work was retained for the
  six publication-only recoveries.

- Added `map/WEBAPP.md`, a user-facing guide to the public map, imagery comparison,
  privacy-aware Scout sharing, and the account-scoped field-capture workflow; linked it from
  the map document index.

- Added `map/ARCHITECTURE.md`, covering the backup-to-S3/Dagster/catalog pipeline, public and
  private serving paths, security boundaries, immutable rollouts, and operator procedures.

- Made all enabled catalog imagery layers fully opaque, preserving date selection and
  draw-order comparison as the ways to distinguish overlapping captures.

- Renamed the public-map entry controls to **Workspace** and **Imagery**, and aligned all
  top-bar accordion trigger text with the Workspace control while retaining each accordion's
  own surface and interaction styling. The immutable frontend rollout is live and
  browser-verified.

- Added an upper-right vegetation-index guide with a round help control, native modal, and
  concise NDVI, NDRE, GNDVI, MSAVI, EVI, NDWI, and VARI interpretation notes. The immutable
  frontend rollout is live and browser-verified.

- Fixed field-capture read transactions so public Scout queries no longer retain PostgreSQL
  relation locks between requests. Rolled out the immutable API image and verified the public
  proxy health route plus the absence of idle-in-transaction sessions after a live public read.

- Refined the public map's control hierarchy: the field workspace now uses the shared Shadcn
  button, long active-layer stacks are bounded, controls fit the responsive map shell, and the
  imagery timeline exposes its selected capture date.

- Replaced and removed field-capture's two KEDA ScaledObjects in favor of a deployed unified
  Dagster-daemon watcher. It arms safely from the current S3 ready-marker snapshot, starts the
  catalog-only production pipeline for later complete batches, and has a daemon-only scale
  permission for the internal worker and GPU adapter; the adapter retains its CUDA-safe
  `librosa`/Numba cache workaround.

- Retired the unadvertised sorted-registration source override. Dagster registration now shares
  `MAP_SORTED_MEDIA_URI` with sorted-metadata reporting; a deliberate different source belongs
  in the per-run `s3_uri` config, not a hidden process environment fallback.

- Retired the map ExifTool runtime environment fallback. Embedded-GPS extraction now invokes
  the packaged PATH-resolved `exiftool` command unless its direct API injection is used; the
  unadvertised `MAP_EXIFTOOL_CMD` override is gone with source-boundary coverage.

- Retired paused ScaleODM task-level S3 overrides. The retained API plan now sends only task
  identity, S3 prefixes, and processing options; the ScaleODM deployment alone owns endpoint,
  region, and credentials.

- Retired the sorted-mismatch AWS CLI configuration override. The approved-correction request
  and Dagster job now use the shared `MAP_AWS_CLI`/`PATH` command owner instead of accepting an
  unadvertised per-job executable or hard-coded image path.

- Retired live-catalog psycopg2 JSON-adapter fallbacks. Field-capture and Dagster live writers
  now require their packaged driver for JSON adaptation; the Dagster image declares that
  runtime dependency directly, and boundary tests prevent raw Python mappings from returning.

- Retired the map CLI live-store capability shim. Boundary and sensor loaders now use the
  explicit initialized PostGIS/pgSTAC store contract, reject local stores before reading input,
  and no longer probe generic catalog backends for optional persistence methods.

- Retired map-ingestion AWS CLI environment and image-path discovery fallbacks. Map S3 command
  owners now use an explicit `MAP_AWS_CLI` or the PATH-resolved `aws` executable, and sorted
  mismatch correction uses that shared contract rather than its own environment lookup.

- Retired generic Dagster artifact and final-report environment aliases. Intermediate paths now
  use `MAP_DAGSTER_ARTIFACT_ROOT`, and unsorted, sorted, and review-action publication retain
  only their scoped overrides; a boundary regression keeps the retired shared aliases absent.

- Retired the unused Nextcloud public-share client. The direct S3/CephFS cutover now has no
  standalone share-listing CLI, URL parser, or public WebDAV transport in the repository; an
  absence regression prevents the retired modules and operator documentation from returning.

- Retired the legacy `GIS/BLOCKS` per-block KML extract. The sorter and UgCS summary CLI now
  use an explicit KMZ boundary source, live PostGIS export writes one transient KMZ for
  Kubernetes runs, and the 39 duplicate checked-in KML files are gone with a source-absence
  regression.

## 2026-07-19

- Retired the map `insta360` source alias. Raw intake, metadata, spatial filtering, review, and
  split policy now require canonical `i360` source tokens; operator docs retain Insta360 only
  as the camera product name, and a regression keeps the alias absent from policy owners.

- Retired the FastMCP tool-registry compatibility fallback. The MCP server now requires FastMCP
  v2, validates its fixed tool contract through public `get_tools()`, and no longer silently
  skips validation against old `tools` or `_tools` fields.

- Retired the I360 segment-grouping facade. The temporal-spatial grouping owner now directly
  normalizes ready intake records and adds catalog annotations; current-intake and
  merged-report paths import it directly, and a source-absence regression prevents the
  pass-through module from returning.

- Retired map-intake suffix-preserving Insta360 LRV compatibility. Intake grouping and sidecar
  association now accept only canonical capture-level `LRV_..._01_NNN.lrv` objects, while
  segmented INSV media still group normally; the live unsorted inventory has no legacy proxies.

- Retired suffix-preserving Insta360 LRV proxy lookup. Discovery, ExifTool GPS extraction, and
  reuse fingerprints now use one canonical capture-level LRV name; the live unsorted I360
  inventory has no legacy proxy objects.

- Retired legacy Mini non-DJI fallback grouping. The standalone sorter and map intake now share
  the DJI timestamp/index contract and reject unsupported Mini media instead of silently
  applying folder or per-video behavior; live unsorted inventory contained no meaningful
  exception.

- Retired generic map-ingestion Postgres and artifact S3 environment aliases. The live catalog,
  sorter boundary export, and Dagster artifact I/O now consume only the canonical `POSTGRES_*`
  and `S3_ENDPOINT_URL` contract; the PostGIS manifest documents retained `PG*` keys as
  third-party pgSTAC/stac-fastapi requirements rather than IHV fallbacks.

- Retired generic S3 failure-log environment fallbacks. Bash, Python, rclone, and manual
  inspection now use only `LOG_S3_*` settings; every deployed failure-log wrapper maps the
  existing Secret endpoint key explicitly, and the manual checker reuses shared credential
  loading rather than its duplicate decoder.

- Retired the MCP LaunchAgent global-Python fallback. Installation and runtime now require the
  repository virtualenv, so the local MCP/ngrok pair cannot silently start under an arbitrary
  interpreter; the MCP runbook and missing-venv regression use the same contract.

- Retired failure-log persistence helper-path overrides. Local Job tools, the CronJob wrapper,
  MCP restart validation, and the generated ConfigMap now use the colocated persistence owner
  through `job_failure_logging_common.sh`; end-to-end tests retain real persisted-bundle
  coverage.

- Retired the generic Dagster boundary-source environment alias. Unsorted, sorted, validation,
  and production jobs now use only their scoped `MAP_*_BLOCK_KML_DIR` settings or the built-in
  cluster KMZ default; deployment and boundary-source guidance no longer distribute the alias.

- Retired the field-capture generic S3, AWS, and PostGIS environment fallbacks. The API,
  migration, and media worker now receive explicit `FIELD_CAPTURE_*` settings mapped from the
  existing shared Secrets, with configuration and manifest boundary coverage.

- Retired local S3-mount rclone binary overrides and private-path fallbacks. Manual root and
  import/export mounts now use the same PATH-resolved `rclone` contract as the macOS installer
  and LaunchAgent, with regression coverage for both Linux mount flows.

- Added private opt-in Scout mode to the field workspace. It records an owned GPS track at a
  bounded cadence, keeps notes geolocated to that track, and turns browser audio/video streams
  into geolocated scout events that use the existing signed upload and Canary STT queue.

- Fixed Scout-session persistence by registering PostgreSQL UUID adaptation before API writes.
  The workspace now keeps a clearly labelled standalone note form available without a session;
  an active Scout session can be selected only when GPS tracking, route context, or browser
  media capture is wanted.

- Added a private Scout records layer with date/source/type/severity filtering, selected note
  and transcript details, expiring photo/audio/video playback, and compact route context. All
  reads remain restricted to the signed-in owner; a future multi-user view needs a sharing
  policy.

- Added an explicit per-record public/private Scout visibility setting and a public map layer.
  Owners can share or withdraw one event without relaxing private owner checks; the credential-
  free public path filters deliberately public entries by date, user, source, type, and
  severity, renders severity-coded MapLibre points, and rechecks public visibility before
  exposing selected notes, processed media playback, or a bounded route context.

- Replaced the plain Field workspace link with a Scout button styled to match the layer
  controls.

- Defaulted the native MapLibre attribution control to collapsed and right-aligned the map
  brand so it no longer overlaps the layer-control cluster.

- Replaced the expanding, draggable imagery timeline card with a compact fixed control. The MUI
  Slider now owns the discrete timestamp marks, keeping every enabled capture date visible
  directly on the timeline while using far less vertical space.

- Simplified public-map corner controls: removed the redundant static attribution badge and
  replaced the Basemap text strip with a MapLibre-style map-icon button below navigation. Its
  Street, Topo, and Satellite choices expand downward while the native attribution control
  stays available.

- Fixed native field-workspace email verification URLs that duplicate the `/api/auth` proxy
  prefix. The broker now collapses the repeated path, and successful native registration ends
  on a dedicated confirmation screen that explains the email-verification next step before
  sign-in. Its callback URL retains that state across an auth redirect or page reload.

- Retired the relay-job wait-helper fallback. Image-push recovery now invokes the canonical Job
  waiter with its existing four-hour timeout; the override and duplicate polling diagnostics
  are gone, while relay guides and regression coverage use the direct owner.

- Retired macOS mode-installer facade scripts. The three forwarding installers are gone;
  storage guides, launchd templates, and recovery text now use the canonical `install.sh` mode
  flags, with a direct-boundary regression protecting the simplified interface.

- Retired the Splat build-context archive/upload facade. The unreferenced wrapper is gone;
  Splat operator guides now pair an explicit tar archive with the canonical archive uploader,
  and regression coverage keeps the retired executable absent.

- Retired in-cluster image-builder helper executable overrides. MCP, map, and restart-tools
  builders now call the checked-in build-context upload and Job-wait owners directly; one
  regression keeps the five build paths on those canonical helpers.

- Retired map-image registry-probe executable override paths. Frontend and field-capture image
  builders now run `scripts.dev.gitlab_registry_v2_probe` as a package module; regression
  coverage and map build guidance keep the canonical command in place.

- Retired the sorter PostGIS boundary-export direct-script invocation. The manual Job and
  nightly CronJob now run the staged `scripts.ihv_sorter.postgis_boundaries` module; regression
  coverage and operator guidance keep that package command canonical.

- Retired failure-log executable override compatibility paths. Python and shell wrappers now
  invoke package-owned persistence and alert modules directly; the ConfigMap, tests, and
  operator guide no longer retain `PERSIST_PYTHON_K8S_LOGS_HELPER` or `FAILURE_ALERT_HELPER`.

- Removed the obsolete Dagster image-marker assertion from the runtime-cap regression. It now
  validates the supported image capabilities and sorted step-pod configuration without pinning
  a retired rollout label.

- Retired the top-level sorter import bootstrap. Sorter code, map consumers, test imports, and
  Dagster/Job launch paths now use `scripts.ihv_sorter`; deployment stages an explicit
  `scripts` package and no test or runtime entrypoint prepends `scripts/` to `PYTHONPATH`. The
  shared failure-log helpers now use the same package identities and ConfigMap staging.

- Retired MCP operational-script CLI facades. The SSE smoke probe and Qdrant count probe now
  use package-owned `python -m ihv.*` commands; the runbook and boundary regression no longer
  retain direct script paths.

- Retired the value-only embedded-GPS altitude compatibility contract. Local/S3 extraction,
  ExifTool parsing, sidecar parsing, unsorted intake, and summary aggregation now use only
  provenance-aware altitude samples, without duplicated raw values or wrapper APIs.

- Retired the sidecar-GPS value-only altitude compatibility input. The report owner now accepts
  only provenance-aware parsed samples, keeping the summary path private and aligned with the
  current sidecar parser contract.

- Retired the MCP data-preparation script CLI facades. PDF extraction, chunking, embedding, and
  Qdrant upsert now run through package-owned `python -m ihv.*` commands; the pipeline guide
  and boundary regression use the same paths without retained scripts.

- Retired the MCP indexing-script CLI facades. Paper, code, image, and video indexing now run
  through package-owned `python -m ihv.index_*` commands; the GPU Job, runbook, and regression
  coverage use the same paths without retained scripts.

- Retired the dashboard coordinate-tool direct-script bootstrap. Comparison and CSV-update
  commands now use canonical `python3 -m dashboard...` entrypoints, with runbook guidance and a
  boundary regression preventing runtime `sys.path` mutation from returning.

- Retired storage direct-script import bootstraps. Backup reconciliation and sorted alignment
  now use `storage.scripts` package imports and `python -m` entrypoints; the macOS payload,
  operator guidance, and regressions all use the same package hierarchy without `sys.path`
  mutation or loose sibling copies.

- Retired stale Job-helper source fallbacks. `check_job.sh` now loads its Splat config owner
  directly, and the Bash CronJob wrapper requires the paired job-resolution helper already
  supplied by the generated failure-log ConfigMap, with source-boundary regressions for both.

- Retired inherited sorted Dagster step-pod settings. Unsorted extraction now owns its complete
  `MAP_UNSORTED_MEDIA_*` environment contract in code and every live runtime manifest, so
  operators can tune it independently without changing the deployed values.

- Retired the MCP server script facade. Local, container, Kubernetes, launchd, and Supervisor
  startup now invoke `python -m ihv.mcp_server`; the delegating script is gone and a regression
  protects every direct runtime command.

- Retired the review-action CLI S3 compatibility runtime. The image-required boto3 client now
  solely owns guarded copy, source-delete, and rollback actions; the CLI dispatcher, injectable
  command transport, and runtime selector configuration are gone, with direct-owner regressions
  protecting the boundary.

- Retired the splat CLI dynamic-bootstrap facade. Local scene-config and frame-extraction
  commands now use direct package imports and canonical module entrypoints, while a regression
  prevents the removed `runpy` path-mutation bridge from returning.

- Retired the operator-script subprocess bootstrap facade. Retry and diagnostic commands now
  import their direct owners, build and documented commands declare the required package paths,
  and a regression prevents the path-mutating bridge from returning.

- Retired the MCP script-local `sys.path` bootstrap facade. Nine entrypoints now use explicit
  local and container `PYTHONPATH` configuration, while a boundary regression prevents the
  deleted bootstrap and hidden path mutations from returning.

- Retired the sorter direct-execution bootstrap shim. The Job and CronJob now run the canonical
  package entrypoint, asset staging no longer carries the path-mutating helper, and a
  regression keeps the module and fallback references absent.

- Retired the development-script direct-execution bootstrap shim. Kubernetes and GitLab
  registry diagnostics now use canonical `python -m scripts.dev...` commands, while a boundary
  regression keeps the path-mutating fallback module absent.

- Retired the ThingsBoard direct-script bootstrap shim. Dashboard commands now use canonical
  `python -m dashboard.thingsboard...` entrypoints, while a boundary regression keeps the
  path-mutating module and its fallback imports absent.

- Retired the duplicated GIS direct-script bootstrap facades. Eleven KMZ, route, enrichment,
  and dashboard modules now use package imports, operator docs use canonical `python -m GIS...`
  commands, and a boundary regression keeps the removed `sys.path` shims absent.

- Retired the review-action CLI `CommandRunner` facade. Request, report, copy-execution, and
  runtime-dispatch modules now use `s3_cli.AwsCliTextRunner` directly, while a boundary
  regression keeps the former compatibility export absent.

- Retired the field-capture service exception facade. The API imports
  `FieldCaptureNotFoundError` and `UploadValidationError` from their repository and storage
  owners; the service now exposes only its orchestration contract, with a regression preventing
  those compatibility exports from returning.

- Retired the redundant Makefile S3 forwarding aliases. `s3-mount` and `s3-unmount` now call
  their script owners directly; the unreferenced `s3`, `s3 mount`, and `s3 unmount` target
  shims are gone and a regression keeps those compatibility names absent.

- Retired the generic `NAMESPACE` fallback from all failure-log wrapper families. Workloads use
  the Downward-API `POD_NAMESPACE`; manual invocations may use `K8S_NAMESPACE`, and the
  generated ConfigMap plus regressions now prevent the removed alias from returning.

- Retired the raw embedded-GPS point-loader compatibility APIs. Local and S3 extraction now
  expose only rich metadata results, so injected loaders share the same point-and-altitude
  contract as production while regressions keep bare point lists and raw helper exports absent.

- Retired the terminal direct-ODM `scaleodm` namespace migration path. The batch runner now
  defaults missing Job namespace metadata to the canonical `ihv-cenic` owner and always uses
  the workspace-upload stage before COG publication; the obsolete cross-namespace RBAC manifest
  and its test are gone. Live inspection found no active batch Jobs and a terminal 45-entry
  approval manifest before the source cleanup.

- Retired the sorter map-ingestion DJI capture-key compatibility asset. Mini grouping and map
  intake now import the sorter-owned parser directly, while sorter ConfigMaps stage no map
  helper solely for that legacy dependency.

- Retired macOS LaunchAgent checkout fallbacks. The S3-mount and nightly-upload wrappers now
  require the payload installed beside them, while manual checkout operations use the canonical
  mount and upload CLIs; installer and regression checks ensure that payload is complete.

## 2026-07-18

- Configured Gmail-backed transactional delivery through a dedicated Better Auth-only
  Kubernetes Secret. Native field-workspace accounts now must verify their email before signing
  in, receive a fresh verification link when needed, and can complete a token-backed password
  recovery flow from the same-origin workspace; reset sessions are revoked after the password
  changes.

- Added private field-workspace submission controls for geolocated notes and scout
  observations, typed metadata, editable transcript drafts, and direct photo/audio/video
  uploads with visible per-file queue status.

- Replaced the draggable vegetation-index legend with a fixed MapLibre control immediately
  right of the metric distance scale. It appears only for active vegetation-index imagery and
  no longer saves a floating-card position.

- Added an accessible ascending/descending direction button beside the public imagery browser's
  catalog sort selector. The selected direction persists across reloads and reorders browser
  groups and layers without changing MapLibre's Active Layers draw order.

- Enabled native email/password field-workspace accounts alongside CILogon. The same-origin
  Better Auth broker now creates an immediate session after an at-least-eight-character
  password sign-up, and the private workspace provides accessible sign-in and account-creation
  controls. The broker also resolves client IPs through the internal Nginx proxy chain,
  preserving per-client authentication rate limits. Email verification and password recovery
  remain intentionally unavailable until a transactional mail service is configured.

- Retired the local Docker image-build helper and its test, plus all current local-build
  instructions for field capture, splat, MCP, and sorter images. The checked-in in-cluster
  tarball build plus Skopeo push workflows are now the only documented image publication paths;
  direct Kaniko registry pushes remain unsupported.

- Fixed the staged-manifest resource-ratio guard for macOS temporary checkouts whose `/var`
  paths resolve through `/private/var`.

- Replaced the Clerk field-capture plan with a self-hosted Better Auth/CILogon broker, a
  same-origin private field-workspace sign-in UI, and short-lived JWTs verified by the FastAPI
  service. The static public map tolerates stale or absent auth cookies, while private API
  calls receive an explicit Bearer token and the API no longer exposes a separate public
  Ingress.

- Deployed immutable Better Auth, field-capture API, and frontend images for the private
  workspace. Better Auth consumes the shared `cilogon-oauth` client-secret Secret directly;
  public map, JWKS, and field API health routes are live, and stale auth cookies leave public
  STAC available.

- Fixed the auth image's Kaniko build workspace so production dependencies persist in its final
  image, and made the release helper deploy the field-capture API before Nginx references it.

- Added a separate internal GPU service scaffold for `nvidia/canary-qwen-2.5b`. It provides a
  bounded OpenAI-compatible transcription adapter over a ClusterIP Service, optional Hugging
  Face token injection, and no public Ingress; the field-capture API now targets that internal
  endpoint contract.

- Added a KEDA-managed PostGIS media worker and queue scalers for field capture. Audio/video
  jobs now start the private worker and Canary GPU from zero, while photos finish without a
  GPU; both deployments return to zero after the durable queue drains.

- Moved server-generated scout-media S3 keys to the private `IHV/SCOUT/` prefix in the existing
  `ihv-cenic` bucket.

- Added persisted imagery-browser grouping and sorting controls. Public map layers can now be
  displayed without groups or grouped by type, vineyard block, or capture date, while each
  group can be sorted independently by type, block, or date without changing MapLibre draw
  order.

- Extended public vegetation rendering with MSAVI, EVI, and NDWI for five-band multispectral
  orthomosaics, and added a persisted RGB/VARI selector for qualifying RGB orthomosaics.

- Made Direct-ODM report publication safe for overlapping Dagster scheduler ticks. Each report
  now uses a unique same-directory temporary file before atomic replacement, with cleanup after
  write failures and a concurrent-writer regression for the former shared `*.json.tmp` race.

- Split live catalog asset/product persistence from the public PostGIS store adapter. Related
  record reads, upserts, and audit writes now have a focused direct owner while backend callers
  retain the same `LiveCatalogStore` protocol.

- Split unsorted I360 catalog grouping into typed evidence normalization, temporal-spatial
  adjacency and annotation policy, and a small report-record orchestration owner. Intake output
  and its stable public grouping operation remain unchanged.

- Split sorted-set validation assembly from review-finding policy. Grouping and classifier
  summaries remain in the report-facing validation owner, while a typed direct finding context
  evaluates path, classification, split-candidate, and spatial discrepancy evidence.

- Split review-table base evidence cells from duplicate and split-row orchestration. The row
  owner now focuses on stable schema, fan-out, ordering, and counts, while the direct base-row
  owner handles flattened classification, GPS, duplicate, timestamp, and destination evidence.

- Split sorted-mismatch correction planning into direct contracts, ordinary move assembly, and
  split-candidate routing owners. The AWS executor and correction service now import only their
  required owners, and the former mixed planner module is gone.

- Split sorted metadata-report assembly from sorted-record adaptation. Direct owners now keep
  current-intake option translation and embedded-GPS cache status separate from sorted-path,
  sidecar, and coordinate enrichment; the mixed records facade is gone.

- Split Nextcloud WebDAV transport from protocol parsing. The client now owns authenticated
  requests, traversal, and downloads, while a direct protocol owner handles WebDAV entry
  modeling, HTTP dates, and PROPFIND XML for the listing CLI and future consumers.

- Split Dagster report artifact transport from report coordination. The new direct artifact-I/O
  owner centralizes local/S3 paths, JSON persistence, publication, and AWS retry policy, while
  cache and pipeline callers now import it directly and report coordination keeps only
  configuration and stable fan-out naming.

## 2026-07-17

- Split the public-map utility catch-all into direct public-source, catalog-dataset,
  feature-state, sensor-presentation, and dataset-ordering owners. Catalog, controls,
  persistence, and MapLibre code now import only their required behavior; a focused regression
  keeps the former `mapUtils.ts` facade absent.

- **Release direct-ODM compute reservations before workspace upload**: Moved new canonical
  direct-ODM and COG Jobs into `ihv-cenic` and added a shared 2 TiB CephFS scratch handoff. The
  32-CPU/160-GiB ODM Job now ends after processing; a distinct 1-CPU/2-GiB Job uploads the
  workspace to S3 and removes it before full-resolution COG publication continues.

- Hid cloud-optimized orthomosaic layers smaller than 50 m by 50 m from the public map's
  imagery catalog. The STAC records and source assets remain available for audit and future
  mosaicking; only non-actionable map layers are omitted.

- Recreated the 38 pending approved direct-ODM backlog Jobs without an NVIDIA node selector,
  GPU request, or GPU taint tolerance. The three already-running Jobs retain their original
  allocation; all replacements preserve the established 32-CPU, 160-GiB-memory, and
  100-GiB-ephemeral-storage profile and remain unconstrained by a local concurrency cap.

- Corrected CPU-only direct-ODM Jobs to use the CPU ODM image and align ODM's worker
  concurrency with their 32-CPU reservation. This avoids the GPU image's libcuda.so.1 failure
  during dense reconstruction and removes the artificial four-worker ceiling.

- Added a durable, capacity-driven Dagster direct-ODM backlog flow. An explicit approval
  manifest admits ready still-image M3M sets and excludes video-only sets; the first approved
  run submits every independent direct GPU Job without a local concurrency cap, while
  Kubernetes schedules resource-fit work and preserves the remainder pending. Later ticks
  retain per-set ODM workspace, full-resolution COG, public range/TiTiler, and live STAC
  registration reports. A separate least-privilege Role in `scaleodm` grants the Dagster
  service account only direct Job lifecycle access and does not modify the paused ScaleODM
  API/Argo executor.

- Baked the complete `map.ingestion` workspace into the immutable Dagster runtime image and its
  in-cluster Kaniko build context. This removes the oversized source-code ConfigMap delivery
  path so the webserver, daemon, and Kubernetes-launched runs always execute the same revision.

- Preserved the first direct-ODM batch attempt and requeued its 42 never-started still-image
  Jobs after correcting literal `+` continuation tokens in the direct ODM/COG shell renderer.
  While the registry finalizes the next immutable image, the deployed v2 image uses two
  explicit single-file source-contract overlays; they are not a replacement for the packaged
  `map.ingestion` image and must be absorbed by the next image build.

- Adopted the proven direct GPU ODM Jobs as the canonical production path for map orthomosaics.
  The ScaleODM API/Argo integration, including its unresolved executor-RBAC, worker-S3, and
  GPU-workflow limitations, is retained as paused future reference and will not be pursued
  without an explicit decision to reopen it.

- Verified that `a3503a15abd3c28ba263c72b041103a256c0e68d` is pushed to GitLab and the GitHub
  mirror. The public MapLibre application is healthy in a fresh browser session: its catalog,
  boundaries, sensors, and F NDVI tile all load without console errors. Refreshed the mounted
  Dagster ingestion/sorter and failure-logging ConfigMaps, rolled the Dagster services,
  verified their live owner hashes, and completed a post-rollout launcher-pod health check.

- Rolled out the MapLibre frontend as the immutable
  `ihv-map-frontend@sha256:5c6b5bcf2487ba283258f6c37d48f09e81409c47d6c11ca0ebfc25ed426f49ea`
  image. The public UI, catalog-backed imagery, boundaries, sensors, Active Layers, and
  timeline now have live browser verification after the replacement pod was safely rescheduled.

- Completed the F M3M direct-ODM fallback through public COG publication and live STAC
  registration. The new five-band, 6.16 GB full-resolution COG is range-readable and TiTiler
  verified; its source and derived records are now cataloged with the COG-derived footprint.

- Added RGB and multispectral category checkboxes that report partial selection and toggle
  every layer in their group. Moved the persisted, drag-enabled Active Layers order control out
  of the imagery menu into its own movable map card.

- Extended public catalog raster sources and the MapLibre camera through zoom 24 instead of the
  default 22. Live Ca NDVI and H4 GNDVI TiTiler requests returned image tiles at that close
  zoom, so published multispectral imagery keeps its native tile coverage during close
  inspection.

- Replaced the public imagery timeline's Radix wrapper with MUI Base Slider. Its direct scalar
  date selection and availability range now follow enabled imagery only, moving an invalid
  selection to the latest remaining date; the Show all dates reset is removed and scoped Base
  slot styles plus a regression prevent the old wrapper from returning.

- Split per-set unsorted-intake file enrichment from capture and spatial analysis. The report
  assembler now composes direct file/GPS and derived-evidence owners, preserving the intake
  payload while focused export-boundary coverage prevents the mixed implementation returning.

- Split soil-by-block dashboard template discovery from quad-device enrichment. The generator
  and layout now import direct owners for device/block grouping, datasource cloning, and
  numbered quad telemetry expansion without retaining the mixed entry module.

- Split map-ingestion altitude normalization from report aggregation. Sidecar and ExifTool
  parsers now use the direct sample/provenance contract, while embedded-GPS and set reporting
  use the direct summary owner; spatial route filtering imports only the altitude policy it
  needs.

- Split sorter S3 media localization from GPS sidecar parsing. A direct owner now handles
  virtual path conversion, S3 key construction, download retries, and temporary media/sidecar
  staging; sorter consumers import it directly while GPS sidecar lookup keeps its focused
  parsing surface.

- Split ThingsBoard session/REST transport and dashboard reads from the inventory CLI. Import,
  export, variable, telemetry, and device-block workflows now import direct clients; focused
  regressions keep the inventory coordinator from becoming a compatibility surface again.

- Split ThingsBoard live-device inventory ownership from the telemetry-key CLI. GIS enrichment
  and device-block syncing now import the documented direct runtime for device pages, identity,
  attributes, and telemetry keys; the command module keeps only CLI presentation and exit
  logic.

- Split sorted metadata-report configuration into a documented direct contract. CLI, Dagster,
  record assembly, extractors, and tests now import `metadata_report_options` without depending
  on report orchestration, and focused regressions prevent the old options re-export returning.

- Split macOS installer ownership into a narrow command-line coordinator plus direct support
  and summary owners. Launchd/filesystem/payload effects and mode-specific operator guidance
  retain their behavior while focused regressions protect the owner boundary and nightly
  dependencies.

- Split Bash Kubernetes failure-log persistence into direct capture, Kubernetes-Secret
  credential, and AWS CLI upload owners. The coordinator, job helpers, generated ConfigMap, and
  focused regressions now use the shared command-check contract without changing bundle output.

- Split ThingsBoard grouped-dashboard layout reuse into direct source, ordering, and placement
  owners. The metric generator preserves existing positions and fallback grid behavior while no
  longer importing the mixed layout-position module.

- Split sort-unsorted deployment helpers by direct ownership. The common shell helper now keeps
  only runtime defaults and repository paths, while dedicated ConfigMap and manifest helpers
  stage sorter sources and render/apply deployment templates for both manual and nightly runs.

- Split map-ingestion dataset and operator-note validation into dedicated owners. Catalog,
  STAC, live-store, and source-classification paths now import `dataset_contracts` directly;
  notes use `note_contracts`, and a small shared validation owner supplies only the error and
  timestamp primitives. Removed the mixed compatibility module and added a direct-boundary
  regression.

- Split I360 capture discovery from generic sorter source discovery. Traversal, GPS extraction,
  and reuse inventory now import direct capture-grouping or LRV proxy ownership, while the
  shared source owner retains Mini, drone, generic-folder, and suffix policy without changing
  discovery output.

- Split ThingsBoard dashboard export reading from strict generated-template extraction.
  Layout-preserving generators now use the direct tolerant-reader owner, while generated widget
  builders use the direct required-payload owner; focused regressions protect both surfaces.

- Split backup pre-upload reconciliation regressions into direct report retrieval,
  processed-unsorted, sorted-prefix, and CLI/runtime owners. The focused suites retain direct
  rclone report, canonical-move, conflict-quarantine, optional-alignment, and installed-agent
  coverage without changing backup-machine behavior.

- Split the map-ingestion Dagster production regression suite into direct public-surface,
  pipeline-wiring, and payload-execution owners. The focused suites retain optional-definition,
  run-config, guidance, file-backed report, and cluster-smoke coverage without changing
  production ingestion behavior.

- Split the oversized map-ingestion Dagster regression suite into direct module-surface,
  definition-assembly, file-backed artifact/preview, and Kubernetes-runtime owners. The focused
  suites retain optional-Dagster loading, run-time manifest, output, and public export coverage
  without changing production ingestion behavior.

- Split the backup pre-upload reconcile into direct report, processed-unsorted, and
  sorted-prefix owners. The backup CLI and macOS installer now use those explicit dependencies,
  retaining direct-S3 report access, optional sorted-alignment handling, dry-run behavior, and
  safe conflict quarantine without the mixed action facade.

- Split sorted metadata-report S3 inventory policy into a direct owner. Full reports,
  selected-set extraction, and Dagster fan-out now share normalized-source handling, object
  filtering, derivative exclusion, extractor-media limits, and set discovery while report
  assembly and cache behavior remain unchanged.

- Split unsorted-intake batch assembly from per-set record construction. The batch owner now
  keeps grouped iteration and GPS budgets, while the direct record owner handles extraction,
  spatial/sorting evidence, and serialized set payloads.

- Split selected-ODM source and public-COG product contracts from report orchestration. The
  contract owner now validates ready M3M imagery, builds stable source and derived IDs, and
  creates publication payloads; the planner retains selection and report assembly, while
  Dagster defaults import the public origin from the direct owner.

- Split optional extractor-output recording from local extractor execution. Intake and sorted
  reports now import direct owners for mounted/S3-temporary input attachment or
  command/Rasterio execution and summary aggregation, without retaining the old mixed module.

- Split the public map catalog flow into direct request, record-normalization, and React
  lifecycle owners. Same-origin STAC, boundary, and sensor requests remain cookie-free, while
  persisted selection, layer order, and vegetation-index restoration retain their fail-closed
  behavior.

- Split public-map boundary handling into direct geometry, presentation, and UgCS-label owners.
  Catalog loading, controls, and MapLibre synchronization now import only their respective
  boundary concern; stable map behavior is covered without retaining the old mixed module.

- Consolidated the public map's repeated All/None/Invert control chrome and split imagery
  catalog selection from Active Layers drag ordering. The direct owners preserve persisted
  layer selection, TiTiler vegetation expressions, and MapLibre draw order.

- Consolidated map-ingestion AWS CLI text execution in the documented S3 command owner.
  Inventory, extractor materialization, embedded-GPS, Dagster artifact, and review-action paths
  retain their operation-specific retry and error policies while sharing one decoded-output
  invocation contract.

- Fixed the shared subprocess runner to omit an unset timeout while still forwarding explicit
  timeout values, preserving its documented default invocation contract.

## 2026-07-16

- Consolidated sorted and unsorted Dagster media step-pod settings into one documented
  immutable contract per job. Both run-config builders now consume the full payload; unsorted
  overrides still inherit sorted defaults and can explicitly clear inherited node exclusions.

- Centralized the public map's MapLibre raster, GeoJSON, boundary, and sensor specifications in
  typed `mapConfig` factories. The synchronization hook now only applies those contracts and
  contains no unchecked MapLibre payload casts.

- Centralized UgCS route-boundary output planning. KML export and CSV summary links now share
  one documented, duplicate-safe filename policy, so each `route_kml` reference names the file
  the boundary exporter writes.

- Split the 1,581-line public map shell into catalog-loading, MapLibre runtime/layer-sync,
  top-bar control, and draggable-overlay owners. `MapApp` now coordinates the documented
  contracts instead of embedding every UI and map implementation detail.

- Anchored Big 1–4 map labels to stable points on their own boundary edges with a fixed
  screen-space gap, so they no longer swap apparent associations or drift as the map zooms.

- Replaced the map's fixed sidebar with a horizontal top control bar. The independent imagery
  and reference menus open as bounded, mutually exclusive overlays, preserving a full-width map
  at desktop and narrow viewport widths.

- Split the public map's reference controls into separate Boundaries and Sensors top-bar menus;
  each menu now opens directly to its own controls while remaining mutually exclusive with the
  imagery menu.

- Centered the public map's project text, left-aligned its layer-control menus, and removed the
  STAC API and TiTiler shortcut links from the top bar.

- Added a persisted Street, Topo, and Satellite map switcher that rehydrates selected map
  layers after the base style changes.

- Hardened the public map against stale browser state: validated persisted UI fields, moved to
  a new storage schema, loaded catalog controls independently of MapLibre readiness, and
  omitted cookies from public catalog and tile proxy requests.

- Renamed the imagery draw-order panel to Active Layers. It now shows only selected raster
  layers and stays out of the sidebar when no imagery layers are selected.

- Added persisted NDVI, NDRE, and GNDVI selectors for multispectral orthomosaics. Static
  vegetation products now remain in the multispectral group with their index type, and the
  former `Ca/Cb/Cc` display alias is now `Ca` throughout the public map.

- Replaced the public map frontend's mutable static-asset ConfigMap with an immutable Nginx
  image. The new in-cluster build pushes the Vite bundle and same-origin proxy configuration,
  resolves its registry manifest digest, and the rollout helper rejects mutable tags while
  verifying the deployed digest. Live release `20260716-frontend-image-r2` is pinned to
  `sha256:aa6c42b9244119bff8ea855e3ce5d322cc5c403eb3d64c318407dbb2273c5122`; the former
  frontend ConfigMaps have no consumers and were removed.

- Backfilled the stable S3 sorted-mismatch apply report from the verified completed correction
  artifact, so backup-machine pre-upload reconciliation can retrieve its report-driven local
  sorted-prefix alignment plan. The required backup-Mac non-dry run then fetched both reports
  and confirmed all 1,950 processed sources were already reconciled with no local moves needed.

- Suppressed misleading successful-read warnings from Ceph S3 report fetches by disabling only
  rclone's AWS-specific response-integrity protection for Ceph endpoints; operators can still
  explicitly enable it for an endpoint that supports AWS response checksums.

- Restored the public MapLibre UI after its only frontend pod was left unready on an
  unavailable node. The replacement pod is Ready on a healthy worker and the public UI, static
  assets, and same-origin STAC proxy all return HTTP 200.

- Folded file-backed validation-report summary assembly into its sole Dagster asset owner and
  removed the redundant `dagster_validation_reports` public facade. The validation guide now
  explicitly describes the asset's read-only materialization behavior.

- Moved shared AWS CLI command construction from S3 inventory to the direct `s3_cli` owner.
  Inventory, Dagster artifact, extraction, and embedded-GPS callers now share one documented
  executable and endpoint resolution path.

- Replaced the mixed sorted ODM pipeline facade with direct planning and registration owners.
  COG reachability remains in `map.ingestion.sorted_odm_publication`.

- Moved ScaleODM request construction and HTTP task creation into `scaleodm_client`. The
  submission module now owns only report execution and persistence.

- Removed the remaining uncalled generic map-report writers for unsorted intake, spatial
  classification, and storage locations. Shared CLI and Dagster persistence remains canonical.

- Removed uncalled metadata, asset-organization, and derivative report-writer facades. Shared
  CLI and Dagster output owners remain the single persistence path.

- Removed the unused ScaleODM task-status client method and inert request-mode field. The
  submission owner now exposes only the task-creation contract used by the CLI and Dagster
  flow.

- Consolidated bounded parallel extractor attachment under the extractor-output owner. Intake
  set assembly now delegates after file-record construction, retaining stable output order.

- Split public-COG verification and GDAL spatial-metadata recovery out of the sorted ODM
  pipeline. The smaller pipeline now focuses on report planning and catalog registration.

- Removed the implicit sorter-package path bootstrap shim. Importing `ihv_sorter` no longer
  mutates `sys.path`; the direct CLI keeps its explicit setup before loading implementation
  modules.

- Removed the unreferenced sorted-only embedded-GPS coordinator, cache, and payload modules.
  Sorted metadata reports continue through the current unsorted-intake assembly and cache
  contract.

- Removed the unused `map.ingestion.sorted_file_records` and
  `map.ingestion.sorted_set_metadata` builders after the sorted report moved to the current
  intake-based record owner; updated the map sorting ownership guide accordingly.

- Removed the unused `storage/scripts/blocks_prefixes.py` compatibility helper and its stale
  storage guide. It defaulted to removed KML locations and emitted the retired
  `BLOCKS/<block>/<date>/images/` layout instead of a current map-storage contract.

## 2026-07-15

- Migrated the public MapLibre frontend to a self-contained React/TypeScript Vite app using
  checked-in shadcn/ui Radix Nova primitives for accordions, buttons, checkboxes, switches,
  slider, cards, and tooltips. The static Nginx/ConfigMap deployment, same-origin catalog
  contract, persisted map state, draggable imagery stack, and public GeoJSON assets remain
  intact.
  - The deployment uses server-side apply to avoid the ConfigMap annotation-size limit;
    MapLibre remains the pinned `5.24.0` unpkg asset while React and shadcn/ui are built into
    the static bundle.
  - Fixed the Radix accordion wrapper so controls grow after asynchronous catalog, boundary,
    and sensor data load instead of clipping their expanded content.
  - Replaced the custom timeline and vegetation-legend containers with shadcn Card composition
    while retaining the MapLibre metric scale and shadcn date slider behavior.
  - Made the timeline and vegetation-scale Cards independently collapsible and draggable within
    the map; their expanded state and positions now persist in browser storage.

- Added a top-to-bottom draggable imagery layer stack that updates MapLibre raster draw order,
  keeps every enabled reference layer above imagery, and retains the selected order locally.

- Persisted the public map's viewport, imagery date and selections, boundary and sensor
  selections, sensor visibility, and collapsible control groups in browser-only versioned local
  storage, with safe fallbacks for stale or restricted storage.

- Grouped the five UGCS vineyard-boundary controls in the public map and replaced their long
  source names with the requested `Big 1`–`Big 4` and `Ca/Cb/Cc` display aliases, including map
  labels while preserving the canonical GeoJSON names.

- Replaced raw raster set names in the map layer list with source, format, and block labels
  from STAC provenance, including `Pix4D - Orthomosaic - All` and
  `ODM - Orthomosaic - Ca/Cb/Cc`; the layer-list date now uses `YYYY-MM-DD`.

- Added a toggleable public map layer for all 40 verified sensor locations, generated from the
  checked-in GIS and Influx inventory exports and shipped with the frontend ConfigMap.

- Added bottom-left metric distance and `RdYlGn` vegetation-index scale controls that track
  visible raster layers, plus individual sensor filters grouped by vineyard block with all,
  none, and invert controls.

- Added sensor `label` values that appear only below the 100 m map scale and retain the same
  selected-sensor filtering as the marker layer.

- Added all, none, and invert imagery-layer controls alongside the per-layer toggles and
  selected-date filter.

- Removed the redundant boundary `Clear` action; `None` remains the single control for hiding
  every boundary.

- Assigned stable pseudo-random colors to public map boundaries, with 50% opacity for regular
  block fills and 25% for the UGCS subgroup.

- Prevented spatially adjacent boundaries from sharing a color; added diagonal-hatch infills
  and outside italic labels for the UGCS subgroup while regular blocks retain solid fills.

- Moved UGCS geometry beneath regular blocks, tightened its outside-label anchors, and placed
  `Ca/Cb/Cc` inside Big 1 while keeping it outside all regular blocks.

- Reduced UGCS fill opacity to 10% and replaced its diagonal hatching with a sparse stipple
  pattern.

- Tightened UGCS label placement so Big 1–4 sit outside every boundary, while `Ca/Cb/Cc` uses
  free space inside Big 1 and outside every other boundary.

- Made UGCS labels viewport-aware so visible boundaries retain the nearest valid on-screen
  label position as the map pans, zooms, or resizes.

- Completed the selected February 8 Ca M3M pipeline: resumed direct ODM from its verified
  sparse checkpoint with bounded concurrency, reconstructed all 677 primary images into a
  49,600,572-point dense cloud, uploaded the complete ODM workspace, and published the native
  23,092 x 31,307 Red/Green/NIR/RedEdge-plus-alpha orthophoto as a 6,332,291,327-byte HTTPS COG
  with six overview levels. Registered its source and derived items in live pgSTAC with compact
  extractor/ODM provenance and a footprint read from the verified COG.

- Taught sorted ODM registration to recover missing source-set GPS footprints from the verified
  public COG before live pgSTAC insertion, while preserving explicit source geometry when
  present; added focused coverage for the no-source-GPS path.

- Hardened the macOS root S3 mountpoint watchdog so an unhealthy orphaned macFUSE mount is
  privileged-unmounted and confirmed absent before the mountpoint is recreated and the user
  `rclone` LaunchAgent is restarted; added a regression for the complete recovery sequence.

- Reinstalled and verified the hardened macOS S3 mount daemon: its root helpers match the
  repository, the daemon's latest run succeeded, and the Finder-visible mount is active.

- Added a repo-wide Kubernetes request/limit ratio advisory plus a strict staged-manifest Git
  hook, then raised every reported CPU/memory request to its existing limit. All maintained
  manifests now meet the 1.2 policy without lowering any workload capacity.

- Expanded the public vineyard map controls with a collapsible per-block boundary selector and
  all, none, and invert actions; grouped STAC raster layers into RGB, multispectral, and
  vegetation-index categories; and added a bottom capture-date timeline with
  imagery-availability markers and composed date/layer visibility filtering.

- Made the top-level imagery and reference filter panels independently collapsible and added
  visible disclosure chevrons to both panel and nested layer-group controls.

- Preserved compact source-extractor and OpenDroneMap provenance on derived orthomosaic catalog
  records, including source-set identity, multispectral bands, extractor counts, and the source
  orthophoto URI, without embedding per-file extractor payloads in STAC.

- Added `map_sorted_extractor_job` for explicit source-only extractor runs on a selected sorted
  set. It defaults to no extraction, excludes nested processor outputs, applies a per-file
  input cap, and removes temporary inputs after extraction. Its extractor-only Kubernetes
  profile now requests a short-lived 16-CPU/32-GiB throughput allocation (16 workers, 16 CPU/64
  GiB limits), with small and large profiles for bounded proofs and unusually large batches.

- Added `map_sorted_odm_pipeline_job` for one selected ready sorted M3M RGB or multispectral
  set. It writes the ODM submission and full-resolution COG-publication contract, keeps
  ScaleODM submission opt-in, and registers a derived STAC raster only after its public COG
  responds.

## 2026-07-14

- Published the full-resolution June 1 Pix4D RGB orthomosaic as a 2,818,926,279-byte lossless
  HTTPS COG at `IHV/PUBLISHED/COG/GIS/IHV-2026-06-01/Orthomosaic.rgb.cog.tif`. The new raster
  preserves its 40,828 x 35,613 EPSG:32610 RGBA data with six overview levels per band;
  verified public range reads and GDAL `LAYOUT=COG`. Its published `ihv-derived-rasters` STAC
  item now exposes the COG through the map's catalog discovery path. The COG publisher now
  opens public Ceph RGW inputs through `/vsicurl/` so its `aws-chunked` transport encoding is
  handled correctly.

- Switched the multispectral map default to on-the-fly NDVI and marked zero-valued pixels as
  nodata in TiTiler requests, preventing empty tile areas from rendering as solid red while
  preserving the published five-band COG.

- Completed and published the selected H4 M3M full-quality ODM orthomosaic: converted the
  native 24,543 x 22,397 five-band raster to a full-resolution DEFLATE COG without
  downsampling, published it under `IHV/PUBLISHED/COG/...`, registered the M3M source and
  derived-raster STAC items in the live `ihv-cenic` catalog, and verified HTTPS access, STAC
  search, TiTiler raster info, RGB tiles, and on-the-fly NDVI/NDRE tiles. Future direct ODM
  runs now provision one NVIDIA GPU and expose `MAP_SCALEODM_ORTHOPHOTO_RESOLUTION`; the
  current ScaleODM API workflow builder remains CPU-only until its upstream resource and
  node-selection contract changes.

- Added an explicit report-driven ScaleODM submission path for planned OpenDroneMap jobs, with
  safe dry-run behavior, idempotent task UUID recording, multispectral radiometric calibration,
  and `scaleodm` namespace wiring. Added a namespace-local direct ODM Job fallback using the
  same multispectral processor and explicit Ceph S3 endpoint when the existing Argo executor
  Role cannot grant `workflowtaskresults` create/patch. NDVI remains a downstream GDAL product
  from the calibrated orthophoto; strict ScaleODM API submission remains pending that Role.

- Documented Insta360 timed `inst` metadata and accelerometer extraction, including focused
  ExifTool commands, the 20,000-record warning, direct CephFS/no-local-media-copy behavior, and
  the sorter’s GPS-only production path.

- Switched the unsorted-media Job and CronJob block source from S3 KMZ downloads to the live
  PostGIS `gis.map_catalog_boundaries` table; the sorter image now includes `psycopg2`, and
  each pod materializes only transient per-block KML geometry inside its own workspace.

- Hardened the standalone sorter’s KMZ bootstrap with five download attempts, partial-file
  cleanup, `doc.kml`/CRC validation, and one Kubernetes replacement pod for transient failures;
  fixed segmented I360 `.insv` files to resolve capture-level `.lrv` proxies, narrowed expanded
  ExifTool reads to GPS tags, reads the reduced LRV directly on CephFS, and bounds each GPS
  pass at 900 seconds so a large network video cannot stall the nightly indefinitely.

- Narrowed `map.ingestion.dagster_outputs` to its three file-backed output operations by
  privatizing JSON, pathlib, and typing implementation imports; added an export-boundary
  regression without changing summary payloads.

- Narrowed the Dagster configuration owners to their declared schemas, request factory, and
  runtime settings by privatizing implementation-only type, environment, and typing imports;
  added export-boundary regressions without changing generated configs.

- Narrowed `map.ingestion.spatial_assignment` to its two assignment-owner APIs by privatizing
  imported geometry, payload, and sorter helpers; added an export-boundary regression without
  changing block-assignment behavior.

- Split catalog backend selection into `map.ingestion.catalog_backends`, leaving
  `map.ingestion.store` focused on filesystem persistence; updated CLI/Dagster callers, added
  an export-boundary regression, and documented the new owner without changing backend
  behavior.

- Split sorted-media S3 scan registration into `map.ingestion.sorted_media_registration`,
  leaving `map.ingestion.pipeline` focused on dataset lifecycle and search operations; updated
  CLI/Dagster callers, boundary coverage, and map workflow documentation without changing
  registration behavior.

- Narrowed the four Dagster run-configuration modules to their declared defaults, helper, and
  run-config APIs by privatizing imported implementation dependencies; added boundary
  regression coverage and clarified helper contracts without changing generated run configs.

- Kept `map.ingestion.dagster_production_run_config` focused on its public production
  run-config builder by privatizing imported defaults, stage fields, and assembly helpers;
  added a boundary regression and clarified the helper contract without changing run-config
  behavior.

- Kept `map.ingestion.dagster_production_stage_schemas` focused on its six public schema
  constants by privatizing field groups, defaults, type mappings, and the schema builder; added
  an export-boundary regression and documented the helper contract without changing schema
  behavior.

## 2026-07-13

- Extended map data contracts and intake classification for iPhone exports: normalized
  device-labelled folders to the `iphone` source, recognized HEIC/HEIF/PNG stills and M4V
  videos, and assigned an explicit `timelapse` modality when path or filename evidence supports
  it.

- Invalidated stale unsorted per-set caches after classification changes and recognized iPhone
  `.xmp` companions as sidecars in intake reports.

- Kept ordinary backup-Mac reconciliation fail-closed on the normal sorting-copy report while
  leaving sorted-prefix correction alignment opportunistic unless
  `PREUPLOAD_RECONCILE_SORTED_ALIGNMENT_REQUIRED=1` is explicitly set; the latter report only
  exists after an approved direct S3 correction.

- Corrected reconcile audit classification so processed sources absent from the local unsorted
  or quarantine trees are reported as `already_reconciled` when their canonical local
  destination already exists, instead of inflating the `missing` count.

- Changed the backup-Mac nightly pre-upload reconcile to mirror verified sorting-copy report
  moves into local `_sorted_data/BLOCKS/...` destinations, drain historical quarantine copies,
  and remove only byte-identical duplicates. Quarantine now remains reserved for conflicts or
  unsafe report rows, preventing normal nightly processing from growing
  `IHV-UPLOAD-QUARANTINE`.

- Audited the completed map Phase 2 ingestion checklist against the deployed Dagster
  definitions, live scheduled reports, catalog paths, and focused tests. Kept the
  CLI-equivalent and report-first orchestration claims, while reopening full extractor
  execution, canonical S3 copy/tagging, derivative processing, processed-output upload, and an
  event-driven watcher as runtime work that is not yet deployed.

- Executed the live approved sorting manifest through the guarded S3 copy/tagging path: 8
  approved sets and 1,950 operations completed with 0 failures; 1,816 source objects were
  removed after verified destination copies and 134 were already absent. The resulting
  `sorting-copy-report.json` remains the reconciliation report for the backup-Mac workflow.

- Re-audited the completed map Phase 1 foundation against the live cluster: 44 boundaries, 40
  sensor points, 7 pgSTAC collections, and 5 catalog items are aligned. Kept the live Influx
  identity item open because four GIS sensor rows remain unmatched, and documented the
  still-empty capture-path/footprint side tables plus the distinction between operational,
  canonical, and published S3 prefixes.

- Refreshed live PostGIS spatial data from `GIS/IHV-2026-06-24.kmz` and `GIS/IHV Sensors.csv`.
  Verified 44 boundary rows, 40 sensor rows, canonical source URIs, and 36 populated
  `record.influx_device_id` links; four sensor rows remain unmatched for Phase 4 follow-up.

- Reconciled the four remaining EM500 CO2 identities against live ThingsBoard and InfluxDB
  data, added their verified `device_name` rows to `metadata/influxdb device query.csv`, and
  refreshed the live PostGIS sensor catalog. All 40 spatial sensor rows now carry
  `record.influx_device_id`; the map-facing readings query remains Phase 4 work.

- Added the first map serving slice: a pinned TiTiler Deployment and local Compose service,
  same-origin Nginx proxy, and MapLibre frontend that discovers explicit HTTP(S) COG assets
  from STAC and exposes RGB, NDVI, and multispectral layer toggles at
  `https://map-ihv-cenic.nrp-nautilus.io`.

- Added a toggleable MapLibre vineyard-boundary layer to the public map, generated from the
  current 44-feature June 24 KMZ boundary source and bundled into the frontend deployment.

- Repeated the public-exposure security sweep across the map stack: bound local Compose PostGIS
  and STAC ports to loopback, verified live map services remain ClusterIP-only, confirmed map
  port-forwards bind to loopback, and reconfirmed the public reports WebDAV endpoint
  returns 401.

- Published the June 1 NDVI RGB raster as an HTTPS Cloud-Optimized GeoTIFF under
  `IHV/PUBLISHED/COG/`, registered `derived-ndvi-20260601` in the live PostGIS/pgSTAC catalog,
  and added the explicit HTTP(S) STAC asset URL contract used by QGIS.

- Documented the local QGIS workflow for the shared PostGIS/pgSTAC database and stac-fastapi
  endpoint, including configurable tunnel ports, encrypted QGIS credentials, and the current
  non-HTTP STAC asset limitation.
- Expanded the macOS map tunnel installer, supervisor, and LaunchAgent template documentation
  with configuration, side effects, exit behavior, and troubleshooting context.

## 2026-07-12

- Completed the public-portal security audit: removed tracked credential material and default
  auth values, made the MCP ingress Secret-backed, removed a hardcoded WebDAV probe credential,
  and changed unauthenticated Nerfstudio viewers to local-only Services.
- Applied the Secret-backed GPU MCP rollout and verified unauthenticated requests return `401`,
  authorized health checks return `200`, and stale Nerfstudio public routes are removed.

- Removed the `scripts.ihv_sorter` package's `direct_script_bootstrap` module facade; package
  initialization now calls the private bootstrap binding without publishing aggregate exports.

- Reduced `map.ingestion.live_catalog` to its `LiveCatalogStore` owner by privatizing SQL,
  schema, dataset, and pgSTAC implementation dependencies without changing catalog behavior.

- Kept `map.ingestion.live_catalog_datasets` focused on `save_live_dataset` by privatizing its
  SQL, geometry-parameter, JSON, and review-reason dependencies.

- Kept `map.ingestion.live_catalog_stac` focused on its four pgSTAC operations by privatizing
  the shared audit writer and JSON adapter dependencies.

- Kept `map.ingestion.stac` focused on its two search operations by privatizing the dataset and
  STAC-serialization owner imports.

- Kept `map.ingestion.live_catalog_sql` focused on its declared SQL operations by privatizing
  the store-support audit-source dependency.

- Kept `map.ingestion.live_catalog_sql_params` focused on its six parameter operations by
  privatizing the imported dataset-record contract.

- Kept `map.ingestion.unsorted_intake_sets` focused on its three set-planning operations by
  privatizing imported grouping, metadata, GPS, spatial, and sorting helpers.

- Removed the obsolete `gis.ihv_2026_03_25_features` PostGIS import from the live database and
  documented the canonical `gis.map_catalog_*` ownership boundary against the current QGIS
  project and June 24 GIS source.

## 2026-07-11

- Kept `map.ingestion.dagster_production_config` focused on its declared defaults and path API
  by privatizing environment readers and source defaults.

- Kept `map.ingestion.dagster_guidance` focused on its guidance payloads, previews, and surface
  constant by privatizing canonical pipeline sequence dependencies and defining its exports.

- Kept `map.ingestion.dagster_pipeline_results` focused on its declared production result
  contracts by privatizing stage builders, sequence generation, and report serialization
  helpers.

- Kept `map.ingestion.dagster_production_summary_asset` focused on its stage-8 asset
  declaration by privatizing result-shaping, guidance, context, and output-metadata helpers.

- Kept the standalone Dagster output and review-table payload adapters focused on their
  declared operations by privatizing canonical report-stage and review-table writers.

- Kept `map.ingestion.dagster_production_outputs` focused on its declared production output
  helpers by privatizing guidance, pipeline-sequence, stage, and report-output dependencies.

- Kept the Dagster configuration modules focused on their declared schemas and request factory
  by privatizing source defaults, schema builders, and the workflow request type.

- Kept the parallel Dagster job adapters focused on their declared job and op surfaces by
  privatizing report, config, preview, intake, metadata, and execution helpers.

- Kept `map.ingestion.dagster_review_actions` focused on the `operator_review_actions` asset by
  privatizing its review workflow, configuration, publication, and runtime dependencies.

- Kept `map.ingestion.dagster_sorted_mismatch_corrections` focused on its correction asset and
  report-publication surface by privatizing canonical correction and S3-publication
  dependencies.

- Kept `map.ingestion.dagster_defs` focused on the public `defs` bundle and
  `load_definitions()` entrypoint by privatizing Dagster symbols, asset declarations, and
  assembly helpers.

- Kept `map.ingestion.dagster_jobs` focused on assembled job definitions by privatizing its
  imported run-config factories and prebuilt jobs while preserving job ordering and schedules.

- Reduced `map.ingestion.dagster_production_assets` to its production asset declarations and
  aggregate tuple, keeping imported payload, guidance, context, output, and schema helpers
  private while preserving stage wiring.

- Kept report-rendering, failure-record, and reuse-path dependencies private in sorter report
  emission, preserving explicit test seams and the declared orchestration and I/O exports.

- Kept nearest-block formatting private to its canonical sorter helper module, added the
  missing `set_report_block_mix.py` export contract, and preserved the chunk/block report
  outputs.

- Kept sibling orchestration modules private in the sorter set-processing and fresh-processing
  owners, preserving direct test patch seams and their declared public exports.

- Kept sorter reuse inventory, fingerprint, refresh-policy, and index helpers private to their
  owning modules, preserving the declared reuse functions and `SetReuseIndex` export surface.

- Kept the six section-builder modules private to `scripts/ihv_sorter/reporting.py`, leaving
  `build_set_report_lines` as its only public export and adding a boundary regression test.

- Reduced `scripts/ihv_sorter/set_reports.py` to its canonical `build_set_report_record`
  export, keeping the eight specialized report-helper modules private and adding a regression
  test for the module boundary.

- Kept imported implementation helpers private across the four standalone Dagster asset
  declaration modules, leaving each module's asset declarations as its public surface and
  adding a shared export-boundary regression test.

- Kept standalone Dagster implementation modules private to
  `map.ingestion.dagster_standalone_assets`, leaving the typed asset set and tuple as its only
  aggregate surface and adding a regression test for the boundary.

- Split the normalized STAC query contract into `map.ingestion.stac_query`, leaving
  `map.ingestion.stac` responsible for local FeatureCollection assembly and dataset matching
  while preserving search filters and payloads.

- Split live-catalog SQL parameter and GeoJSON serialization into
  `map.ingestion.live_catalog_sql_params`, leaving `live_catalog_sql` responsible for
  connection-backed lookups, boundary/sensor upserts, and audit writes while preserving all
  catalog payloads.

- Split STAC report-set metadata construction into `map.ingestion.stac_dataset_metadata`,
  leaving `stac_registrar` responsible for catalog writes, skip reporting, and its two
  registration entrypoints while preserving dataset payloads.

- Split split-candidate review-table cell serialization into
  `map.ingestion.review_table_split_cells`, leaving `review_table_split_rows` responsible for
  split eligibility, row identity, and routing decisions while preserving the review-table
  output schema.

- Split sorted metadata report record adaptation from S3/report orchestration into
  `map.ingestion.sorted_metadata_report_records`, preserving the current intake assembly while
  leaving `map.ingestion.metadata_report` responsible for sorted listing, public entrypoints,
  cache envelope calls, and report payload assembly.

- Split review-action Python S3 runtime policy into `map.ingestion.review_action_s3_config`, so
  timeout, retry, connection-pool, and path-style settings have one documented owner while
  guarded copy/delete execution and its CLI fallback remain unchanged.

- Split sorted-media mismatch value normalization into
  `map.ingestion.sorted_media_tag_mismatch_values`, leaving row assembly responsible for report
  traversal and review decisions while JSON, CSV, Markdown, and correction artifacts share one
  direct value-formatting owner.

- Bundled the mutable sorted-mismatch correction accumulators into `_SortedMismatchPlanState`,
  reducing split-candidate planning arity while preserving the generated copy, delete, and
  destination-collision decisions.

- Closed the CVAT/SAM3 native-Nuclio transition gate as non-pending work: the current deployed
  workaround remains the active annotation path, and native Nuclio is deferred until cluster
  support is intentionally added.

- Regenerated the retained preflight and cluster-smoke copy reports with source ETags and
  removed source-key-only processed-source matching; only exact source-key plus ETag revisions
  now suppress objects from unsorted intake reports.

- Migrated all retained report-PVC decision CSV rows to canonical `review_row_id` keys,
  preserving timestamped pre-migration backups, and removed the legacy `set_id` plus
  relative-path fallback from review-table decision preservation.

- Retired the CVAT/SAM3 compatibility shim and its GPU deployment, image-build path, Helm
  overlay, and tests. `yolo/scripts/deploy_cvat.sh` now selects native Nuclio by default; the
  live native function smoke test remains the final transition gate.

- Removed residual internal `map.ingestion` package-namespace imports after the lazy
  compatibility facade retirement; production callers now import each submodule through its
  explicit owner path.

- Removed residual internal `ihv_sorter` package-namespace imports after bootstrap re-export
  retirement; sorter callers now import sibling modules through explicit owner paths.

- Removed imported JSON-output and review-request helper pass-throughs from the cluster-smoke
  payload owner; it now exposes only its three payload operations.

- Removed imported payload, output, report-set, review-action, and candidate helper
  pass-throughs from the cluster-smoke owner; it now exposes only its two smoke operations.

- Removed imported command, parser, pipeline, scanner, sensor, and store helper pass-throughs
  from the map-ingestion CLI owner; it now exposes only its two entrypoint operations.

- Removed imported Dagster output helper pass-throughs from the validation-report summary
  owner; it now exposes only its two summary operations.

- Removed imported environment, report-set, and sorting-candidate helper pass-throughs from the
  Dagster preview owner; it now exposes only preview operations.

- Removed imported stage-builder and writer helper pass-throughs from the Dagster production
  payload owner; it now exposes only its six production report operations.

- Removed imported report, candidate, path, and JSON helper pass-throughs from the asset
  organizer; it now exposes only its organization operations.

- Removed imported report, config, and writer helper pass-throughs from the Dagster asset
  payload owner; it now exposes only payload builders and option constructors.

- Removed imported scanner, GPS, extraction, payload, cache, and JSON helper pass-throughs from
  the unsorted intake owner; it now exposes only its intake options and report operations.

- Removed imported scanner, cache, GPS, and payload helper pass-throughs from the sorted
  metadata report owner; it now exposes only its report options and report operations.

- Removed artifact-location and JSON-report helper pass-throughs from the sorted and unsorted
  per-set report cache owners; each module now exposes only its cache operations.

- Removed artifact-location and JSON-report helper pass-throughs from the unsorted embedded-GPS
  cache owner; it now exposes only unsorted-cache operations.

- Removed the embedded-GPS S3 loader's local-extractor pass-through attributes; S3 loading now
  calls the canonical local extraction module and exposes only its own loader operations.

- Removed the unsorted embedded-GPS module's pass-through helper attributes; its public surface
  now contains only unsorted intake orchestration operations.

- Removed the sorted-media scanner's helper pass-through attributes; scanner models and
  entrypoints now remain owned by `map.ingestion.s3_scanner`.

- Removed altitude helper pass-throughs from the shared embedded-GPS contract module; altitude
  parsing/provenance and report aggregation now have direct owners.

- Removed GPS helper pass-throughs from the sorted embedded-GPS payload module; payload
  assembly now exposes only its own metadata operations.

- Removed S3, cache, grouping, payload, and GPS-contract helper pass-throughs from the sorted
  embedded-GPS coordinator; its public surface now contains only extraction entrypoints.

- Removed shared extension, parser, and ExifTool-update pass-throughs from the local
  embedded-GPS extractor; local extraction now exposes only its four extraction operations.

- Removed altitude, point, and sampling helper pass-throughs from the embedded-GPS ExifTool
  parser; the parser now exposes only its two metadata operations.

- Removed artifact-location and JSON-report helper pass-throughs from the sorted embedded-GPS
  cache owner; it now exposes only sorted-cache operations.

- Removed ambiguous set-id-only review-sheet matching; older path-qualified decisions remain
  supported while duplicate set IDs continue to resolve independently.

- Removed dated full-report discovery from review actions; current Dagster runs now require the
  stable `unsorted-media-intake-full.json` report path verified on the live report PVC.

- Recorded retirement gates for the remaining active compatibility paths: legacy review-sheet
  keys, dated report discovery, old copy-report source matching, and the CVAT/SAM3 shim.

- Revalidated the active retirement gates against the live report mount and cluster: retained
  decision/copy reports still require legacy matching, and the CVAT/SAM3 shim still precedes
  native Nuclio cutover.

- Removed stale Dagster asset options and production-schema aliases; production assets now
  import the canonical operator-review schema directly.

- Removed individual standalone Dagster asset pass-through exports; the aggregate asset-set
  module now owns only ordered wiring while callers use each asset’s defining module.

- Removed the review-action rollback execution pass-through; report generation now calls the
  defining AWS CLI rollback owner directly while copy/source dispatch remains centralized.

- Removed the `ihv_sorter` package bootstrap re-export; package initialization now invokes the
  direct-script bootstrap owner without publishing another import surface.

- Removed the review-action copy-group callback shim; sequential and threaded copy execution
  now map the canonical group executor directly.

- Removed the sorter KML parser re-export; the enrichment regression now imports the parser
  from its defining `map.ingestion.spatial_kml` module.

- Removed sorter date-metadata re-exports; inventory preparation and metadata tests now import
  cache and candidate helpers from `set_date_metadata_resolution`, their defining module.

- Removed the sorter discovery file-collection re-export; local media scanning now stays owned
  by `scan_discovery_media` while `scan_discovery` exposes only set-discovery entrypoints.

- Removed review-artifact column constant re-exports; review-table and mismatch report builders
  now expose only their artifact operations while column definitions remain with their owners.

- Removed the KMZ label-rendering namespace re-export; KML tag construction now stays owned by
  `kml_tree_helpers` while label rendering exposes only its rendering operations.

- Removed the KMZ test-helper namespace re-export; KML namespace assertions now import directly
  from `GIS.kmz.kml_tree_helpers`.

- Removed the Dagster production summary asset pass-through; the production aggregate retains
  the stage-8 asset only as private tuple wiring while its defining module owns the public
  symbol.

- Removed the unused `ihv_sorter.ensure_repo_import_paths` compatibility alias; package import
  bootstrapping now calls `direct_script_bootstrap.bootstrap_sorter_paths` directly.

- Removed the review-action S3 dispatcher’s redundant `CommandRunner` re-export; request
  builders now import the type from the CLI runtime that defines it.

- Removed the lazy `map.ingestion` package-level compatibility export table; callers now import
  ingestion helpers from their owning submodules.

- Removed embedded-GPS parser compatibility re-exports from the sorter and map extraction
  modules; callers now import the shared `gps_exiftool_parsing` owner directly.

- Removed the `map.ingestion.review_action_s3` compatibility facade; review-action request
  builders now live with the direct execution-report owner.

## 2026-07-10

- Updated the sorted-media Dagster report to use the current unsorted intake set assembly while
  retaining sorted-path discrepancy validation.

- Raised the live sorted-media extraction pod deadline to 14400 seconds so the current
  unsorted-intake embedded-GPS path can finish the largest media sets.

- Published the completed sorted-media mismatch apply report from Dagster to the configured S3
  report root so backup-machine reconciliation can fetch it directly without FUSE mounts.

- Added a bounded macOS S3 FUSE health probe that recovers active `Device not configured` and
  zero-capacity mounts by restarting the user rclone agent.

- Added `map/SORTING.md`, a current-state operator guide for Dagster source grouping,
  classification, GPS-to-block matching, source-specific route rules, split-candidate limits,
  review handling, and approval-gated S3 writes.

- Split BM25 cache refresh and Qdrant scroll fallback from hybrid retrieval orchestration while
  preserving search results.

- Split Dagster validation, review, and smoke defaults from core ingestion defaults while
  preserving run-config payloads.

- Split review-table Markdown rendering from report and artifact orchestration while preserving
  operator preview and CSV outputs.

- Split derivative job planning from derivative report file I/O while preserving planned
  product payloads.

- Split extractor requirement planning from external output execution while preserving sorted
  and unsorted metadata report payloads.

- Split video frame extraction from audio transcription and transcript segment construction
  while preserving video indexing outputs.

- Split Kubernetes failure-alert state persistence from SMTP delivery while preserving wrapper
  transition behavior.

- Split sorted embedded-GPS payload construction from extraction/cache orchestration while
  preserving sorted report metadata.

- Split reusable indexer CLI argument registration from parser-spec assembly while preserving
  all indexer command options.

- Split generic chunk-windowing helpers from path and chunk-record utilities while preserving
  page and artifact chunk outputs.

- Split spatial-assignment payload serialization from GPS polygon matching while preserving
  assignment and review outputs.

- Split retrieval score fusion, parent deduplication, and reranking from payload/candidate
  support while preserving hybrid search ordering.

- Split indexing progress-state helpers from shared runtime orchestration while preserving
  indexer state and result counts.

- Split the backup pre-upload reconcile entrypoint into focused CLI, report-action, and rclone
  runtime modules while preserving quarantine-first moves and non-destructive nightly uploads.

- Split the oversized unsorted review-table regression suite into focused row/rendering and
  artifact/decision modules with shared report fixtures.

- Split review-table row construction from row summary/count policy into
  `map.ingestion.review_table_summary`, so artifact and decision-sheet callers import summary
  ownership directly.

- Split field-capture sensor/KML source parsing into
  `GIS.field_capture.drone_schedule_inputs_sources`, leaving schedule calibration and cached
  payload orchestration in `analyze_drone_schedule_inputs.py`.

- Removed stale metadata-report helper aliases so sorted-report orchestration references
  `map.ingestion.metadata_report_files` directly for `SidecarLoader` and parent-path
  normalization.

- Split sidecar altitude parsing from GPS point and metadata serialization helpers while
  preserving the unsorted intake report payload contract.

- Split unsorted embedded-GPS cache path, read, and write ownership from extraction
  orchestration while preserving cache reuse and metadata payloads.

- Split local ExifTool embedded-GPS extraction from shared result and summary contracts while
  preserving local and S3 loader behavior.

- Split sorted-set coordinate evidence summaries from metadata assembly while preserving sorted
  report payloads.

- Split macOS installer environment-scaffold generation from LaunchAgent installation
  orchestration while preserving all install modes and credential files.

- Split Nextcloud public-share URL parsing from the WebDAV client while preserving listing
  behavior.

## 2026-07-09

- Restricted map spatial matching so I360 sets only use field-block polygons while Big-number
  route boundaries require M3M multispectral evidence above 50 m; relative altitude is
  preferred, with MRK `Ellh` accepted as the fallback for current M3M route captures while GPS,
  MSL, absolute, and generic altitude remain excluded.

- Added row-vs-source-set counts to the unsorted review-table summaries and tagged generated
  rows with source-set row indexes so split candidates no longer make Big-number route counts
  look like unique-set counts.

- Suppressed review-table split-row expansion for route-boundary best-fit captures, so repeated
  field-block hits from M3M scan patterns stay as one route review row.

- Limited split candidates to at most three ordered sections and disabled I360/Insta360 split
  candidates in both generation and stale review-table rendering.

- Grouped the JupyterHub Server Options profile picker into IHV-maintained containers and NRP
  default containers with a mounted KubeSpawner profile form template.

## 2026-07-08

- Suppressed misleading split-review rows for >95% dominant field-block GPS fits, kept repeated
  true split sections uniquely keyed, and processed the scoped dominant-field review-action
  run: 8 approved candidates, 1,950 S3 move operations, and 0 copy/delete failures.

## 2026-07-03

- Tagged duplicate `set_id` rows in unsorted review tables, decision sheets, approval
  manifests, object copy tags, and copy/move reports so same-block duplicate sets are visible
  and keep distinct review-row decision keys.

## 2026-07-02

- Added a backup-Mac pre-upload reconcile helper that fetches sorting reports through rclone,
  quarantines already-processed local `_unsorted` sources, mirrors sorted-prefix corrections
  locally with `rclone moveto`, and makes the nightly upload wrapper clear `DELETE_REMOVED`
  before uploading.

- Added a YOLO JupyterHub profile for `ihv-cenic`, including a CUDA PyTorch/Ultralytics wrapper
  image, in-cluster Kaniko build and environment-check manifests, explicit `ihv-data-cephfs`
  and `cvat-backend-data` mounts, a tracked YOLO training/inference notebook, and two
  dry-run-safe YOLOv8 reference notebooks for custom detection and quickstart workflows.

- Added a SAM3 JupyterHub profile for `ihv-cenic`, including a CUDA PyTorch/Hugging Face
  wrapper image, in-cluster Kaniko build and environment-check manifests, shared IHV/CVAT data
  mounts, the mounted `huggingface-token` Secret, and a tracked SAM3 training/inference
  notebook.

- Hardened the Dagster run-pod health CronJob by making `kubectl` use the mounted `map-dagster`
  service-account token explicitly, keeping token automounting explicit in the manifest, and
  adding full UTC observation timestamps to Kubernetes failure-alert mail.

- Split sorter set-date candidate collection into
  `scripts.ihv_sorter.set_date_candidate_collection`, leaving
  `scripts.ihv_sorter.set_date_cache` focused on cache keys, seeding, and mutation primitives.

- Retired the broad sorter `scripts.ihv_sorter.orchestration` facade by moving discovery into
  `scripts.ihv_sorter.orchestration_discovery` and retargeting internal callers/tests to
  focused owner modules.

- Replaced the sorter final-output writer's long argument list with
  `scripts.ihv_sorter.orchestration_final_outputs.FinalSorterOutputRequest`, keeping final
  report emission state grouped under the final-output owner.

- Moved sorter per-set processing request construction into
  `scripts.ihv_sorter.orchestration_set_processing`, leaving the CLI entrypoint focused on run
  sequencing while the processing owner maps resolved run state into its request object.

- Split sorter GPS assignment settings into `scripts.ihv_sorter.orchestration_gps_settings`,
  leaving the CLI entrypoint focused on run sequencing while exiftool resolution and GPS
  sampling normalization share one owner.

- Split sorter run setup into `scripts.ihv_sorter.orchestration_run_setup`, leaving the CLI
  entrypoint focused on run sequencing while input context resolution, path validation, output
  path selection, and progress tracker construction share one owner.

- Split sorter initial report/progress output lifecycle into
  `scripts.ihv_sorter.orchestration_initial_outputs`, leaving the CLI entrypoint focused on run
  sequencing while startup and discovered-set plaintext output writes share one owner.

- Split sorter previous-report reuse indexing into `scripts.ihv_sorter.set_reuse_index`,
  leaving `set_reuse` focused on per-set reuse decisions while processing and tests import the
  index owner directly.

- Split sorter inventory preparation into `scripts.ihv_sorter.orchestration_inventory`, leaving
  `orchestration_support` focused on progress and block-context helpers while the public
  orchestration facade still exports the inventory preparation helper.

- Split sorter final report emission into `scripts.ihv_sorter.orchestration_final_outputs`,
  leaving `orchestration_support` focused on progress/setup helpers while the public
  orchestration facade still exports the final-output writer.

- Split sorter fresh set processing into `scripts.ihv_sorter.orchestration_set_fresh`, leaving
  `orchestration_set_processing` focused on reuse/fresh/failure routing while fresh assignment,
  date resolution, waypoint lookup, and successful report construction share one owner.

- Split sorter set-processing result appends into
  `scripts.ihv_sorter.orchestration_set_results`, leaving `orchestration_set_processing`
  focused on fresh/reused processing decisions while result appends and progress updates share
  one owner.

- Split sorter failed structured-report records into `scripts.ihv_sorter.set_report_failures`,
  leaving `set_reports` focused on successful set assembly while orchestration and
  failed-record regression coverage import the failure owner.

- Split sorter sidecar-aware reuse refresh policy into
  `scripts.ihv_sorter.set_reuse_refresh_policy`, leaving `set_reuse` focused on previous-report
  indexing and reusable-record copy decisions while refresh regressions target the policy
  owner.

- Split sorter set-reuse fingerprint comparison into
  `scripts.ihv_sorter.set_reuse_fingerprints`, leaving `set_reuse_inventory` focused on
  inventory path indexing and fingerprint construction while reuse policy imports the
  comparison owner directly.

- Split sorter per-set processing into `scripts.ihv_sorter.orchestration_set_processing`,
  leaving `orchestration` focused on discovery facades while the sorter CLI and
  orchestration-flow tests import the processing owner directly.

- Split sorter failed-set plaintext rendering into
  `scripts.ihv_sorter.report_section_failed_set`, leaving `reporting` focused on dispatching
  failed records versus composing successful set reports.

- Retired `scripts.ihv_sorter.report_sections` by moving the remaining set-created and
  start/end position plaintext renderers into dedicated `report_section_*` modules and
  retargeting complete report composition to those owners.

- Split sorter chunk plaintext rendering into `scripts.ihv_sorter.report_section_chunks`,
  moving shared range-line formatting plus filename and video-point chunk sections out of
  `report_sections` while complete report composition imports the chunk owner directly.

- Split sorter routing-detail plaintext rendering into
  `scripts.ihv_sorter.report_section_routing_detail`, leaving `report_sections` focused on
  generic subsection rendering while report composition imports the routing-detail owner
  directly.

- Split sorter GPS seam plaintext rendering into `scripts.ihv_sorter.report_section_gps_seam`,
  leaving `report_sections` focused on generic subsection rendering while complete report
  composition imports the seam line owner directly.

- Split sorter folder GPS seam analysis into `scripts.ihv_sorter.set_report_gps_seam`, leaving
  `set_report_ranges` focused on generic range compression while report assembly and tests
  import the seam owner directly.

## 2026-07-01

- Added a CVAT/Nuclio-compatible SAM3 shim service with `GET /api/functions`,
  `GET /api/functions/{id}`, and `POST /api/function_invocations`, plus an in-cluster image
  build script, Kubernetes deployment, S3-backed SAM3 model cache, and an opt-in CVAT Helm
  overlay that points serverless annotation at the shim without requiring Nuclio CRDs or
  Docker-in-Docker. The live CUDA shim image was deployed in `ihv-cenic`, and CVAT's
  `LambdaGateway` can list and invoke `pth-facebookresearch-sam3` through the shim service.

- Added a Kubernetes Job-backed SAM3 Hugging Face-to-S3 mirror workflow plus an opt-in CVAT
  Nuclio overlay that sets the controller target namespace through Helm, uses namespaced RBAC,
  sets a GitLab registry push prefix, and includes an admin-only CRD render script so
  auto-annotation can be enabled after cluster-scoped Nuclio CRDs are installed.

- Added a standalone namespace-scoped Nuclio Helm release path named `cvat-nuclio`, with
  Kaniko, Helm-managed Nuclio RBAC disabled to avoid namespace RBAC escalation, explicit
  controller namespace scoping, and the CVAT-compatible dashboard service name
  `cvat-nuclio-dashboard`.

- Added explicit non-Helm Nuclio namespace RBAC for pods, services, deployments, jobs,
  ingresses, and HPAs so the standalone Nuclio service account can manage function runtime
  resources without requiring wildcard RBAC grants.

- Added deferred Nuclio CRD RBAC for the standalone `cvat-nuclio` service account so function
  APIs can be enabled by rerunning the namespace deploy script after cluster-scoped Nuclio CRDs
  exist.

- Added transition-aware Kubernetes failure-alert state tracking so wrappers record OK/failing
  status, repeated failures dedupe through `FAILURE_ALERT_STATE_FILE`, and
  `SEND_RECOVERY_ALERTS=1` enables recovery emails.

- Connected CVAT to the `ihv-cenic` S3 bucket with an `IHV_UPLOAD/` source cloud storage and a
  `_cvat/` output cloud storage, including a repeatable configuration script and the backend
  smokescreen setting needed for in-cluster RGW access. The records are scoped to the
  `IHVCENIC` CVAT organization so they appear in the default organization workspace.

- Deployed CVAT `2.69.0` to the `ihv-cenic` namespace for YOLO labeling, adding pinned Helm
  values, HAProxy ingress, generated-secret deployment, and live check scripts under `yolo/`.

- Split sorter start/end position helpers into `scripts.ihv_sorter.set_report_positions`,
  leaving `scripts.ihv_sorter.set_report_records` focused on base structured records and
  set-created payloads.

- Split sorter destination and chunk-record helpers into
  `scripts.ihv_sorter.set_report_chunks`, leaving `scripts.ihv_sorter.set_report_records`
  focused on base structured records, set-created payloads, and position records.

- Split sorter nearest-block review helpers into `scripts.ihv_sorter.set_report_nearest`,
  leaving structured record helpers and block-mix summarization to consume one shared owner for
  nearest-block display tags and nearest-unknown payloads.

- Split sorter assignment summary helpers into
  `scripts.ihv_sorter.set_report_assignment_summary`, leaving `scripts.ihv_sorter.set_reports`
  to consume report-ready assignment counters and GPS warnings during structured set record
  assembly.

- Split sorter block-mix summary helpers into `scripts.ihv_sorter.set_report_block_mix`,
  leaving `scripts.ihv_sorter.set_reports` focused on composing complete structured set report
  records.

- Split sorter M3M waypoint report helpers into `scripts.ihv_sorter.set_report_waypoints`,
  leaving `scripts.ihv_sorter.set_reports` focused on block-mix summarization and full set
  report assembly.

- Narrowed sorter structured set-report assembly so `scripts.ihv_sorter.set_reports` uses
  `scripts.ihv_sorter.set_report_records` as the record-shape owner instead of exposing its
  lower-level helpers as wrapper-module attributes.

- Moved sorter routing-detail, waypoint, nearest-unknown, and position line rendering into
  `scripts.ihv_sorter.report_sections`, leaving `scripts.ihv_sorter.reporting` focused on
  composing complete plaintext set reports.

- Narrowed sorter plaintext reporting so `scripts.ihv_sorter.reporting` owns only complete
  set-report line rendering while lower-level subsection helpers stay under
  `scripts.ihv_sorter.report_sections`.

- Consolidated sorter set-completion progress bookkeeping behind one orchestration helper, so
  successful, reused, and failed set-report paths share the same processed-set counter,
  current-file reset, and `processing_sets` heartbeat write.

- Split sorter reused and failed set report append paths into dedicated orchestration helpers,
  keeping `process_discovered_sets` focused on reuse detection, fresh processing, and exception
  flow.

- Added `GpsAssignmentSettings` for sorter set orchestration, replacing repeated S3, polygon,
  ExifTool, sampling, bounds, and folder metadata-overlay argument bundles across the CLI,
  orchestration request, and GPS assignment helpers.

- Split sorter GPS assignment projection helpers into
  `scripts.ihv_sorter.gps_assignment_projection`, leaving `gps_assignment_sets` focused on
  folder/non-folder strategy selection, metadata sampling progress, and assignment
  orchestration.

- Split sorter JSON report payload assembly into `scripts.ihv_sorter.reporting_payload`,
  leaving `reporting_io` focused on heartbeat, plaintext, and JSON file writes while the new
  owner builds report-shape payloads and discrepancy notes.

- Split sorter KML distance helpers into `scripts.ihv_sorter.kml_distance`, leaving
  `kml_blocks` focused on polygon bounds, point-in-polygon lookup, block hit counting, and
  deterministic count payloads while distance and nearest-block review helpers live with their
  geometry-distance owner.

- Split sorter discovery media grouping into `scripts.ihv_sorter.scan_discovery_media`, leaving
  `scan_discovery` focused on local/S3 source traversal and set-limit handling while the new
  helper owns `find`-based media collection, S3-key media-path filtering, source/folder
  grouping, and the drone set-builder adapter.

## 2026-06-30

- Split sorter inventory report helpers into `scripts.ihv_sorter.scan_inventory_reports`,
  leaving `scan_inventory` focused on normalized local/S3 snapshot creation while the new
  helper owns previous-report loading, inventory summaries, tree payloads, and scan diffs.

- Split sorter set-reuse inventory fingerprints into `scripts.ihv_sorter.set_reuse_inventory`,
  leaving `set_reuse` focused on previous-report reuse policy while the new helper owns
  inventory path indexing, relevant-path discovery, and fingerprint comparison.

- Split sorted-alignment target matching into
  `storage/scripts/align_local_sorted_to_s3_matching.py`, leaving the planner focused on
  `MovePlan` assembly, audit CSV output, and filesystem conflict classification while matching
  owns prefix lookup, normalized path comparison, and S3 candidate scoring.

- Moved sorter set-level GPS projection helpers into `scripts.ihv_sorter.gps_assignment_sets`,
  leaving `gps_assignment` focused on per-file sidecar/ExifTool block assignment while set
  orchestration owns sampled-assignment expansion and folder-sidecar point alignment.

- Split generic GPS point sampling and sequence-alignment helpers into
  `scripts.ihv_sorter.gps_sampling`, leaving `gps_parsing` focused on sidecar text parsing and
  coordinate coercion while sorter assignment, ExifTool parsing, and map ingestion share the
  sampling owner directly.

- Split captured folder-structure parsing into
  `storage/scripts/align_local_sorted_to_s3_folder_structure.py`, leaving the inventory helper
  focused on live local/S3 object entries while the CLI selects the local input source
  explicitly.

- Split sorted-alignment mismatch report prefix extraction into
  `storage/scripts/align_local_sorted_to_s3_report.py`, leaving the inventory loader focused on
  local/S3 object entries while the report helper owns `PrefixMove` parsing and validation.

- Split local sorted-storage alignment execution into
  `storage/scripts/align_local_sorted_to_s3_execution.py`, leaving the planner focused on
  deterministic match decisions and audit output while move/delete/prune side effects live in
  the execution helper.

- Split sensor-sheet inventory row matching into
  `GIS.scripts.enrich_sensor_sheet_inventory_matching`, leaving workbook loading and default
  inventory record descriptions in `enrich_sensor_sheet_inventory`.

- Split review-action copy result rows and summary counts into
  `map.ingestion.review_action_copy_report`, leaving `review_action_copy_move` focused on
  copy/delete orchestration while the report owner builds stable operation rows and count
  summaries.

- Split review-action copy grouping into `map.ingestion.review_action_copy_groups`, leaving
  `review_action_copy_move` focused on copy/delete execution and report summaries while the
  grouping owner handles source-key groups and same-size duplicate-destination allowance.

- Moved spatial-assignment best-fit suggestion and weak route-boundary checks into
  `map.ingestion.spatial_best_fit`, leaving assignment decisions to consume the best-fit policy
  owner instead of carrying route-boundary interpretation helpers locally.

- Removed the checked-in generated local sorted-storage alignment move script and plan CSV, and
  ignored future generated sorted-alignment artifacts so the Python planner remains the source
  of truth.

## 2026-06-29

- Moved AWS CLI review-action copy/delete/rollback helpers into
  `map.ingestion.review_action_cli_s3`, leaving `review_action_s3_execution` focused on
  Python-vs-CLI dispatch while preserving its public functions.

- Moved Python S3 review-action copy/delete execution into
  `map.ingestion.review_action_python_s3`, leaving `review_action_s3_execution` focused on
  runtime dispatch, rollback, and AWS CLI execution helpers.

- Centralized review-queue report refreshes in `map.ingestion.report_update_helpers`, so
  spatial classification and asset organization share one path for replacement set records,
  review queue rows, and sorting-status summary counts.

- Centralized post-processor report payload updates in `map.ingestion.report_update_helpers`,
  so spatial classification, asset organization, and derivative planning share the same
  clone/summary/section replacement helper.

- Shared non-zero GPS coordinate coercion between compact ExifTool parsing and ExifTool
  metadata CSV rows, so embedded GPS placeholder and range checks stay in one parser owner.

- Reused the shared GPS point sampler for sidecar GPS metadata serialization, keeping sidecar
  and embedded GPS point caps aligned around endpoint-preserving sampling.

- Split shared ExifTool GPS text parsing into `scripts.ihv_sorter.gps_exiftool_parsing`,
  leaving `scripts.ihv_sorter.gps_parsing` focused on sidecar parsing and general point helpers
  while map ingestion and the standalone sorter keep the same compact lat/lon and Insta360
  expanded telemetry behavior.

- Limited the Dagster run-pod health CronJob to non-terminal pod phases before downloading pod
  JSON, avoiding alerts caused by large retained completed-pod history.

- Moved shared extractor requirement summaries into `map.ingestion.extractor_outputs`, removing
  sorted metadata's dependency on unsorted intake for required-tool/package bookkeeping.

- Moved sidecar GPS metadata loading and sampled point serialization into
  `map.ingestion.unsorted_intake_sidecar_gps`, so sorted and unsorted file-record builders use
  the sidecar GPS owner directly.

- Moved unsorted intake summary-count construction into
  `map.ingestion.unsorted_intake_report_payload`, leaving `unsorted_intake_sets` focused on
  grouped set-record assembly.

- Moved unsorted sorting-candidate destination planning into
  `map.ingestion.unsorted_sorting_candidate`, leaving unsorted set-record assembly focused on
  grouping, metadata extraction, and spatial evidence.

- Split unsorted intake report payload assembly into
  `map.ingestion.unsorted_intake_report_payload`, leaving `unsorted_intake` focused on S3
  scanning, per-set fanout, cache reads/writes, and report file output.

- Moved split-candidate thresholds and home-point context filtering into
  `map.ingestion.split_candidate_policy.SplitCandidatePolicy`, replacing the detector's loose
  threshold keyword bundle with one documented policy object.

- Split split-candidate section payload construction into
  `map.ingestion.split_candidate_sections`, leaving split-candidate detection focused on the
  report-level decision while the helper owns contiguous sections, shared context media
  summaries, and revisit counting.

- Split launch/landing GPS outlier counting into `map.ingestion.spatial_assignment_outliers`,
  leaving spatial assignment focused on assignment decisions and report payload assembly while
  the helper owns the strict 1% H2/H4/I tail policy.

- Moved route-boundary sorting-review helpers into `map.ingestion.spatial_route_boundaries`,
  keeping unsorted intake focused on candidate assembly instead of route-boundary policy text.

- Centralized spatial capture-context construction from classification payloads in
  `SpatialCaptureContext.from_classification`, reducing repeated source/asset-class/modality
  extraction across unsorted intake, sorted metadata, and spatial classification.

- Split generic route-boundary label predicates and Big-number capture filtering into
  `map.ingestion.spatial_route_boundaries`, leaving `spatial_best_fit` focused on best-fit
  scoring.

- Added `map.ingestion.spatial_capture_context` so spatial assignment and split-candidate
  detection share one documented capture-context object when filtering Big-number route
  boundaries.

- Hardened full unsorted intake report runs in Dagster by retrying transient AWS CLI report
  artifact writes, listing M3M flight folders through exact set prefixes instead of broad
  parent scans, and invalidating stale unsorted per-set report caches before the full
  extraction rerun.

## 2026-06-26

- Split sorted embedded-GPS cache ownership into `map.ingestion.sorted_embedded_gps_cache`,
  leaving `sorted_embedded_gps` focused on eligible media grouping, skip decisions, loader
  selection, metadata normalization, M3M band reuse, and attachment while the cache helper owns
  schema versioning, cache keys, cache paths, reads, and writes.

- Split unsorted intake inventory discovery into `map.ingestion.unsorted_intake_inventory`,
  leaving `unsorted_intake` focused on full, per-set, merged, and written report payload
  orchestration while the helper owns scannable object listing, processed-copy filtering,
  grouped set-path discovery, and narrow per-set listing-prefix calculation.

- Split review-table decision-sheet preservation into
  `map.ingestion.review_table_decision_sheet`, leaving `review_table` focused on report
  loading, artifact path selection, Markdown rendering, CSV/JSON writes, and Dagster preview
  payloads while the helper owns decision columns, existing decisions, ignore filtering, and
  refreshed decision-row merging.

- Split review-table split-candidate row expansion into
  `map.ingestion.review_table_split_rows`, leaving `review_table_rows` focused on base set-row
  evidence while the split-row owner handles split columns, fan-out, destination rewriting,
  shared context, and split reason/category merging.

- Split unsorted intake extracted metadata assembly into
  `map.ingestion.unsorted_intake_extracted_metadata`, leaving `unsorted_intake_sets` focused on
  grouping, file-record construction, spatial assignment, split candidates, and sorting hints.

- Split Dagster media step-pod runtime settings into `map.ingestion.dagster_step_config`,
  leaving `dagster_config` focused on asset/job defaults while run-config builders import
  Kubernetes concurrency, retry/deadline, and bad-node avoidance settings from the step-pod
  owner.

- Split sorted-media mismatch row construction into
  `map.ingestion.sorted_media_tag_mismatch_rows`, leaving `sorted_media_tag_mismatches` as the
  JSON/CSV/Markdown artifact facade and moving split-candidate row assertions into focused
  row-builder tests.

- Split review-action existing-destination matching into
  `map.ingestion.review_action_s3_destinations`, leaving the S3 execution runtime focused on
  AWS CLI/boto3 side effects while preserving already-copied, already-moved, and same-size
  duplicate-destination decisions through focused tests.

- Split review-action S3 copy/move execution, duplicate-source move, same-size duplicate
  destination, and rollback coverage into a focused test module, leaving the broad
  review-action workflow test suite focused on sheet parsing, decision application, and report
  generation.

## 2026-06-25

- Shared standalone sorter source media grouping between local and S3 discovery, so Mini and
  M3M set builders receive one child-folder/loose-media partitioning shape while preserving M3M
  direct-child-only grouping.

- Moved the Mini timestamp-grouping suffix allowlist into `map.ingestion.dji_capture_keys`, so
  unsorted path grouping uses the same helper for DJI capture-token parsing and
  groupable-object eligibility.

- Shared DJI capture-token parsing between the map intake path grouper and the standalone
  sorter by moving the `DJI_YYYYMMDDHHMMSS[_NNN]` filename parser into
  `map.ingestion.dji_capture_keys`.

- Centralized standalone sorter video-extension ownership so ExifTool GPS sampling and per-file
  assignment now consume the discovery-owned `VIDEO_EXTS` set instead of maintaining a second
  suffix list.

- Aligned standalone `scripts/ihv_sorter` Mini discovery with the map intake behavior by
  grouping Mini `.mp4`, `.lrf`, and still-image media by DJI timestamp/index filename tokens,
  preserving legacy fallback grouping for unmatched Mini files, and documenting that Mini
  subfolders are no longer the sorter set boundary.

- Changed Mini unsorted intake grouping to form logical sets from matching DJI timestamp/index
  filename tokens for `.lrf`, `.srt`, `.mp4`, and `.jpg` files inside shared DCIM folders, so
  one Mini subfolder can produce multiple starting sets before downstream GPS, split-candidate,
  and review-table logic runs.

- Split unsorted intake report tests by ownership, moving processed-copy filtering, ETag
  reupload, and max-set bounded-run coverage into
  `tests/test_map_ingestion_unsorted_intake_filtering.py` while keeping report construction,
  extractor-output, spatial assignment, and review queue assertions in the original report test
  module.

- Split unsorted intake set-record option wiring into
  `map.ingestion.unsorted_intake_record_options`, so full-report and per-set report builders
  share block-KML loading, embedded-GPS loader defaults, and extractor-output config assembly
  while `unsorted_intake` stays focused on report orchestration.

- Moved UgCS route-boundary records and polygon-route extraction into
  `GIS.scripts.ugcs_route_geometry`, leaving the boundary exporter focused on KML/manifest
  output and the route-summary row builder independent of the boundary CLI module.

- Split UgCS route-summary CSV value rendering into `GIS.scripts.ugcs_route_summary_values`,
  leaving `ugcs_route_summary_rows` focused on field selection and row assembly.

- Split shared UgCS route coordinate normalization and block coverage helpers into
  `GIS.scripts.ugcs_route_geometry`, so boundary KML extraction and route-summary CSV rows use
  one radian/degree conversion and polygon-closing path.

- Split split-candidate GPS evidence ordering and capture grouping into
  `map.ingestion.split_candidate_evidence`, keeping `split_candidates` focused on block-section
  decisions and candidate payload assembly.

- Split review-action copy/move report planning and execution into
  `map.ingestion.review_action_copy_move`, leaving `review_action_s3` as the public facade for
  copy/tagging and rollback request handling.

- Split UgCS route-summary row construction into `GIS.scripts.ugcs_route_summary_rows`,
  reducing the CLI exporter to source loading, CSV writing, manifest output, and argument
  handling while keeping row metadata normalization under a focused owner module.

- Split shared UgCS route source loading into `GIS.scripts.ugcs_route_sources`, leaving
  route-boundary geometry/export logic in `extract_ugcs_route_boundaries` while route-summary
  exports import source loading from the shared owner module.

- Split review-action Python S3 client helpers into `map.ingestion.review_action_python_s3`,
  removed the unused in-file Python source-head wrapper, and brought the AWS CLI-focused
  `review_action_s3_execution` module below the 500-line hotspot threshold.

- Consolidated review-action S3 existing-destination preflight handling so the AWS CLI and
  Python S3 copy paths share one decision helper for already-copied objects,
  source-already-moved reruns, and same-size duplicate-destination moves.

- Centralized Dagster step-pod node-exclusion parsing and Kubernetes node-affinity
  construction, documented that unsorted review-table set pods inherit sorted node exclusions
  unless `MAP_UNSORTED_MEDIA_STEP_AVOID_NODES` is set, refreshed the current Dagster runtime
  image tag in the README, and covered the inherited/override/clear scheduling behavior in
  focused run-config tests.

## 2026-06-24

- Pinned the Dagster runtime image to upstream ExifTool 13.59, moved the live Dagster image tag
  to `20260625-exiftool-1359-cache-bump`, made `.insv` extraction prefer expanded telemetry
  tracks over single compact GPS points, and bumped the unsorted embedded GPS plus per-set
  report cache schemas so I360 media is re-extracted instead of reusing stale no-GPS payloads.
- Bumped the sorted embedded-GPS and per-set report cache schemas so the sorted metadata
  Dagster job reruns under the same expanded `.insv` GPS extraction and split-candidate logic.
- Suppressed sorted-media move findings whose target is a UgCS route boundary and excluded
  route-boundary-only sections from split-candidate planning, keeping the H4-to-H5 field-block
  mismatch while dropping boundary-driven false positives.
- Suppressed sorted split-candidate findings at merge time when matching sibling sorted sets
  already exist under the candidate field blocks, avoiding re-splitting drone storage slices
  that are already represented as adjacent sorted sets.
- Added `nautilus-it-gpu05.fullerton.edu` to the sorted-media Dagster step avoid-node list
  after a silent step-worker socket hang on that node during the live sorted report rerun.

- Added spatial best-fit evidence for overlapping field-block and UgCS route-boundary matches,
  keeping multi-block sets in review while surfacing the preferred field or route boundary in
  unsorted review-table artifacts, and keeping weak route-boundary-only fits out of ready
  sorting candidates.
- Filtered unsorted intake and review-table refreshes through the executed sorting copy report
  so accepted sets that were already copied into sorted storage no longer reappear in the
  unsorted review queue.
- Changed accepted review-action execution from source-retaining copy/tagging to verified
  moves: every selected destination for a source key is copied and verified before the original
  `_unsorted` source object is deleted, with new move status recorded in the copy report, S3
  operations now honor the `S3_ENDPOINT_URL` environment fallback, and same-size duplicate
  source folders that normalize to one sorted destination can be cleared after the shared
  destination is verified.

- Linked GIS sensor records to the checked-in InfluxDB device export by adding Influx
  `device_name` tag matching to the live sensor loader and exposing the
  `--influx-device-source` CLI option.

- Promoted `GIS/IHV-2026-06-24.kmz` as the current boundary source of truth, updated KMZ helper
  defaults and docs, copied it to the live Dagster `IHV-current.kmz` alias, and loaded 44
  boundary records into the live catalog.

- Added a UgCS route-summary CSV exporter and generated per-mission `route-summary.csv` files
  plus `route-summary-manifest.json` beside the June 24 route-boundary KML output.

- Linked M3M-style multispectral source sets to planned NDVI/vegetation-index derivative
  products in derivative reports, registered dataset records, and STAC item properties.

- Linked I360 captures with parsed embedded GPS points to the GPS telemetry records in
  `metadata/I360_EMBEDDED.csv`, carrying the reference through intake reports, registered
  dataset records, and STAC item properties.

- Added bounded Dagster run-launcher Job retry/deadline settings plus a live
  `map-dagster-run-pod-health` CronJob that checks `app=map-dagster-run` pods for stuck
  scheduling and image-pull states through the shared failure-log and SMTP alert path.

- Added a UgCS route-boundary KML exporter for local JSON files or S3 prefixes and generated
  the June 24 route-boundary KML set under `GIS/ugcs-export-2026-06-24-boundaries/`, with
  source-file subfolders, radian-to-degree coordinate conversion, and a manifest.

- Added UTC timestamps to generated local sorted-folder alignment plan and move-script
  filenames while preserving numeric collision guards for repeated review-action runs.

- Moved local sorted-folder alignment test import bootstrapping into the shared pytest
  configuration and documented the `storage/scripts` test import path.

- Made local sorted-folder alignment test path setup explicit, replacing side-effect-only
  imports in the shell-rendering tests.

- Split local sorted-folder alignment tests by inventory, planning, and shell-rendering owners,
  with shared import setup for copied-script helper modules.

- Split local sorted-folder correction-report sync rows into a documented prefix-move helper
  with direct coverage for skipped rows, no-op moves, and relative S3 prefix extraction.

- Split local sorted-folder S3 list-page parsing into a documented helper with coverage for
  folder markers, wrong-prefix objects, and hidden macOS files.

- Split local sorted-folder S3 inventory command construction into a documented helper with
  focused coverage for endpoint, profile, and pagination flags.

- Consolidated the local sorted-folder alignment shell renderer into named script fragments and
  a shared folder-structure snapshot writer.

- Removed unused package-import fallbacks from the local sorted-folder alignment helper modules
  and normalized their direct helper contracts.

- Narrowed the local sorted-folder alignment CLI back to CLI-only imports, moved its tests onto
  the inventory/planning/shell helper owners, and documented the planning helper contracts.

- Split local sorted-folder alignment inventory loading into
  `storage/scripts/align_local_sorted_to_s3_inventory.py`, keeping S3/local scans and applied
  prefix-report parsing separate from move planning.

- Split sorted metadata cache coverage into
  `tests/test_map_ingestion_sorted_metadata_cache.py`, leaving the sorted GPS test suite
  focused on embedded GPS extraction strategy and reducing it from 472 to 311 lines.

- Split embedded GPS test ownership into local extraction, ExifTool parser, and S3 loader
  modules, reducing the original broad embedded GPS test file from 498 to 258 lines.

- Split review-action local alignment artifact tests into
  `tests/test_map_ingestion_review_action_alignment.py` and moved shared review-action workflow
  fixture setup into `tests/map_ingestion_review_action_support.py`.

- Split the local sorted-folder alignment planner into a thin
  `storage/scripts/align_local_sorted_to_s3.py` CLI plus planning and shell-rendering helper
  modules, and documented that copied planner runs need the sibling helper files.

- Split sorted metadata GPS/cache tests and mismatch-artifact tests into
  `tests/test_map_ingestion_sorted_metadata_gps.py` and
  `tests/test_map_ingestion_sorted_metadata_mismatches.py`, leaving the main sorted metadata
  report test module focused on sidecar linking, extractor output, CLI, and preview coverage.

- Split Dagster run-config/defaults tests into
  `tests/test_map_ingestion_dagster_run_config.py`, bringing the broad optional Dagster
  entrypoint suite below 500 lines.

- Split sorted metadata merge/payload tests into
  `tests/test_map_ingestion_sorted_metadata_report_payload.py`, keeping the main sorted
  metadata report test module focused on report construction and extraction behavior.

- Split sorted metadata partial-report merge, report envelope construction, and summary
  aggregation into `map.ingestion.sorted_metadata_report_payload`, keeping
  `map.ingestion.metadata_report` focused on sorted S3 listing, per-set report construction,
  cache use, and JSON writing.

- Split sorted mismatch AWS CLI/S3 execution helpers into `map.ingestion.sorted_mismatch_s3`,
  keeping `map.ingestion.sorted_mismatch_corrections` focused on correction workflow
  orchestration, report assembly, and conflict bookkeeping.

- Split ExifTool GPS CSV and expanded Insta360 telemetry parsing into
  `map.ingestion.embedded_gps_exiftool`, narrowing `map.ingestion.embedded_gps` to local
  extraction orchestration, payload normalization, media support checks, and summary
  serialization.

- Split unsorted set-level GPS/altitude aggregation into `map.ingestion.gps_metadata_summary`
  and unsorted embedded GPS attachment/cache handling into
  `map.ingestion.unsorted_embedded_gps`, narrowing `map.ingestion.unsorted_intake_metadata` to
  file records, sidecar parsing, and classification helpers.

- Split sorted split-candidate action-plan construction into
  `map.ingestion.sorted_split_candidate_plan`, keeping media/sidecar assignment logic separate
  from sorted mismatch report artifact writing.

- Moved catalog-only adjacent I360 video segment grouping into
  `map.ingestion.unsorted_i360_segments`, keeping clustering and handoff evidence separate from
  unsorted set assembly.

- Split sorted mismatch correction planning into `map.ingestion.sorted_mismatch_plan`, keeping
  approved-row object plans, split-candidate parsing, and object comparison helpers separate
  from S3 copy/delete execution.

- Split S3 embedded GPS media loading into `map.ingestion.embedded_gps_s3`, removed an unused
  private GPS CSV parser wrapper, and narrowed `map.ingestion.embedded_gps` to local ExifTool
  parsing and metadata normalization.

- Moved unsorted per-set report cache schema, path hashing, reads, and writes into
  `map.ingestion.unsorted_set_report_cache`, bringing `unsorted_intake.py` below 500 lines.

- Moved sorted set-level evidence extraction, embedded GPS gating, coordinate summaries, GPS
  evidence file rows, and spatial assignment into `map.ingestion.sorted_set_metadata`, bringing
  `metadata_report.py` below 500 lines.

- Split sorted file-record construction into `map.ingestion.sorted_file_records` and moved the
  shared AWS CLI-backed sidecar text loader into `map.ingestion.s3_text_objects`, removing
  those responsibilities from the sorted metadata report assembly module.

- Moved sorted per-set metadata report cache reads, writes, path hashing, and signature payload
  construction into `map.ingestion.sorted_set_report_cache`, trimming cache ownership out of
  the sorted report assembly module.

- Split sorted embedded-GPS extraction helpers into `map.ingestion.sorted_embedded_gps`,
  preserving cache keys, batch extraction, sidecar-skip annotations, and M3M band reuse while
  keeping sorted metadata report assembly focused on report shape and validation.

- Centralized Dagster per-set partial artifact key/path construction for sorted and unsorted
  metadata fan-out jobs in the shared report-writer helper, removing duplicated hashing and
  path-building logic from both job modules.

- Added `boto3` to the Dagster ingestion image, configured future map review-action runs to use
  the in-process boto3 S3 runtime with 32 workers, rolled out `20260624-boto3-review-actions`,
  and applied the accepted unsorted review decisions in Dagster run
  `ec30e6f1-a029-479f-8915-82303396eb34` with 28,238 executed copy/tag operations and zero
  failures.

- Changed generated local sorted-folder alignment artifacts to use sequential filenames such as
  `align_local_sorted_to_s3_moves-001.sh`, so later review-action runs do not overwrite earlier
  storage-machine move scripts.

- Hardened local sorted-folder move scripts so missing sources are written to
  `local-sorted-move-conflicts.txt`, empty conflict logs are removed, and each run writes
  `folder_structure_before.txt` plus `folder_structure_after.txt` for auditing.

## 2026-06-23

- Added a dry-run-first local sorted-folder alignment planner plus a generated shell move
  script that runs from a local `_sorted_data/BLOCKS` folder and maps paths from
  `folder_structure.txt` to the S3 sorted-prefix correction report before nightly upload.

- Added Windows storage mount helpers for drive-letter access to `s3://ihv-cenic` and the
  CephFS WebDAV endpoint, plus operator setup docs for rclone and WinFsp.

- Added a report-level sorted-media split-candidate detector that identifies contiguous
  multi-block GPS sections, surfaces a `split_candidate` validation category, and includes
  proposed split blocks/sections in `sorted-media-tag-mismatches.*`.

- Wired approved sorted-media split-candidate rows into the mismatch correction executor with
  machine-readable split plans, per-block media copies, duplicated sidecars, destination
  verification, and source cleanup that preserves files assigned to the original block.

- Added catalog-only I360 adjacent-segment grouping for unsorted intake reports so ready
  captures from the same camera folder, date, and block keep their original sorting candidates
  while registration receives shared catalog group IDs when timestamps and GPS handoff points
  are close.

- Moved Dagster unsorted/sorted per-set partial reports, embedded GPS caches, and per-set
  report caches to an S3 artifact root by default after an in-cluster benchmark showed 1,000
  small JSON writes were about 4x faster on S3 than the current reports PVC.

- Added DJI altitude extraction to unsorted and sorted metadata runs, using sidecar altitude
  from SRT/MRK/GPX/CSV when available and embedded ExifTool altitude otherwise, and exposed
  `average_altitude_m` in the unsorted review table.

- Refreshed live Dagster ConfigMaps, restarted the `map-dagster-webserver` and
  `map-dagster-daemon` deployments, and reran the latest unsorted operator review report in
  Dagster run `8c3d4770-42c0-46ea-8c23-9fa7cc9ec019`, producing 216 rows with the revised GPS
  and altitude metadata columns.

- Added automatic S3 publishing for completed sorted and unsorted Dagster report artifacts
  after merge, while keeping local report copies on the reports PVC; the latest unsorted report
  files were copied to `s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/`.

- Added source, operator-facing media type, first timestamp, and last timestamp columns to the
  unsorted review-table CSV, JSON, decision CSV, and Markdown artifacts.

## 2026-06-22

- Hardened the macOS S3 LaunchAgent so the Finder-visible `/Volumes/ihv-s3` mount is kept alive
  after clean rclone exits, stale FUSE mounts are not layered over, and Finder gets a nonzero
  virtual disk size for the object-store mount.

- Hardened sorted metadata Kubernetes step fan-out with configurable bad-node exclusions and
  finite step-pod active deadlines so stuck extraction pods can be retried through Job backoff.

- Added a Dagster operator job for applying accepted sorted-media tag mismatch corrections with
  verified S3 prefix moves and conflict backups outside `BLOCKS/`.

- Applied the accepted sorted-media tag mismatch corrections through Dagster run
  `3f2da513-1451-4e6c-90b6-8d3a91d98a4e`, then reran sorted metadata verification in run
  `25144571-5fd6-45b2-a836-3766cde045b4`; the regenerated mismatch artifacts report
  `flagged_count=0`, `ready_set_count=30`, and `review_needed_set_count=0`.

- Added takeoff/landing GPS outlier suppression for combined `I`, `H2`, and `H4` block hits
  below 1% of valid set coordinates so tiny launch/landing tails no longer force mixed-block
  review.

- Added sorted metadata speedups for repeated runs: ETag/size embedded-GPS cache files,
  inventory-signature per-set report caching, sidecar-first embedded GPS skipping, M3M band GPS
  reuse, and still-image S3 range reads before full downloads.

- Added pod delete RBAC to the map Dagster run-launcher Role so Kubernetes step executor
  cleanup can remove failed or orphaned step pods.

- Refreshed the live Dagster ConfigMaps, safe-restarted the webserver and daemon, cleaned the
  five orphaned step Jobs from sorted metadata run `2f7ab523-8284-481c-a863-78c7ed7c42f1`, and
  launched cache-aware rerun `9b5f06f9-5e6d-468c-9964-56f19eda60c5`.

- Added a bounded Kubernetes step Job backoff default for sorted metadata extraction pods so
  transient `NodeNotReady` evictions can retry before failing the whole Dagster run.

- Batched sorted embedded-GPS ExifTool parsing per set after S3 range/full downloads and
  verified retry-enabled sorted metadata run `bc216507-bd36-4426-a10c-55f01d001059` completed
  successfully.

- Added sorted-media tag-mismatch JSON/CSV/Markdown artifact generation to the sorted metadata
  merge step so `sorted-media-tag-mismatches.*` refreshes with each successful report,
  including per-block GPS coordinate counts and percentages for flagged sorted-folder
  mismatches.

- Fixed sorted metadata set-pod extraction so per-set recursive S3 listings are filtered back
  to each exact parent prefix, preventing ancestor folders from reprocessing child-folder
  files.

- Split the standalone sorted-media metadata Dagster job into dynamic Kubernetes step pods so
  each sorted set's metadata extraction runs in an individual pod before merging the standard
  report output.

- Added a configurable sorted metadata set-pod concurrency cap and set the cluster default to
  12 simultaneous extraction pods per run.

- Moved Dagster local artifact storage to the shared `/var/lib/map-ingestion/dagster-storage`
  PVC path so dynamic step pods can read discovery outputs across Kubernetes pods.

- Added `procps` / `ps` to the packaged Dagster runtime image and moved the manifest to the
  `20260622-sorted-set-pods-ps` tag.

- Expanded sorted-media metadata runs to extract embedded GPS from every eligible image/video
  in each sorted set, keep every emitted video GPS record, and include richer per-set
  coordinate summaries.

- Extended sorted-media metadata reports to reuse unsorted-intake GPS evidence parsing, spatial
  assignment, and classification correlation so sorted folder assignments are flagged when they
  disagree with extracted coordinates or metadata-derived classification.

## 2026-06-21

- Deployed the refreshed sorter and Dagster code ConfigMaps to the cluster and restarted
  Dagster webserver/daemon workloads.

- Raised the bounded map cluster-smoke default so the live Dagster smoke job reaches ready
  sorting candidates and verifies copy/tagging dry-run operations.

- Removed the stale single-op Dagster run-config wrapper.

- Centralized Dagster named-op run-config wrapping.

- Centralized Dagster asset-job selection construction in the job builder.

- Moved standalone Dagster job asset selections onto the typed standalone asset set.

- Decoupled Dagster job construction from eager standalone asset imports.

- Routed Dagster standalone job wiring through a typed standalone asset set.

- Centralized Dagster asset-job wiring around an ordered job spec table.

## 2026-06-20

- Split standalone Dagster asset groups into sorted-media, operator-review, validation-summary,
  and smoke modules.

- Split shared Dagster stage-output payload shaping out of report execution helpers.

- Split standalone review-table artifact payloads out of Dagster asset payload helpers.

- Split standalone sorted-registration summaries out of Dagster asset payload helpers.

- Split Dagster validation-report summaries out of standalone asset payload helpers.

- Split Dagster cluster-smoke preview rendering out of the workflow wrapper.

- Split sorting approval-manifest writing from rollback report generation.

- Split sorting review-action execution-report writing out of the workflow executor.

- Split sorting review-action report-file helpers out of the workflow executor.

- Split sorting review-action input normalization out of the workflow executor.

- Split sorting review-action request contracts out of the workflow executor.

- Split Dagster cluster-smoke review payloads out of the summary helper.

- Split sorting review-action Dagster config out of the asset wrapper.

- Split production Dagster stage context helpers out of asset declarations.

- Split ThingsBoard device-health metric selection out of dashboard rendering.

- Split soil-by-block ThingsBoard entry discovery out of widget datasource helpers.

- Split grouped ThingsBoard layout-position helpers out of group naming helpers.

- Split ThingsBoard device-health dashboard generation out of the GIS CLI wrapper.

- Split ThingsBoard grouped metric entry selection out of widget rendering helpers.

- Split ThingsBoard telemetry inventory helpers out of dashboard export helpers.

- Split ThingsBoard variable Markdown rendering out of summary collection helpers.

- Split shared GIS XLSX workbook readers out of the sensor inventory enrichment module.

- Centralized map-ingestion review-table cell helpers.

- Centralized map-ingestion optional stripped text helpers.

- Centralized map-ingestion prefix-tail helpers.

- Centralized map-ingestion stripped text helpers.

- Centralized map-ingestion report S3 URI helpers.

- Centralized map-ingestion report source metadata helpers.

- Centralized map-ingestion report source bucket helpers.

- Centralized map-ingestion sorted-copy file suffix helpers.

- Centralized map-ingestion report-set identity helpers.

- Centralized map-ingestion sorting-candidate review payload helpers.

- Centralized map-ingestion sorting-candidate readiness helpers.

- Deployed the sorter/map helper updates to the cluster and fixed the Dagster/CronJob GIS KMZ
  package wiring used by the shared spatial KML parser.

- Centralized sorter unknown GPS assignment payloads.

- Centralized map spatial review assignment payloads.

- Centralized map spatial multi-block review payloads.

- Centralized sorter nearest-block display payloads.

- Centralized sorter block-mix display ordering.

- Centralized sorter/map block-hit ordering.

- Centralized the sorter unknown-block label.

- Centralized sorter/map block-count ranking.

- Centralized sorter KML polygon loading through the map spatial parser.

- Centralized spatial record candidate assembly.

- Centralized spatial record asset ID suffixes.

- Centralized capture-path route ID construction.

- Centralized spatial-classifier capture geometry point extraction.

- Centralized spatial assignment candidate block eligibility.

- Centralized sorter/map GPS block-hit counting.

- Centralized map-ingestion valid GPS point normalization.

- Centralized sorter and map KML coordinate-ring extraction.

- Centralized ThingsBoard variable-summary global value aggregation.

- Centralized ThingsBoard variable-summary string-field collection.

- Centralized ThingsBoard variable-summary data-key collection.

- Centralized ThingsBoard variable-summary dashboard section rendering.

- Centralized ThingsBoard variable-summary Markdown list rendering.

- Centralized ThingsBoard variable-summary JSON object traversal.

## 2026-06-19

- Centralized sensor inventory unique fallback matches.

- Centralized sensor inventory row-name match candidates.

- Centralized sensor inventory record construction.

- Centralized sensor inventory device-description rules.

- Typed device-health metric definitions.

- Collapsed device-health metric widget rendering around a typed request object.

- Typed generated ThingsBoard device-health metric selections.

- Collapsed grouped ThingsBoard metric widget rendering around a typed request object.

- Centralized grouped ThingsBoard metric telemetry definitions.

- Centralized generated ThingsBoard dashboard export preparation.

- Centralized generated ThingsBoard timeseries widget config cloning.

- Centralized generated ThingsBoard widget-map replacement across dashboard generators.

- Centralized generated ThingsBoard chart-template extraction across dashboard generators.

- Promoted the shared ThingsBoard object-field validation helper for generated dashboard
  modules.

- Split generated ThingsBoard dashboard mutation helpers out of export reader helpers.

- Centralized generated ThingsBoard dashboard metadata setup.

- Collapsed grouped ThingsBoard metric dashboard render loops around one group-key helper.

- Centralized generated ThingsBoard layout-cell cloning and grid placement metadata.

- Centralized generated ThingsBoard default-state and main-layout extraction.

- Centralized generated ThingsBoard widget shell cloning and optional inline placement
  metadata.

- Centralized deterministic ThingsBoard widget ID generation for generated dashboards.

- Reused shared ThingsBoard telemetry inventory helpers in the device-health dashboard
  generator.

- Split ThingsBoard datasource generation helpers out of dashboard export extraction helpers.

- Centralized ThingsBoard datasource retargeting and data-key label prefixing helpers.

- Centralized ThingsBoard telemetry inventory lookup and timeseries-key extraction helpers.

- Centralized ThingsBoard widget-size payload extraction.

- Centralized grouped ThingsBoard layout-cell coordinate and default-position helpers.

- Simplified ThingsBoard existing widget-ID lookup for grouped soil dashboards.

- Centralized ThingsBoard dashboard widget-map and title lookup helpers.

- Centralized ThingsBoard dashboard generator widget-size default handling.

- Simplified and documented ThingsBoard dashboard template extraction helpers.

- Centralized generated ThingsBoard chart widget legend and y-axis settings.

- Reused the shared ThingsBoard dashboard generator IO helper for the device-health generator
  and restored its direct CLI bootstrap.

- Centralized ThingsBoard dashboard generator JSON input/output handling and restored direct
  CLI bootstrap for the soil and metric generator entrypoints.

- Centralized production Dagster report-path default construction.

- Replaced final production Dagster summary stage-output keyword bundles with a typed output
  container.

- Centralized final production Dagster stage summary extraction alongside report-path
  extraction.

- Centralized final production Dagster report-path metadata around the shared path-key table.

- Centralized production Dagster asset config merging and prior-stage path reads.

- Replaced per-stage production Dagster run-config blocks with the shared field-group table.

- Centralized production Dagster stage config field groups for schemas and run configs.

- Split operator-facing Dagster config schemas out of standalone asset declarations.

- Split production Dagster defaults out of the shared Dagster config module.

- Split standalone Dagster asset declarations out of the definitions entrypoint.

- Split the final Dagster production summary asset out of stage asset declarations.

- Split Dagster production pipeline sequence data out of operator guidance rendering.

- Split Dagster cluster-smoke result helpers out of production pipeline aggregation.

- Split production Dagster run-config construction out of shared review run configs.

- Split Dagster environment readers out of config default construction.

- Split map-ingestion CLI parser construction out of command dispatch.

- Split Dagster production stage config schemas out of asset declarations.

- Split sorting approval copy and rollback operation builders out of the manifest workflow.

- Split unsorted review-table row assembly out of artifact rendering.

- Split live catalog pgSTAC writes out of the generic SQL helper module.

- Split Dagster job and schedule wiring out of the definitions entrypoint.

- Split KML/KMZ boundary polygon loading out of spatial assignment logic.

- Split guarded S3 review-action execution helpers out of report orchestration.

- Split Kubernetes API capture helpers out of the Python failure-log upload entrypoint.

- Split MCP indexing result objects and builders out of the shared indexing runtime.

- Split Dagster production report payload builders and shared report writers out of shared
  asset payload helpers.

- Split Dagster production stage output metadata helpers out of the asset declarations.

- Split live catalog dataset upserts, geometry side tables, and review-queue writes out of the
  store adapter.

- Split unsorted-intake path grouping and set identity helpers out of set-record assembly.

- Split sorted-media set validation out of metadata report file-record construction.

- Split guarded S3 operation report envelope construction out of review-action execution.

- Split Insta360-specific unsorted-intake grouping and LRV sidecar annotation helpers out of
  generic set assembly.

- Centralized guarded S3 operation report selection and summary counting for review actions.

- Split map-ingestion report command handlers out of the CLI dispatcher and centralized
  repeated output handling.

- Split processed chunk upsert ownership out of the MCP indexing runtime and centralized
  result-only upserts across the typed indexers.

- Centralized indexing loop result persistence and status counting.

- Centralized live catalog boundary/sensor audited upsert handling.

- Centralized live catalog previous-record lookup by key columns.

- Centralized live catalog asset/product related-record audit handling.

- Split map-ingestion CLI report option construction out of the command dispatcher.

- Replaced the sorter set-processing keyword bundle with a typed orchestration request.

- Centralized failed and skipped indexing result construction in the shared MCP indexing
  runtime.

- Split unsorted-intake set metadata assembly out of the set-record builder.

- Centralized production Dagster run-config stage default selection.

- Centralized standalone Dagster file-report output metadata wrapping.

- Centralized production Dagster report-stage output and metadata wrapping.

- Centralized configured report writing across the map Dagster asset payload helpers.

- Centralized guarded review-action S3 command setup and source ETag preflight handling.

- Centralized Dagster run-config op-name and op-config access in the map-ingestion test support
  helper.

- Moved the current-pod owner lookup `kubectl` fake into the shared failure-log kubectl test
  support module.

- Centralized wrapped-command failure-log helper argv expectations across Python and shell
  wrapper tests.

- Split persisted failure-log `kubectl` fakes out of the fake S3 harness support module.

- Centralized persisted failure-log bundle content and reported-S3-URI assertions in the fake
  S3 test harness.

- Replaced the wide controller failure-log fake helper signature with a typed scenario config.

- Consolidated controller `kubectl` fakes for S3 failure-log persistence regression tests.

## 2026-06-18

- Split fake S3 failure-log persistence helpers out of the generic failure-logging command test
  support module.

- Removed leftover manual `PATH` wiring from the Kubernetes wrapper failure-logging tests.

- Added a usage example for `setup_shell_arg_logger_harness()` when staging `PATH`-discovered
  command doubles.

- Documented the failure-logging test harness ownership for fake command `PATH` setup.

- Consolidated repeated rclone wrapper fake-bin and `PATH` setup into the shell logger harness.

- Documented the composable failure-logging test harness environment used by wrapped-command
  SMTP alert doubles.

- Reused the generic logged-command harness for wrapped-command SMTP alert test doubles.

- Expanded the logged-command failure-logging test harness docstrings to document environment
  merging and recorded-argument behavior.

- Consolidated repeated logged-command helper setup across the failure-logging wrapper tests.

- Expanded Google-style docstrings for the Python-native Kubernetes failure-log capture helper.

- Consolidated repeated wrapped-command fake SMTP alert setup into the failure-logging test
  support helper.

- Documented the failure-logging regression test coverage and support-helper ownership in the
  test suite README.

- Split failure-log-specific test fakes and alert expectations out of the generic shell-script
  test support helper.

- Expanded shared shell-script test helper docstrings for command doubles, fake S3 paths, and
  wrapped-command alert expectations.

- Consolidated repeated wrapped-command failure-alert expectations across the Python, rclone,
  and shell wrapper regression tests.

- Documented the shared shell-script failure-log test harness, including fake S3 bundle
  assertions and the reusable job `kubectl` fake.

- Consolidated duplicated fake `kubectl` setup and single-bundle assertions for job failure-log
  tests into the shared shell-script test support helpers.

- Documented the split failure-logging wrapper families, Python-native upload helper, and
  shared object-prefix rules in the local failure-logging guides and helper docstrings.

- Resolved the Python failure-log wrapper target once per wrapped command and reused the shared
  wrapped-command reason helper across metadata, persistence, and SMTP alert paths.

- Centralized shell failure-log S3 object-prefix construction in the shared path helper so the
  AWS and rclone bundle writers use one slug/prefix implementation.

- Split Python-native failure-log S3 upload settings and SigV4 upload ownership into
  `failure_log_upload.py`, keeping the capture script below the simplify line-count threshold.

- Removed the unused generic shell failure-alert helper layer now that the wrappers only use
  the wrapped-command alert path.

- Moved the shell wrappers' standard wrapped-command failure reason and alert shape into the
  shared failure-logging helper.

- Consolidated repeated failure-wrapper Python argv loggers into the shared shell-script test
  support helper.

- Consolidated shell SMTP failure-alert invocation into the shared failure-logging path helper
  and regenerated the Kubernetes failure-logging ConfigMap manifest.

- Documented the `tmp/` scratch promotion policy, clarified the root README pointer, and
  cleared ignored one-off artifacts from the scratch workspace.

- Investigated the `shared-failure-alert-validation` email alert and confirmed it came from the
  intentional temporary shared-wrapper SMTP validation Job, with no lingering validation Job,
  matching Pod, or current failed Job count left in `ihv-cenic`.

- Moved scheduled-job SMTP alerts into the shared Kubernetes failure-logging wrappers, mounted
  the optional Gmail alert Secret into every live CronJob, regenerated/applied the failure
  logging ConfigMap, and validated delivery with a temporary shared-wrapper failure Job.

- Wired `jhub-hub-restart` failure emails to the live Gmail-backed `jhub-hub-restart-email`
  Secret, applied the CronJob recipient-list change, refreshed the Secret after replacing the
  Gmail app password, and validated delivery with a temporary in-cluster SMTP Job.

## 2026-06-17

- Created CHANGELOG.md.bak and moved all previous changelog entries into it. CHANGELOG.md will
  continue as the primary source for tracking changes, while the backup file preserves
  historical context.

- [ ] deleted splat/CHANGELOG.md and moved contents to CHANGELOG.md.bak; there should only be
      the single project-level CHANGELOG.md moving forward for all components and subfolders,
      to avoid fragmentation and ensure a single source of truth for change history.

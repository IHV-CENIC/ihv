# IHV - TODO Tasklist

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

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
  independently powered and connected gateway with overlapping RF coverage. This is the only
  immediate way to survive a failure of the sole gateway without replacing every unsupported
  endpoint.

- Add a durable raw-uplink archive. Retain original ChirpStack timestamps, DevEUI, frame
  counter, FPort, raw payload, and receive metadata. This prevents another situation where only
  sink-arrival timestamps survive and canonical backfill becomes impossible.

- shade - quantify sunlight dappling in rgb imagery
  - look for 'leaf turn' - leaves turn away from sun when soil moisture too low; lighter side
    of leaf = less green

- investigate potential for using the solar radation measurements from atmos to adjust the
  temperature readings from the other sensors that are in direct sunlight part of the day
  (mainly the em500s)

<!-- working-on: configure chirpstack/mqtt to also output to sage node -->

- [/] Configure ChirpStack/MQTT to also output to Sage node H02A.
  - Direct H02A-to-broker connectivity and a live application uplink are verified. The Sage
    edge app, payload contract, persistent QoS-1 subscriber, job manifest, and tests are in
    `sage/ihv_chirpstack_forwarder/`; no ChirpStack, codec, or broker mutation is required.
  - Remaining external step: publish version 0.1.0 through a dedicated Sage ECR repository, run
    and stop the separate-client dry-run canary on H02A, schedule the production job, and
    verify decoded records with LoRa identity through the Sage Data API and Latest Records.

## Pending Tasks

- [x] Route sixteen Dagster runtime-config merges through the shared configuration owner;
      preserve defaults-first, op-config-second, explicit-final-override precedence, immutable
      source mappings, asset names, schemas, reports, metadata, fan-out behavior, commands, and
      runtime packaging while retiring the production-only config facade and repeated inline
      dictionary assembly.

- [x] Route the four direct-ODM submitted-state observers through one typed stage-aware
      Kubernetes owner; preserve persisted and deterministic fallback names, namespace
      fallback, normalized Job states, failure and retry reasons, dry-run submission gates,
      durable transitions, and runtime packaging while retiring repeated execution-field
      assembly from ordinary and publication state handlers.

- [x] Route the static boundary and sensor GeoJSON exporters directly through the repository
      JSON writer's compact mode; preserve exact parent creation, UTF-8 JSON bytes, key order,
      trailing newline, commands, generated map assets, failure-logging packaging, and
      FeatureCollection extent behavior while retiring the frontend-only persistence wrapper.

- [x] Route GIS and map block-label consumers directly through the placeholder-aware text
      owner; preserve surrounding and internal whitespace collapse, blank and dash placeholder
      handling, boundary-name filtering, device-block payloads, sensor records, drone schedule
      inputs, commands, and runtime packaging while retiring the redundant `normalize_block`
      alias and its pinned wrapper test surface.

- [x] Move the remaining generic map scalar adapters into the repository text and numeric
      owners; route all 28 production importers directly through them while preserving
      false-like report text, lowercase ASCII identifiers, Markdown escaping, loose
      non-negative and positive integer coercion, guarded one-decimal percentages, stable IDs,
      reports, and runtime packaging, then retire the empty map helper module and its
      module-specific test surface.

- [x] Move tolerant mapping-shape normalization from the map-ingestion value module into the
      repository JSON owner; route ingestion reports, Dagster previews, sensor-event
      projection, reviewed split materialization, capture-evidence grouping, and local-archive
      Compose checks directly through it while preserving original `Mapping` identity, empty
      malformed-value fallbacks, nested traversal, report text, event identities, split plans,
      runtime packaging, generated failure-logging assets, and service diagnostics and retiring
      the misplaced map export and repeated inline guards.
- [x] Move generic optional string conversion, optional stripped text, strict nonempty-string
      normalization, and ordered stripped-text deduplication from the map-ingestion value
      module into the repository text-value owner; route catalog query, S3 inventory, spatial
      classification, metadata validation, review/publish selection, and upload-watcher
      snapshot/cursor consumers directly through it while preserving exact `None`, false-like,
      non-string, whitespace, first-occurrence, report, cursor, and isolated-image behavior and
      retiring the misplaced map exports.
- [x] Move invalid-as-zero integer coercion into the repository numeric-value owner and route
      altitude-summary counts, I360 embedded-metadata counts, sorter GPS-assignment refresh,
      and map positive-count normalization directly through it; preserve exact JSON scalar
      integer coercion, booleans, truncated floats, missing/blank/invalid fallbacks, positive
      count clamping, report and refresh decisions, and isolated runtime packaging while
      retiring redundant local integer helpers.

- [x] Move value-preserving finite-number validation into the repository numeric-value owner
      and route PurpleAir local/API telemetry, Weather.gov measurements, and ChirpStack archive
      replay through it; preserve exact numeric-type retention, boolean/string/non-finite
      rejection, bounds, zero coordinates, best-receiver selection, frequency handling,
      commands, and isolated deployment packaging while retiring PurpleAir and archive-local
      generic normalizers.

- [x] Move whitespace-collapsing text normalization into the repository text-value owner and
      route GIS inventory, KMZ, dashboard attribute, and map sensor/reference consumers
      directly through it; preserve exact missing-value, string-coercion, surrounding-trim,
      internal whitespace, placeholder, EUI, fix-label, command, report, and isolated-image
      behavior while retiring the misplaced GIS-generic normalization surface.

- [x] Move raw boolean, integer, float, comma-separated, positive-integer, and integer-list
      parsing into the repository environment-value owner and route MCP embedding, server, and
      Qdrant configuration directly through it; preserve exact missing, blank, invalid-token,
      float-truncation, truthy/falsy, digit-filtering, defaults, runtime image and generated
      failure-logging dependencies, and public configuration behavior while retiring the
      MCP-local parser module and keeping the maintainability audit deletion-aware.

- [x] Move zero-as-unbounded positive-limit normalization into the repository numeric-value
      owner and route MCP indexer limits plus all three Dagster set-limit paths through it;
      preserve exact integer coercion, non-positive handling, parser/config schemas, runtime
      image dependencies, commands, and report behavior while retiring two local helpers and
      one inline registration branch.

- [x] Move singular/plural count-label formatting into the repository summary-value owner and
      route sorter range lines plus map review-table summaries through it; preserve exact count
      coercion, comma grouping, unit wording, range destinations, Markdown output, public
      commands, and report schemas while retiring two map-local formatters and the sorter's
      inline plural branch.

- [x] Route the sensor/block KMZ pruner directly through the shared KML polygon and placemark
      query owners and inline its one-use remaining-content check; preserve exact sensor/block
      retention, excluded-folder counts, recursive empty-container pruning, style/resource
      cleanup, summaries, CLI messages, paths, and archive output while retiring three local
      forwarding helpers.

- [x] Replace the two CVAT semantic seed creators' repeated exact-name lookup, lazy source
      materialization, dry-run/create branch, and verified submission lifecycle with one typed
      shared client owner; preserve exact source-specific validation and discovery, early
      existing-task exits, dry-run JSON, terminal messages, share/remote commands, image order,
      environment, and post-create listing verification.

- [x] Replace the separate sorter timestamp-gap and GPS-distance candidate scans and payload
      serializers with one typed strongest-pair evidence owner; invoke it independently for
      both evidence kinds while preserving exact before/after/value fields, distinct winning
      pairs, first-largest tie selection, one-decimal rounding, absent/unreadable evidence,
      zero-width spans, and metre-distance policy.

- [x] Route streaming InfluxDB Flux queries through the canonical dashboard HTTP request
      executor; preserve exact token-authenticated JSON dialect, organization URL encoding,
      request timeouts, unannotated CSV streaming and row order, HTTP/network error behavior,
      and isolated sensor-ingestion packaging while retiring the query-local `Request` and
      `urlopen` flow.

- [x] Replace the duplicate GDD tenant widget-type payload builders with one typed shared
      descriptor serializer; route year-selector and multi-year definitions and provisioners
      through it while preserving exact FQNs, names, descriptions, descriptor types, sizes,
      assets, schemas, default-config encoding, tags, command output, and dashboard instances.

- [x] Replace the separate skipped and failed MCP indexing-result builders with one typed
      unprocessed-disposition owner; migrate code, image, paper, video, and runtime callers
      directly while preserving exact statuses, document IDs, zero chunk counts, errors, extra
      state fields, and persisted progress behavior.

- [x] Replace the separate Field Capture session and event ownership predicates with one typed
      record-kind authorization owner; migrate capture, media, and Scout-route callers directly
      while preserving exact tables, identifier columns, SQL parameters, transaction scope,
      not-found identifiers, and private-owner behavior.

- [x] Route the direct model shims and aggregate serverless gateway through one canonical CVAT
      API registrar; migrate direct and gateway providers and image contexts while preserving
      exact version payloads, discovery refresh, function lookup, target-header precedence,
      validation and availability statuses, failure logging, health responses, independent
      model backends, and upstream routing.

- [x] Share one canonical dashboard HTTP transport across environmental GET sources,
      authenticated InfluxDB mutations, and ChirpStack archive sink delivery; migrate direct
      consumers and deployment bundles while preserving exact methods, headers, timeouts,
      payload bytes, HTTP-error response bodies, caller-owned status policy, configuration
      validation, and runtime paths, and retire the duplicate response records and request
      execution flows.
- [x] Replace the duplicate Field Capture and sensor-ingestion PostgreSQL settings records and
      five-field environment decoders with one canonical map owner, migrate direct consumers,
      and preserve exact service prefixes, default port, configuration exception types,
      connection identity, timeout policy, reconnect behavior, and schema initialization.

- [ ] Establish a clean repository Mypy baseline: add or route optional pandas, InfluxDB
      client, and Matplotlib typing support for the dashboard analytics modules, and resolve
      the redundant decoded-container casts in `scripts/json_helpers.py` without blanket
      ignores.

- [x] Reuse one typed existing-dashboard layout-source projection across the soil-block and
      grouped metric ThingsBoard generators, preserving exact widget, title, layout-cell, and
      preferred-size data; generator-specific defaults; existing grid settings; render order;
      stable IDs; positions; and generated payloads while retiring family-specific projections.

- [x] Route all five ElementTree KMZ commands through one canonical CLI lifecycle, preserving
      exact common and command-specific options, defaults, input-derived output, operation
      arguments, expected-error streams and statuses, and ordered terminal messages while
      retiring manual parser/execution composition.

- [x] Route the two layout-preserving GIS dashboard generators through the canonical generated
      dashboard CLI lifecycle with a typed local-policy extension, preserving exact options,
      defaults, dynamic output selection, optional existing-layout reads, JSON validation and
      formatting, output-parent creation, builder inputs, and zero exit status.

- [x] Reuse one canonical Dagster report-stage metadata projection across production,
      standalone, sorted-parallel, and unsorted-parallel materializations; route both parallel
      metadata paths and the compact unsorted result through the canonical stage payload while
      preserving exact paths, detached summaries, previews, specialized metadata, full report
      outputs, and export boundaries.

- [x] Route the file-backed report reader and three specialized sorted report assets through
      the canonical Dagster stage-output payload owner, reuse the projected summary for
      production metadata, and preserve exact output paths, detached summary dictionaries,
      metadata, previews, and Dagster schemas.

- [x] Reuse the canonical malformed-mapping guard across the five Dagster preview renderers,
      preserving valid report output, empty-value fallbacks, count formatting, source URI
      rendering, production guidance, and cluster-smoke summaries while retiring repeated
      read-only `dict(value or {})` adapters.

- [x] Replace the duplicate Weather.gov and sorter Haversine implementations with one typed
      unit-selected geographic-distance owner, migrate nearest-station, nearest-block, seam,
      footprint, and deployed collector callers directly, and preserve the exact kilometre and
      metre radii, coordinate ordering, and downstream ranking results.

- [x] Replace repeated direct-ODM Job creation plus name/namespace persistence with one typed
      stage-selected submission owner, migrate ordinary execution, publication, and retry
      callers directly, and preserve exact Kubernetes conflict handling, durable states, retry
      policy, and audit history.

- [x] Consolidate the repeated base-50-F daily increment and cumulative-total calculation on
      the canonical GDD daily contract, migrate hybrid, block, and NOAA KSTS builders directly,
      and preserve exact unrounded accumulation plus caller-owned telemetry rounding and gap
      behavior.

- [x] Replace the separate failure-capture and alert-state Kubernetes transports with one
      shared service-account API client, preserving endpoint discovery, TLS, request encoding,
      timeout, and owner-specific errors.

- [x] Share parser creation and required report-input registration across eight map-ingestion
      commands, preserving option names, command-specific argument order, output requirements,
      dispatch, and result behavior.

- [x] Replace the direct-child and recursive KML named-element removers plus the single-use
      block-label deletion wrapper with one typed scope-selected mutation owner, preserving
      exact tag/name matching, traversal pruning, removal counts, and regenerated-label
      behavior.

- [x] Replace the separate Apogee and EM500 retained-uplink selectors with one typed ChirpStack
      owner, preserving exact device requests, timeout handling, timestamp ordering, assignment
      filtering, and missing-evidence diagnostics.

- [x] Replace the separate Job and controller Python failure-bundle traversals and the long
      controller argument bundle with one typed workload-kind owner, migrate the persistence
      coordinator directly, and preserve exact Kubernetes API paths, selectors, artifacts,
      dependent-resource lists, pod logs, CLI arguments, and generated ConfigMap packaging.

- [x] Replace the separate sorted and unsorted single-block source-group identity builders with
      one typed projection-selected owner, migrate both report flows directly, and preserve
      exact set names, report paths, group IDs, lineage fields, and grouped-for labels.

- [x] Replace the duplicate SAM3 and YOLO26 dashboard-version environment adapters with one
      typed shared CVAT version owner, preserving exact environment names, defaults, payload
      fields, and independently deployed model behavior.

- [x] Replace 14 static text-subprocess callbacks across embedded-GPS, extractor, and S3
      correction tests with the shared typed recording command double, preserving exact
      arguments, keyword options, return codes, stdout, and stderr while retaining dynamic
      multi-result and exception scenarios locally.

- [x] Replace repeated static text-subprocess callbacks across ExifTool, subprocess-helper, and
      Python failure-wrapper tests with one typed recording command double, preserving exact
      arguments, keyword options, return codes, stdout, and stderr.

- [x] Replace the near-identical live asset/product transaction functions and their generic
      write-request bundle with one kind-selected related-record write policy, preserving exact
      PostGIS SQL, parameters, previous-state lookup, audit identity, URIs, and transaction
      scope.

- [x] Replace the separate live boundary/sensor upsert functions and their long generic
      dispatch bundle with one typed spatial-record owner, migrate `LiveCatalogStore` callers
      directly, and preserve exact PostGIS SQL, parameters, audit actions, URIs, transaction
      semantics, and boundary-taxonomy reconciliation.

- [x] Replace the separate normalizer/sanitizer script loaders and synchronizer test wrappers
      with one typed checked-in ThingsBoard rule-chain script owner and direct command
      dispatch, preserving exact filenames, test payloads, metadata, input validation, and
      graph behavior.

- [x] Replace the sorted/unsorted Dagster step-pod settings wrappers and duplicated
      environment-family constants with one typed media-step selector, migrate both run-config
      callers directly, and preserve exact environment names, defaults, concurrency,
      retry/deadline, and node-exclusion behavior.

- [x] Replace separate soil/CO2 KSTS fallback builders and coupled offset/source constants with
      one typed fallback specification and builder, migrate plan/report consumers directly, and
      preserve exact +0 C/+4 C offsets, finite filtering, provenance labels, and report fields.

- [x] Share one typed related-record specification across catalog protocols and the local JSON
      and live PostGIS query/write owners, migrate callers to direct kind selection, and
      preserve exact paths, SQL, identifiers, audit actions, and STAC asset/product
      projections.

- [x] Replace five directional set-level GPS summary/point/altitude functions with one typed
      source-selection owner, reuse each source projection across analysis and report assembly,
      and preserve exact sidecar-first altitude, point ordering, and serialized report fields.

- [x] Replace five sensor-specific notebook spec factories with one typed sensor-kind owner,
      migrate the deterministic generator and checked-in notebooks directly, and preserve exact
      device names, measurement/label order, titles, ATMOS decoding, and default SE0X identity.

- [x] Replace four slope/block air/soil GDD materializer methods with one typed curve-kind
      owner, migrate the planner directly, and preserve exact telemetry key families,
      per-device timestamp merging, series identities, ordering, and report contracts.

- [x] Replace separate direct-ODM download/upload name and Job APIs with one
      stage-parameterized transfer owner, migrate lifecycle and retry callers directly, and
      preserve exact names, labels, resources, containers, PVCs, and durable states.

- [x] Share ordinary, selected-device, and forced full-history Influx read-window selection
      across fleet frame-time and payload-presence reconciliation while preserving their
      separate merge and identity result contracts.

- [x] Share one ElementTree parse and malformed-document boundary across direct KML files and
      KMZ members, remove the duplicate private parsers, and preserve typed boundary taxonomy,
      fallback naming, and empty-result behavior.

- [x] Replace separate I360 download/publish name and Job builders with one stage-parameterized
      transfer owner, migrate the manifest and tests directly, preserve exact names, labels,
      containers, validation, PVC/node policy, and remove the old public surfaces.

- [x] Promote strict decoded JSON object/list validation to `scripts.json_helpers`, migrate
      ThingsBoard transport and template consumers, InfluxDB API responses, and PurpleAir
      source/history readers directly, retire the template-local validators, and preserve exact
      domain diagnostics while regenerating every embedded ConfigMap copy.

- [x] Extend `scripts.json_helpers.required_json_text` with caller-owned diagnostics, migrate
      Influx token rotation, PurpleAir source validation, and ThingsBoard dashboard payloads
      directly, retire their private/inlined copies, and retain the PurpleAir ConfigMap's
      shared-helper dependency.

- [x] Reuse repository finite-float normalization and promote exact-integer normalization to
      `scripts.numeric_values`, migrate sensor history and fleet-backfill packet/serialization
      paths directly, preserve their conversion and diagnostic policy, and stage the shared
      owner in the isolated sensor image.

- [x] Promote streaming file SHA-256 hashing to `scripts.file_hashes`, migrate I360 source
      attachments and YOLO26 checkpoint provenance/runtime validation directly, retire the
      YOLO-specific digest owner, and stage the shared helper in every isolated image/build
      context.

- [x] Share one filtered rclone source-download lifecycle across direct ODM and I360 transfer
      stages while retaining each pipeline's include rules, required-file guard, resources,
      paths, and selected-source behavior.

- [x] Centralize intentional alert-delivery failure/recovery pair orchestration in the shared
      sender, migrate the local watchdog, external monitor, and Prometheus bridge validation
      paths, preserve their identities, reasons, details, and CLI flags, and ensure the
      isolated validation path restores the caller environment.

- [x] Finish explicit-offset current UTC ownership in `scripts.time_helpers`, migrate the
      remaining map approval, PurpleAir, ChirpStack watchdog, failure-alert, macOS lock, and
      YOLO provenance renderers, preserve automatic and whole-second `+00:00` contracts, and
      keep installed/generated runtime assets aligned with their source owners.

- [x] Promote explicit-offset current UTC rendering to `scripts.time_helpers`, migrate MCP
      index-state timestamps and sorter cache, reuse, heartbeat, and report timestamps, and
      retire the MCP private clock while preserving persisted `+00:00` values.

- [x] Centralize the default low-resource rclone container profile across I360 publication,
      direct-ODM workspace upload, and full-resolution COG publication while retaining each
      stage's scripts, mounts, bootstrap choice, and rendered resource contract.

- [x] Centralize approved sorting-candidate selection in the direct candidate owner, migrate
      approval summaries, forward-copy requests, rollback plans, and local alignment, and
      remove private or rollback-owned filters while preserving manifest order and policy.

- [x] Reuse canonical artifact/stdout JSON emission across sensor backfill, report merge, and
      InfluxDB token rotation while removing unreachable stringification fallback and
      preserving progress output, path policy, and handled failures.

- [x] Reuse repository JSON emission across PurpleAir operational commands, retire the
      historical report facade, and preserve insertion order, atomic evidence, error handling,
      and collector packaging.

- [x] Reuse the repository JSON report emitter across ThingsBoard backfill, provisioning, and
      Weather.gov commands while retaining insertion-order output, parent-path policy,
      intermediate failure evidence, and isolated collector packaging.

- [x] Promote sorted string-count summaries from map ingestion to `scripts.summary_values`,
      migrate map and dashboard report consumers directly, retire the map-specific owner and
      fleet-count facade, and retain string coercion, lexical ordering, report fields, and
      isolated Dagster packaging.

- [x] Replace the local-operation-lock exec test's wall-clock holder with an explicit release
      sentinel so full-suite scheduling delays cannot let the holder exit before contention is
      verified.

- [x] Promote sorted unique non-empty string normalization to `scripts.text_values`, migrate
      ThingsBoard variable aggregation and UgCS route-summary cells directly, and retire the
      dashboard-local primitive while preserving traversal and CSV-rendering policy.

- [x] Route the layout-preserving soil, matric, and CO2 dashboard generators through the shared
      generated-dashboard JSON load/build/write owner while retaining their metric,
      layout-fallback, output-path, and parent-creation policy.

- [x] Centralize sorted-media Markdown cell escaping in the map-ingestion value owner, migrate
      set-relation and tag-mismatch reports directly, and retire both private encoders while
      preserving their single-line and false-like-value policy.

- [x] Promote lowercase ASCII alphanumeric-key normalization to `scripts.text_values`, migrate
      GPS headers, altitude tags and labels, and capture-source aliases directly, and retire
      the private copies while preserving field, classification, and fallback policy.

- [x] Reuse strict aware-RFC3339 parsing for PurpleAir source timestamps and the local-archive
      QoS cutoff while retaining source normalization, operator diagnostics, and ConfigMap
      staging.

- [x] Reuse the canonical JSON report emitter for local-archive install and cutover while
      retaining dry-run output, mutation policy, optional artifacts, and deploy-time imports.

- [x] Promote filesystem-mtime UTC rendering to `scripts.time_helpers`, migrate MCP indexing
      and sorter inventory directly, and preserve persisted `+00:00` output plus MCP image
      staging.

- [x] Reuse repository aware-RFC3339 parsing and rendering across the Weather.gov CLI,
      observation filtering, and telemetry timestamps while preserving source bounds,
      malformed-row skipping, CLI diagnostics, and ConfigMap staging.

- [x] Promote optional stripped-text normalization to `scripts.text_values`, migrate map
      ingestion and UgCS consumers directly, and remove both former owners while preserving
      report, CSV, and packaging policy.

- [x] Reuse canonical report filename projection across sorted combination and duplicate
      lineage reconciliation while retaining marker and inventory policy.

- [x] Reuse one ElementTree local-tag normalizer across GIS reference parsing and GPX sidecars
      while removing map/sorter copies and retaining KML/GPX parsing policy.

- [x] Reuse repository finite-float normalization in GPS coordinates, altitude samples, and the
      GDD numerical core while preserving geographic bounds, tagged-altitude parsing, and
      fallback-series policy.

- [x] Promote finite-float normalization from the dashboard package to `scripts`, reuse it for
      UgCS route values, and retain source-specific bounds plus the Weather.gov staged import
      layout.

- [x] Reuse one bucket-scoped InfluxDB permission matcher across operator-read and PurpleAir
      write authorization policy while retaining exact-scope versus required-permission
      semantics and diagnostics.

- [x] Reuse the repository Unix-millisecond timestamp renderer across Influx fleet
      queries/reports and UgCS summary cells while removing the fleet-local facade and
      preserving precision contracts.

- [x] Retire the map-specific environment facade by moving generic environment parsing to
      `scripts.environment`, relocating the sorted-catalog default to its domain owner, and
      updating every direct consumer and isolated image without compatibility re-exports.

- [x] Split reusable S3 lock-store adapters from queue/lease policy while updating direct
      consumers and isolated runtime packaging without compatibility re-exports.

- [x] Reuse one labeled decoder-sample execution path across Milesight profile validators while
      retaining device-specific expected outputs, errors, identity, and sync policy.

- [x] Reuse one candidate-list adapter across boto3 and AWS CLI S3 operation-lock stores while
      retaining backend pagination, command execution, version reads, and diagnostics.

- [x] Reuse one whole-item ThingsBoard entity-ID normalizer across device and dashboard
      consumers while removing domain pass-through wrappers.

- [x] Reuse the repository AWS CLI command transport for queued S3 operation locks while
      retaining token/version handling, operation-specific diagnostics, and lease policy.

- [x] Reuse one ASCII identifier-slug owner across map dataset, boundary, sensor, set, and
      Kubernetes identities while retaining caller-specific fallback and length policy.

- [x] Reuse one parsed indexer run-settings mapping across code, image, paper, and video CLIs
      while retaining artifact-specific controls.

- [x] Reuse one kubectl Job get/create command transport across generic and direct-ODM retry
      CLIs while retaining their distinct failure semantics.

- [x] Reuse the sender-owned temporary JSON diagnostic lifecycle for firing Prometheus alert
      records while retaining bridge state, outage, recovery, and delivery policy.

- [x] Reuse the generated-dashboard CLI lifecycle for the device-health generator while
      retaining device-health payload policy.

- [x] Reuse the shared temporary JSON alert-detail lifecycle for the ChirpStack archive
      dead-man while retaining its heartbeat and transition policy.

- [x] Reuse one JSON-round-trip object clone across ChirpStack resume/comparison workflows and
      map review actions while retaining caller-specific status, retry, matching, and mutation
      policy.

- [x] Reuse one model-output-to-NumPy conversion across SAM3 and YOLO26 while retaining
      backend-specific score, class, shape, component, and annotation policy.

- [x] Reuse the generated ThingsBoard dashboard command lifecycle for block GDD JSON inputs and
      output while retaining its source-resolution, default-path, parent-directory, and
      process-exit policy.

- [x] Reuse one accepted CVAT seed-image creation and post-create verification path across M3M
      and I360 creators while retaining source-specific discovery, dry-run, and reporting
      policy.

- [x] Reuse one longitude/latitude bounds primitive across KMZ labels, sorter assignment, live
      boundaries, capture geometry, and public COG metadata while retaining caller-specific
      serialization and invalid-input policy.

- [x] Reuse one locked reconnectable PostgreSQL lifecycle across Field Capture and
      sensor-ingestion repositories while retaining service-specific connection and transaction
      policy.

- [x] Reuse one ordered Docker Compose command builder across local-archive installation and
      watchdog checks while retaining runner and file-selection policy.

- [x] Reuse one authenticated ChirpStack RPC invocation path across resource, integration,
      profile, and EM300 audit clients while retaining request and response policy.

- [x] Reuse map-ingestion optional stripped-text normalization for spatial capture contexts
      while retaining capture-boundary policy.

- [x] Reuse one ThingsBoard list-response transport across device attributes and telemetry-key
      discovery while retaining endpoint diagnostics and item filtering.

- [x] Reuse map-ingestion non-negative integer normalization for direct-ODM source inventory
      facts while retaining resource-tier policy.

- [x] Reuse one ThingsBoard object-response transport across authenticated domain clients while
      retaining endpoint-specific diagnostics.

- [x] Reuse one strict non-negative PurpleAir integer validator across cloud-source validation,
      canonical API records, and Influx serialization while retaining boundary-specific
      diagnostics.

- [x] Reuse one concurrent ChirpStack target collector across reliability rollout, status
      probing, and local-history verification/resumption while retaining workflow-specific
      result policy.

- [x] Reuse one ordered stripped-text deduplication owner across review reasons and dataset
      publish selection while retaining their independent workflow policy.

- [x] Reuse one ChirpStack tenant-device traversal across profile management and fleet backfill
      discovery while retaining caller-specific validation, sorting, and reporting policy.

- [x] Reuse one ChirpStack device-profile resource owner while retaining profile-management and
      EM300 audit policies.

- [x] Reuse one ChirpStack application-integration list owner while retaining inventory and
      EM300 audit presentation policy.

- [x] Reuse one public ChirpStack tenant-resource read across history, profile, and EM300 audit
      projections.

- [x] Reuse one ChirpStack complete-device read owner while retaining inventory target
      validation and EM300 token-collision policy.

- [x] Reuse one per-application ChirpStack device-list owner while retaining inventory,
      profile-assignment, and EM300 audit policies.

- [x] Reuse one tenant-scoped ChirpStack application-list owner while retaining device,
      integration, and EM300 audit policies.

- [x] Reuse one ChirpStack tenant-fetch lifecycle while retaining history-probe name output and
      profile-sync identity output.

- [x] Reuse one ChirpStack device-queue count owner while retaining recovery and
      profile-management callers.

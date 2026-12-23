# Shared Python helpers

These modules hold primitives used by multiple subsystems. Keep domain policy with each caller.

## `common.config.environment`

It parses shared raw boolean, integer, float, comma-separated, positive-integer, and
integer-list values. It also parses environment-selected bounded integers, normalized or exact
required text, and positive numbers. Exact-value consumers share missing-value validation
without changing secret, DSN, hash, or username bytes. Bounded readers preserve caller-specific
exception types. List consumers share trimming, empty-item removal, default selection, and
optional stable de-duplication.

Positive numeric readers retain strict conversion and bounds by default. Explicit
blank-as-missing and invalid-as-default policies preserve the operational callers that
deliberately restore safe maintained defaults. MCP configuration and map runtimes import this
repository owner directly. Their isolated images stage the dependency under the same package
path.

## `common.io.file_hashes`

It streams file SHA-256 calculation for I360 source-attachment identity and YOLO26 checkpoint
provenance/runtime validation. Both domains import the same lowercase hexadecimal digest owner.
The semantic launcher uses the same owner for prepared media and candidate arrays. The Dagster,
I360 MediaSDK, YOLO26 shim, and semantic launcher image paths stage that dependency directly.
Sensor CSV caches and new analysis notebook cells import this owner directly. The sensor
notebook image stages the same file. Saved user notebooks retain the public
`analysis.sha256_file` entrypoint through a direct import in the analysis module. Stage
`common/config/__init__.py` and `common/io/file_hashes.py` with analysis helpers in persistent
overlays.

## `common.io.private_files`

It writes and checks the files that hold credentials in clear text. `write_private_text` writes
a temporary file that `mkstemp` creates with mode 0600 and renames it over the target, so the
file is owner-only from its first byte and a reader never sees a partial file.
`require_owner_only` refuses a file that the group or other users can open. The InfluxDB
credentials writer, the PurpleAir collector environment, and the ChirpStack local archive
environment use it. The local archive image and the Mac archive bundle stage this module.

## `common.values.geographic_distance`

It calculates unit-selected WGS84 Haversine distances. Consumers are Weather.gov station
ranking, sorter nearest-block and seam analysis, and map footprint segmentation. It preserves
the established mean-Earth kilometre and sorter metre radius conventions. Every caller supplies
latitude before longitude explicitly. The `ihv-environmental-collectors` image stages this
dependency directly for the Weather.gov collector.

## `common.values.numeric_values`

It preserves native non-boolean finite integers/floats without coercion. It normalizes finite
floats with optional inclusive bounds and finite exact integers. It owns invalid-as-default and
loose non-negative built-in integer coercion. It clamps non-positive integer counts to zero and
calculates guarded one-decimal percentages. It handles positive integer limits where zero or
negatives mean unbounded.

Many consumers share these mechanics. They include PurpleAir, Weather.gov, ChirpStack replay,
fleet recovery, UgCS routes, and sorter/map GPS coordinates. They also include persisted
assignment versions, map altitude and I360 counts, sensor-history reconstruction, and
direct-ODM inventory. Split and spatial reports, MCP indexers, and Dagster set limits share
them too. Each consumer retains source conversion, physical bounds, resource tiers,
parser/config schemas, report shapes, and diagnostics.

Several images stage this direct dependency under the same package path. They are the
`ihv-environmental-collectors` image for PurpleAir and Weather.gov, plus the local-archive,
MCP, Dagster, sorter, and sensor-ingestion images.

## `common.values.summary_values`

It counts values after exact string coercion, returns lexical key order, and formats
caller-selected singular/plural count labels. Map-ingestion reports, fleet-backfill measurement
summaries, GDD source evidence, and KSTS field coverage share the count owner. Sorter range
lines and map review-table summaries also share unit selection while retaining their distinct
number-grouping and report schemas. The Dagster image stages this direct dependency under the
same package path.

## `common.values.text_values`

It collapses surrounding and internal whitespace for GIS inventory, KMZ, dashboard attribute,
and map sensor/reference values. It converts present optional values with or without stripping.
It rejects non-string optional provider text. It also deduplicates stripped text in first-seen
order for map review/publish selection.

It owns lowercase ASCII alphanumeric matching keys, false-like report text, and lowercase
hyphenated identifier slugs. It owns false-like-aware Markdown report-cell escaping and sorted
unique non-empty strings. Many callers share those primitives:

- GPS CSV headers
- map altitude tags and sidecar labels
- capture-source aliases, dataset IDs, and lineage
- mismatch artifacts
- ThingsBoard variable aggregation
- UgCS summary cells

Catalog queries, S3 inventory, spatial and metadata adapters, and upload-watcher
snapshot/cursor owners import the applicable primitive directly. Domain owners retain
placeholder, EUI, fix-label, stable-ID length, source-classification, fallback, traversal,
joining, and report policy. Dagster and sorter images stage this direct dependency under the
same package path.

## `common.io.json_helpers`

It owns canonical decoded JSON validation, tolerant non-copying mapping adaptation,
object-shaped cloning/readers, and writers for reusable Python workflows.

Its finite identity encoder supplies sorted, compact UTF-8 bytes for survey plans, capture
partitions, metadata retries and direct-ODM selections. It preserves standard ASCII escaping
and numeric formatting. Hashes and domain object shapes stay with each caller. Permissive JSON
and human-readable artifact formatting keep their separate contracts.

The failure runtime image includes this module. Verify the packaged files after a source
change:

```bash
.venv/bin/python -m pytest -W error tests/k8s/alerting/test_send_failure_alert_packaging.py
```

Its strict object/list validator centralizes container shape checks for ThingsBoard transport
and templates, InfluxDB responses, and PurpleAir source/history readers. Its tolerant mapping
adapter centralizes empty malformed-value fallback for five consumers. Those are map reports
and previews, sensor-event projection, reviewed split planning, capture grouping, and
local-archive Compose state. Its decoded-text validator centralizes string typing and trimming
for Influx token rotation, PurpleAir source fields, and ThingsBoard dashboard titles. Callers
retain their exact domain diagnostics.

ChirpStack resume/comparison and map review-action workflows use its JSON-round-trip clone
before caller-owned mutation. Map and sensor ingestion plus dashboard, GIS, sorter, and storage
report/source readers use its object validator directly. They do not decode files
independently. Standalone mounted scripts and custom lock/atomic-state formats retain their
colocated readers.

Canonically formatted artifact writers use its newline-terminated serializer. Those writers
cover GIS, dashboard, map, sorter, failure-bundle, storage, and YOLO artifacts. The serializer
uses two-space indentation by default, plus explicit compact JSON, readable Unicode, and
stable-key options. The static map GeoJSON exporters select compact mode while retaining
caller-owned key order.

Dashboard, InfluxDB, and map-ingestion commands use its canonical report emitter to keep pretty
stdout byte-for-byte aligned with optional durable artifacts. The report emitter keeps stable
lexical key ordering by default. ThingsBoard backfill and provisioning, Weather.gov, and
PurpleAir operational commands explicitly retain their established insertion order. Callers
also select whether the emitter creates missing artifact parents.

Sensor-ingestion backfill and merge plus InfluxDB operator-read rotation emit their sorted
artifact and stdout from one call. Long-running sensor windows retain separate flushed progress
records. Local-archive install and cutover plus the existing-parent ThingsBoard reporters
retain that path requirement while sharing the emitter.

Several ChirpStack and ThingsBoard operations also share its report-command runner for
expected-error diagnostics and emit ordering. Those are ChirpStack runtime audits, integration
synchronization, ATMOS backfill, ThingsBoard public-transport auditing, and Milesight
reliability, profile, status, and history operations. Each retains its collection, handled
exception types, dry-run or mutation policy, artifact paths, and exit decisions.

The shared atomic object writer uses a unique same-directory temporary file. Concurrent
direct-ODM lifecycle and PurpleAir cache/report writes therefore cannot share a replace target.
PurpleAir history commands call that owner directly rather than importing a persistence facade
from the backfill CLI. Optional directory and file modes let the Mac archive watchdog keep
observation state owner-only. Local failure-alert state reuses the same writer under its
fail-soft policy.

## `common.values.time_helpers`

It renders canonical current UTC in `Z` and explicit `+00:00` forms with caller-selected
precision. It owns timezone-qualified UTC window and operation-lock parsing, exact nanosecond
event identity, strict Unix-millisecond conversion, and persisted filesystem-mtime projection.
Consumers are dashboard, ChirpStack, storage, map-ingestion, MCP indexing, sorter inventory,
YOLO provenance, and cluster-audit workflows.

`format_file_mtime_utc` preserves the indexed/inventoried `+00:00` representation. The
`format_aware_rfc3339` helper supplies timezone-preserving report and query rendering. The
`format_unix_timestamp_ms` helper supplies direct Influx query/report and UgCS CSV boundaries.
Each consumer selects millisecond, whole-second, or retained automatic precision.

Several readers also share strict aware parsing and Unix-millisecond conversion. Those are
PurpleAir and Weather.gov collection, local-archive watchdog and cutover validation, runtime
evidence, recovery, and transfer-confirmation readers. Their source syntax, bounds, fail-closed
behavior, and diagnostic policies remain local. PurpleAir, Weather.gov, and MCP runtime
packaging stage this dependency under the same package path.

The `utc_now_iso` helper directly supplies full-precision reports and caller-selected
whole-second catalog, retry, and alert events. The `utc_now_compact` helper supplies
filename-safe failure-log, map-alignment, archive, ThingsBoard-backup, and pre-upload
reconciliation identities. Standalone scripts that run without the shared package keep their
own rendering. Multi-format SigV4 signing remains with its direct owner.

## `common.io.subprocess_helpers`

It resolves required CLI binaries and runs commands with captured UTF-8 output, optional input,
strict exit checking and optional timeouts. COLMAP frame extraction, ingestion, cluster and
registry tools, development checks, and MCP video tools import this owner directly. COLMAP,
Dagster, sorter and MCP image contexts stage it under `common/`. Building COLMAP or Dagster
requires no MCP source tree. MCP consumes this shared IHV dependency, as it does the existing
common environment and time helpers.

## `common.io.redaction`

`redact` removes credentials from text that a tool saves or prints. It replaces the URL
credentials in any scheme, such as `https`, `postgresql`, `s3`, or `redis`. It also replaces
GitLab tokens, which it finds by the token prefixes in the GitLab documentation. It replaces
the value of a setting with a secret name, also in quotes, such as `PGPASSWORD=x`,
`password: "x"`, or `--secret-key x`. It also replaces Bearer tokens, Basic and Token
authorization values, JSON web tokens, and the paths of Slack webhooks. The rules read text, so
redact each string value of structured data, not its dumped text. `SECRET_NAME` finds secret
names, such as the names of environment variables. The Job evidence writer in
`k8s/jobs/job_evidence.py` and the native build lifecycle in
`k8s/images/image_build_lifecycle.py` use it.

## `common.io.kubectl`

It runs kubectl for operator commands. `run` builds the command line with an optional context,
request timeout, and namespace, and returns standard output. `run_json` sends an optional JSON
body on standard input and decodes the reply. It returns `None` when kubectl writes nothing,
for example after `--ignore-not-found`. `apply_manifest` applies a rendered manifest from
standard input, so Secret data never goes into process arguments. A failed command raises
`KubectlError`, a `subprocess.CalledProcessError` whose message ends with kubectl's last error
line. `contains_manifest` checks that a live object holds every field of its reviewed manifest.
It accepts the default fields that Kubernetes adds, matches lists by position, and needs equal
types. These callers use this owner:

- the sensor migration commands, native build lifecycle, shared-media rounds, and native node
  probe
- the PurpleAir, Weather.gov, Kafka, and transport-audit commands
- the Job retry command, the data-protection Job check, and the ODM Batch adapter
- the ThingsBoard upgrade backup, the cluster audit, the admin access audit, the field-capture
  migration check, and the public sensor API deployment

Each caller keeps its own timeouts and failure policy.

`secret_values` reads one Secret and decodes the named data keys. The values stay in memory.
`decode_secret_values` decodes a Secret that the caller already read, for example after an
`--ignore-not-found` read. Both name the Secret and every missing key in one `ValueError`. The
external alert environment, the InfluxDB public API provisioner, the CVAT seed-task creator,
and the GitLab registry checks use them.

## `common.io.prometheus`

It reads the Prometheus HTTP API through Thanos. `get_answer` sends one GET request with
`partial_response=false` after the caller's parameters, so Thanos fails a query that misses a
store. The request carries the caller's User-Agent and timeout, and the function decodes the
JSON answer. `complete_answer` accepts only a `success` answer without warnings.
`instant_vector` returns the samples of a `success` instant vector. These callers use this
owner:

- the alert bridge query and the warning digest history, which reject warnings
- the external cluster monitor, which also rejects warnings
- the WAL archive receipt check, which retries a failed request two times and keeps an answer
  with warnings

The diagnostics query in `k8s/diagnostics/prometheus_query.py` stays apart. It does not ask for
a complete answer. The failure-alert asset list stages this module for the
`ihv-failure-runtime`, `ihv-s3-mirror`, and `ihv-alert-audit-backup` images and the Mac monitor
bundle.

## `common.s3`

These modules hold the S3 mechanics that ingestion, storage, Map, YOLO, and GIS code share.
Each caller keeps its own endpoint, retry, and filtering policy.

- `uri` classifies, builds, and parses `s3://` URIs. It also gives the key below a prefix.
- `cli` selects the AWS CLI executable and endpoint, runs commands, checks JSON replies, and
  lists objects page by page.
- `client` builds typed boto3 clients from resolved runtime settings and classifies
  missing-object errors.
- `object_metadata` normalizes ETags and skips placeholder objects such as `.DS_Store`.
- `copy_receipt` reads the full LIST identity of one object after a verified copy.

The Dagster, sorter, and Field Capture images stage the modules that they use. The Mac nightly
upload payload copies `cli`, `uri`, `object_metadata`, and `copy_receipt`.

## `common.postgres`

These modules hold the psycopg2 mechanics that Field Capture, the catalog, the sorter, sensor
ingestion, reconciliation, and the alert audit share.

- `json_adapter` wraps a JSON value in the psycopg2 `Json` adapter for JSON and JSONB columns.
- `runtime` holds the connection settings record, prefixed environment decoding, UUID-enabled
  connections, reconnection after a closed connection, and the initialize-and-close lifecycle.
  Each service keeps its own environment prefix and configuration error.

The Dagster and sorter images stage `json_adapter`. The Field Capture, sensor ingestion, and
reconciliation images stage both modules.

## `common.gis`

These modules read GIS file formats. They hold no site or inventory policy. The GIS commands,
the KMZ tools, the sorter, and map ingestion share them.

- `coordinate_parsing` parses canonical `lat=..., lon=...` hints and KML coordinate text, and
  formats coordinates.
- `xml_namespaces` gives namespace-independent local tag names for KML and GPX.
- `kml_tree_queries` reads KML names, structure, styles, and archive references without
  changing the tree.
- `kml_polygon_geometry` reads coordinate rings from KML polygon elements.

GIS placeholder text policy and the names of the checked-in GIS files stay in `gis/common/`.

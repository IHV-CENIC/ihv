# IHV architecture

IHV combines field telemetry, captured media, spatial data, and analysis tools for Iron Horse
Vineyard. This repository owns their integration code, processing workflows, and deployment
configuration. Several device applications and services have separate repositories in the
[IHV-CENIC GitLab group](https://gitlab.nrp-nautilus.io/ihv-cenic1).

This guide describes the system structure and the boundaries between its components.
[Storage](storage/ARCHITECTURE.md), [sensors](sensors/ARCHITECTURE.md),
[ingestion](ingestion/ARCHITECTURE.md), [vision and annotation](vision/ARCHITECTURE.md),
[retrieval](../mcp/ARCHITECTURE.md), [Map](map/ARCHITECTURE.md), and
[3D reconstruction](splat/ARCHITECTURE.md) own their internal architecture. Use
[README.md](README.md) for setup and service links, [ACCESS.md](ACCESS.md) for access, and the
component TODO files for pending work.

## System overview

The system has two main input paths. Field media moves through object storage and approved
processing. Sensor events pass through a durable archive before delivery to telemetry stores.
Maps, dashboards, notebooks, annotation tools, and retrieval services consume these outputs.

```mermaid
flowchart TB
    subgraph Field[Field and edge]
        Capture[Drone, camera, and glasses media]
        Devices[LoRaWAN devices]
        Air[PurpleAir API]
        Gateway[Field gateway]
        Studio[ChirpStack and local archive on Mac Studio]
        Backup[Field storage and backup Mac]
        Sage[Sage H02A forwarder]
        Devices --> Gateway --> Studio
        Capture --> Backup
        Studio -->|decoded MQTT| Sage
    end
    subgraph Cluster[NRP Nautilus services]
        S3[Ceph S3: originals, reports, and products]
        Files[CephFS working and shared data]
        Processing[Ingestion, Dagster, and compute Jobs]
        Stores[ThingsBoard, InfluxDB, and PostgreSQL sensor sink]
        Readers[Dashboards and approved sensor API]
        Spatial[Spatial records and imagery catalog]
        Consumers[Map, CVAT, notebooks, and 3D workflows]
        Retrieval[MCP retrieval and Qdrant]
        S3 -->|intake mirror| Files
        S3 --> Processing
        Files --> Processing
        Processing -->|verified outputs| S3
        Processing -->|registration| Spatial
        Stores --> Readers
        Spatial --> Consumers
        S3 --> Consumers
        Files --> Consumers
        Readers --> Consumers
        S3 -->|selected indexing inputs| Retrieval
    end
    Backup -->|scheduled transfer| S3
    Studio -->|archive replay over HTTP| Stores
    Air -->|collector| Stores
```

The diagram groups related services. Its arrows show data relationships, not one shared
transaction or a complete deployment manifest. MCP also indexes selected local documents and
source files. The [retrieval guide](../mcp/README.md) describes its source selection.

## Component boundaries

This is a repository of cooperating Python packages, web applications, and infrastructure
configuration. It is not one Python distribution or one application process. Domain packages
own their behavior and deployment inputs. Shared packages supply reusable mechanisms.

| Component             | Responsibility                                                                                                                            | Source and maintained guide                                                                            |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Storage               | Transfers, mounts, shared files, backups, and recovery across local disks, S3, and CephFS.                                                | [storage architecture](storage/ARCHITECTURE.md), [guide](storage/README.md)                            |
| Sensors               | Device integration, telemetry collection, replay, exports, dashboards, and store reconciliation.                                          | [sensor architecture](sensors/ARCHITECTURE.md), [guide](sensors/README.md)                             |
| Media ingestion       | Discovery, metadata extraction, spatial assignment, review, and approved derivative processing. Dagster owns orchestration and run state. | [ingestion architecture](ingestion/ARCHITECTURE.md), [guide](ingestion/README.md)                      |
| GIS                   | Sensor inventory, geometry imports and exports, QGIS assets, and field-capture planning inputs.                                           | [gis/](gis/README.md)                                                                                  |
| Map application       | Public spatial and imagery views, private field capture, and service integration. Its internal architecture stays in its guide.           | [map/](map/README.md), [Map architecture](map/ARCHITECTURE.md)                                         |
| Retrieval             | Document, code, image, and video indexing, hybrid search, and authenticated MCP search/fetch.                                             | [retrieval architecture](../mcp/ARCHITECTURE.md), [guide](../mcp/README.md), package `../mcp/src/ihv/` |
| Vision and annotation | CVAT integration, model adapters, semantic annotation, and human review.                                                                  | [vision architecture](vision/ARCHITECTURE.md), [guide](vision/README.md)                               |
| 3D reconstruction     | Scene preparation, COLMAP reconstruction, and GPU Nerfstudio/Gaussian splatting workflows.                                                | [reconstruction architecture](splat/ARCHITECTURE.md), [guide](splat/README.md)                         |
| Interactive analysis  | Shared JupyterHub profiles and maintained notebooks that use the same processing tools as operator workflows.                             | [notebooks/](notebooks/README.md)                                                                      |
| Shared infrastructure | Kubernetes runtime images, build/publication contracts, node policy, failure capture, and monitoring.                                     | [k8s/](k8s/README.md), [monitoring/](k8s/monitoring/README.md)                                         |
| Shared development    | Validation and source-analysis tools. `common/` supplies cross-component Python primitives without owning domain policy.                  | [dev/](dev/README.md), [common/](common/README.md)                                                     |
| Supporting assets     | Optional Coder infrastructure, capture-device notes, and vendor SDK/reference assets.                                                     | [coder/](../coder/README.md), [metadata/](metadata/README.md), `metadata/glasses/`                     |

The standalone [Sage repository](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan) owns
H02A forwarder source, tests, build inputs and publication. This repository keeps
[integration guidance](sage/README.md). The superseded staging application has been retired.

## Data flows and durable state

### Field media

Local capture storage backs up to `s3://ihv-cenic/IHV_UPLOAD/`. A scheduled mirror makes intake
files available on the shared West CephFS claim. Sorted media uses the separate `IHV/SORTED/`
object prefix. See the [storage flow](storage/README.md#canonical-sorted-media-backup).

Ingestion inventories sources, extracts metadata, proposes spatial assignments, and produces
review reports. Dagster coordinates approved work and launches compute Jobs. Processing
publishes verified derivatives to S3 and registers eligible products in the imagery catalog.
Discovery or a successful processing Job alone does not establish publication approval.

[Sorting rules](map/SORTING.md), [ODM quality gates](map/ODM_QUALITY.md), and
[ingestion guidance](ingestion/README.md) own the detailed admission and publication contracts.
The [Map architecture](map/ARCHITECTURE.md) owns catalog and serving design.

### Telemetry

LoRaWAN gateways send device uplinks to ChirpStack on the Mac Studio. The local PostgreSQL/MQTT
archive retains application events and gateway streams. Its replay worker delivers application
uplinks independently to ThingsBoard, InfluxDB, and the PostgreSQL-backed HTTPS sensor sink.
The Sage forwarder separately consumes decoded ChirpStack MQTT events on H02A.

PurpleAir's Wi-Fi/API collector writes to ThingsBoard and InfluxDB. Bridges, backfill tools,
and reconciliation workflows manage copies across sensor stores. These stores have separate
write and recovery paths. A successful sample comparison does not prove complete historical
parity. See [ChirpStack](sensors/CHIRPSTACK.md), [PurpleAir](sensors/purpleair/README.md), and
[sensor-store reconciliation](sensors/dashboard/README.md#in-cluster-sensor-store-reconciliation).

### Analysis and retrieval

JupyterHub profiles read shared field data and provide sensor, vision, and 3D environments.
CVAT supports annotation and correction of selected media. COLMAP and Nerfstudio workflows
separate reconstruction and training Jobs, then retain outputs in project storage.

The retrieval stack extracts and chunks selected source content, creates FastEmbed embeddings,
and stores indexed records in Qdrant. Hybrid search combines vector and BM25 candidates.
FastMCP exposes authenticated `search` and `fetch` tools. The index is a retrieval projection,
not the authoritative copy of field data or source documents.

### State and access boundaries

| State or boundary           | Architectural role                                                                                                                                                        |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| S3                          | Durable media, processing products, reports, compute logs, and indexed source artifacts. Write guarantees depend on the [specific writer](storage/s3-write-contracts.md). |
| CephFS and workload volumes | Shared intake, retained reports, and processing workspaces. Scratch files are not a substitute for verified durable outputs.                                              |
| PostgreSQL services         | Separate application, spatial/catalog, telemetry/archive, and orchestration state. A shared database technology does not imply a shared schema or writer.                 |
| Telemetry stores            | ThingsBoard serves fleet and dashboard workflows. InfluxDB and TimescaleDB support time-series access and reconciliation.                                                 |
| Public access               | Published imagery, intentionally public records, and the [approved anonymous sensor API](sensors/influxdb/public_api/README.md).                                          |
| Private access              | Source media, field-capture records, service administration, and credentials follow the [access guide](ACCESS.md) and [security rules](SECURITY.md).                      |
| Local task evidence         | `tmp/` holds ignored reports, captures, and task records. It is not available in a fresh checkout. See the [temporary-file policy](dev/TEMPORARY_FILES.md).               |

## Integrated third-party software

The project integrates upstream services and packages through adapters, images, and manifests.
The files linked below own dependency versions and runtime configuration.

| Area                        | Software and packages                                                                                                                             | Integration owner                                                                                                                                                               |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cluster and storage         | Kubernetes, Helm, Ceph S3/CephFS, rclone, AWS CLI, and WebDAV.                                                                                    | [Cluster tooling](k8s/README.md), [storage](storage/README.md)                                                                                                                  |
| Telemetry                   | ChirpStack, Mosquitto, ThingsBoard, InfluxDB, PostgreSQL/TimescaleDB, `chirpstack-api`, `paho-mqtt`, `influxdb-client`, and `psycopg2`.           | [Sensors](sensors/README.md), [local archive requirements](sensors/chirpstack/local_archive/requirements.txt), [bridge requirements](sensors/influxdb/runtime/requirements.txt) |
| Sage                        | PyWaggle adapts decoded LoRaWAN values to Sage measurements.                                                                                      | [Standalone forwarder context](sensors/CHIRPSTACK.md#sage-h02a-forwarder-deployed)                                                                                              |
| Orchestration               | Dagster with AWS, Kubernetes, and PostgreSQL integrations, plus SQLAlchemy.                                                                       | [Dagster requirements](requirements-dagster.txt), [runtime image](ingestion/dagster/k8s/Dockerfile.dagster)                                                                     |
| Media and raster processing | OpenDroneMap, GDAL/Rasterio, ExifTool, FFmpeg, and the vendor Insta360 Media SDK.                                                                 | [Ingestion](ingestion/README.md), [ODM Jobs](ingestion/odm/direct/batch_process_job.py), [SDK image](map/k8s/Dockerfile.i360-media-sdk)                                         |
| Spatial and web services    | PostgreSQL/PostGIS, pgSTAC, stac-fastapi, TiTiler, FastAPI, React, MapLibre GL, ECharts, and Better Auth.                                         | [Map architecture and dependency boundaries](map/ARCHITECTURE.md)                                                                                                               |
| Retrieval                   | FastMCP, Qdrant and `qdrant-client`, FastEmbed, and pypdf. Optional image/video extraction adds separate OCR and model dependencies.              | [MCP requirements](../mcp/requirements.txt), [MCP images and optional extraction](../mcp/README.md)                                                                             |
| Annotation and inference    | CVAT, Ultralytics YOLO, SAM3, PyTorch, Transformers, OpenCV, and FastAPI model adapters.                                                          | [Vision guide](vision/README.md), [SAM3 requirements](vision/sam3_shim/requirements.txt), [YOLO adapter requirements](vision/yolo26_shim/requirements.txt)                      |
| Reconstruction              | COLMAP and Nerfstudio, with CUDA/PyTorch GPU runtimes.                                                                                            | [Splat images](splat/README.md), [COLMAP image](splat/images/colmap-runner/Dockerfile), [trainer image](splat/images/splat-trainer/Dockerfile)                                  |
| Notebook analysis           | JupyterHub/JupyterLab, CILogon, pandas, Polars, Matplotlib, and openpyxl, plus profile-specific vision and 3D packages.                           | [Notebook profiles](notebooks/README.md), [sensor image](notebooks/images/Dockerfile.sensor-jupyterhub)                                                                         |
| Operations                  | Prometheus monitoring, GitLab Runner, Kaniko image builds, and Skopeo registry publication. Coder has a separate optional development deployment. | [Monitoring](k8s/monitoring/README.md), [CI runner](k8s/ci/README.md), [Coder](../coder/README.md)                                                                              |

A package in development requirements can support tests or typing without belonging in every
runtime image. Runtime Dockerfiles, explicit source inventories, service requirements, and
manifests determine each deployment's dependencies.

## Development stack

### Python environments

Repository setup uses Python 3.14. Most first-party packages run from the checkout, with the
standalone MCP tests in `../mcp`. Core tests use only the IHV source tree.

| Dependency contract                                  | Purpose                                                                                                                                             |
| ---------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| [requirements.txt](requirements.txt)                 | Core integration dependencies, including PyYAML and the ChirpStack client. Retrieval dependencies belong to `../mcp/requirements.txt`.              |
| [requirements-dev.txt](requirements-dev.txt)         | Ruff, Mypy, pytest/pytest-xdist, type stubs, notebook execution tools, and dependencies needed to exercise integration code.                        |
| [requirements-dagster.txt](requirements-dagster.txt) | Canonical Dagster service and plugin versions, with the SQLAlchemy compatibility pin. Local Dagster tests use the isolated `map/.venv` environment. |
| Component requirements and Dockerfiles               | Service-specific clients, model libraries, native tools, and GPU dependencies. These remain separate from the general development environment.      |

`map/.venv` is the existing local environment location. Dagster source and manifests live in
`ingestion/dagster/`. [pyproject.toml](pyproject.toml) defines Ruff and pytest configuration.
[mypy.ini](mypy.ini) defines Python type-checking settings.

### JavaScript and web tooling

[.nvmrc](.nvmrc) selects Node 26.7.0. The root [package.json](package.json) declares npm 12.0.2
and the documentation tools: Prettier, markdownlint, and markdownlint-cli2.

The [frontend package](map/frontend/package.json) has its own npm dependency tree. It uses
TypeScript, Vite, React, Tailwind CSS, Radix/shadcn components, MapLibre GL, and ECharts. The
[authentication package](map/better_auth/package.json) separately declares Better Auth, Hono,
PostgreSQL's `pg` client, and Nodemailer. Each package keeps its own npm lockfile. Their
internal composition belongs in the [Map architecture](map/ARCHITECTURE.md).

### Validation and image delivery

Package Kubernetes workload code in pinned container images. Use ConfigMaps for runtime
settings or per-run inputs. Store generated logs and backup files on runtime storage.

The [Makefile](Makefile) coordinates formatting, linting, types, frontend builds, and tests.
`make all` runs format, lint, build, and test in order, including the isolated Dagster suite.
Python checks use Ruff, Mypy, and pytest. Shell, container, PowerShell, XML, and workflow files
have format-specific checks. [Development guidance](dev/README.md) and the
[test guide](tests/README.md#running-tests) describe these tools and their prerequisites.

Default-branch pushes start the [GitLab review-image pipeline](.gitlab-ci.yml). The planner
hashes canonical build inputs, reuses authenticated registry tags when present, and serializes
native Kubernetes builds. Builders stage explicit source dependencies and publish through the
shared archive publisher. Receipts record immutable registry digests for review. Application
deployment is a separate operation. See [image delivery](k8s/README.md#review-image-pipeline)
and the [runner configuration](k8s/ci/README.md).

## Related GitLab repositories

The [IHV-CENIC group](https://gitlab.nrp-nautilus.io/ihv-cenic1) separates central integration
from device firmware, operator applications, and standalone services. These are the relevant
relationships, not a claim that every repository is deployed together. Component branches and
qualification records remain with their owners. Some repositories require group access.

| Repository                                                                                         | Relationship to this project                                                                                                                                          |
| -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [ihv](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv)                                               | This integration repository. It owns the components and deployment configuration described above.                                                                     |
| [sage-lorawan](https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan)                             | Canonical Sage H02A LoRaWAN forwarder and inventory tracker. Integration guidance remains under `sage/`.                                                              |
| [supersplat](https://gitlab.nrp-nautilus.io/ihv-cenic1/supersplat)                                 | Separate SuperSplat deployment manifests, forked from `nrp/supersplat`. Its own namespace, ingress, and splat volume are outside this checkout's processing pipeline. |
| [dragino-la66](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66)                             | LA66 adapter firmware and IHV firmware development. The [LA66 guide](sensors/la66/README.md) owns hardware and image qualification.                                   |
| [dragino-la66-mobile-app](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-la66-mobile-app)       | Android operator tools for sensor configuration, console access, and LA66 workflows.                                                                                  |
| [dragino-sensor-manager](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-sensor-manager)         | Desktop sensor-manager source, recovered vendor references, and IHV development plans.                                                                                |
| [dragino-openwrt-lede-18-06](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-openwrt-lede-18-06) | Dragino gateway firmware/image-builder source and DLOS8/DLOS8N references.                                                                                            |
| [dragino-packages](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-packages)                     | Gateway package feed and component development plans.                                                                                                                 |
| [dragino-forwarder](https://gitlab.nrp-nautilus.io/ihv-cenic1/dragino-forwarder)                   | Gateway packet-forwarder source and component development plans. This is separate from the Sage application forwarder.                                                |

The [Dragino development index](sensors/DRAGINO_DEVELOPMENT.md) links the working branches,
component instructions, and validation records. [ChirpStack guidance](sensors/CHIRPSTACK.md)
describes the deployed telemetry boundary and the standalone Sage relationship.

## Documentation ownership

Keep system boundaries, component relationships, and dependency families in this document.
Component architecture guides own topology, durable state, internal workflows, and failure
boundaries. Ingestion owns processing and orchestration. Map owns catalog, serving, and
application design. READMEs and runbooks own commands. Dependency manifests and image recipes
own version constraints. TODO files own current work, [CHANGELOG.md](CHANGELOG.md) owns
completed changes, and `tmp/` holds local task evidence.

# Access IHV Project Data

**Service links:** [ThingsBoard](https://tb.nrp-nautilus.io/) ·
[InfluxDB](https://nrp-thingsboard-influxdb.nrp-nautilus.io/) ·
[Map](https://map-ihv-cenic.nrp-nautilus.io/) ·
[STAC](https://map-ihv-cenic.nrp-nautilus.io/stac/) · [PostGIS setup](map/QGIS.md) ·
[Full service directory](README.md#service-access).

This guide covers how an external user can view or query the Iron Horse Vineyard project data.
It explains the main access paths and links to detailed project documents.

Public storage access allows anonymous listing and downloads under `IHV/` and
`IHV_UPLOAD/_unsorted/`. No account or access key is required for these prefixes.

## Data overview

The project combines field imagery, spatial records, and sensor measurements.

### Imagery and derived products

Field imagery comes from several capture systems:

- DJI Mini drones provide RGB still images and video.
- DJI Mavic 3 Multispectral drones provide RGB and multispectral images and videos.
- Insta360 cameras provide row video, GPS tracks, and selected motion metadata.
- iPhones and other phones provide RGB still images, video, and time-lapse video.
- Sony A7CR cameras provide paired raw and processed still images.
- Meta Ray-Ban glasses provide first-person still images and video.

The original files can include camera metadata and GPS sidecars. Derived products can include
orthomosaics, Cloud-Optimized GeoTIFFs, vegetation indices, panoramas, proxy videos,
thumbnails, point clouds, meshes, and Gaussian splats.

See [Map Asset Sources](map/ASSET_SOURCES.md) for the source rules. See
[Map Extraction](map/EXTRACTION.md) for the processing and metadata pipeline.

### Spatial and catalog data

The spatial catalog includes vineyard blocks, route boundaries, sensor locations, capture
paths, image footprints, and published asset records. Vineyard blocks are the main unit for
organizing field media. Route boundaries describe capture missions and can span several blocks.

PostGIS stores the spatial records. pgSTAC stores searchable catalog records that point to
media and derived products. See [Map Schema](map/SCHEMA.md) for the data model.

### Sensor data

The sensor system records vineyard and environmental measurements over time. Available data
includes soil water, soil temperature, soil conductivity, weather, air and carbon dioxide,
battery state, and radio-link quality. The exact measurements depend on each installed device.

InfluxDB is the main time-series store. ThingsBoard provides public dashboards. PostGIS holds
sensor locations and an independently queryable copy of selected telemetry records.

See [Sensor Dashboards](sensors/dashboard/README.md) for dashboard and data-source details. See
[ChirpStack](sensors/CHIRPSTACK.md) for the LoRaWAN data path.

## How imagery is organized

New field media first enters this raw intake prefix:

```text
s3://ihv-cenic/IHV_UPLOAD/_unsorted/
```

The intake workflow inventories each capture and extracts its source, date, media type, and
location evidence. It groups related files into capture sets. It then assigns a vineyard block
when the GPS evidence supports that result.

Approved field media uses this canonical layout:

```text
s3://ihv-cenic/IHV/SORTED/BLOCKS/<block>/<date>/<source>/<set>/
```

The `<source>` value identifies the capture system, such as `mini`, `m3m`, `i360`, `iphone`,
`a7cr`, or `glasses`. Reviewed non-block collections can appear under `IHV/SORTED/OFFICE/` or
`IHV/SORTED/CREEK/`.

Some captures remain in the unsorted area while they await review. Common causes include
missing GPS, conflicting block evidence, or an uncertain capture date. Do not treat the raw and
sorted trees as duplicate complete collections.

See [Current Sorting Workflow](map/SORTING.md) for assignment and review rules. See
[Storage](storage/README.md) for the backup and synchronization flow.

## Choose an access method

| Access method                                                | Best for                                                          | Access level                                           |
| ------------------------------------------------------------ | ----------------------------------------------------------------- | ------------------------------------------------------ |
| [Map web application](https://map-ihv-cenic.nrp-nautilus.io) | Visual exploration by block, date, sensor, and published asset    | Public viewing, with sign-in for private field records |
| ThingsBoard dashboards                                       | Live and historical sensor charts                                 | Public read-only dashboards                            |
| S3-compatible storage                                        | Original media, sorted capture sets, and derived files            | Anonymous read access to the two public prefixes       |
| STAC API                                                     | Catalog search and published raster discovery                     | Public read-only HTTP requests                         |
| PostGIS and QGIS                                             | Spatial analysis and direct catalog queries                       | Approved read-only database account and tunnel         |
| JupyterHub                                                   | Notebook analysis near the stored data                            | Approved institutional CILogon account                 |
| IHV MCP server                                               | Natural-language and agent search across indexed project material | API key required, read-only `search` and `fetch` tools |

## Map web application

Open the [IHV map](https://map-ihv-cenic.nrp-nautilus.io) for the simplest visual view. The map
shows vineyard blocks and sensor locations. It can also show registered imagery and other
published layers. Use the map filters and timeline to narrow the visible data.

The public map shows only public records. Private field notes, Scout sessions, and private
attachments require the owner's sign-in.

See [Map Web Application](map/WEBAPP.md) for controls and supported layers.

## ThingsBoard public dashboards

These dashboards support anonymous viewing through the HTTPS links below. The October 13 check
verified public routing and rendered charts. Headerless HTTP clients also receive the UI page.
The gateway supplies `Accept: */*` only when a UI request omits the header.

- [PurpleAir](https://tb.nrp-nautilus.io/dashboard/09f51bc0-8f75-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f)
  shows local air-quality measurements.
- [Block Growing Degree Days](https://tb.nrp-nautilus.io/dashboard/491eb6e0-90eb-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f)
  compares growing degree days and vineyard sensor sources by block.
- [Growing Degree Days](https://tb.nrp-nautilus.io/dashboard/7268efb0-8b6a-11f1-8f07-39f8212df08f?publicId=de1e7540-2995-11f1-8f07-39f8212df08f)
  compares vineyard and weather-station history by year.

ThingsBoard public links provide read-only charts. See
[Sensor Dashboards](sensors/dashboard/README.md) for the full dashboard inventory and
measurement definitions.

## Anonymous sensor readings API

Use the [command-line sensor exporter](sensors/sensor-exports/README.md) to list measurements
and columns, select dates, blocks, and sensor types, and save CSV or JSON Lines. The
[snapshot command](sensors/sensor-exports/README.md#build-the-json-map-and-readings-csv) writes
the readings CSV and a device map together. Use the
[field inventory export](sensors/sensor-exports/README.md#export-the-device-map-and-quad-probe-locations)
for the full device map and surveyed positions for individual quad probes.

The InfluxDB standby serves allowlisted sensor readings without an account or access key. List
the supported measurements:

```bash
curl --fail https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/measurements
```

Read temperature observations from the last 24 hours:

```bash
curl --fail 'https://nrp-thingsboard-influxdb.nrp-nautilus.io/anonymous/v1/readings?measurement=temperature&limit=1000'
```

Each JSON reading contains a timestamp, a generated sensor alias, a measurement, and a numeric
value. Add `include_metadata=true` to include approved device names, DevEUIs, block labels,
descriptions, and surveyed locations from the maintained sensor inventory. Missing metadata is
`null`. `/anonymous/v1/sensors` lists each inventory alias once with its device name, block,
and label. Raw payloads and radio metadata remain excluded. The API accepts fixed query
parameters rather than arbitrary Flux queries.

ATMOS weather readings use names such as `atmos_air_temperature_c`, `atmos_solar_w_m2`, and
`atmos_precipitation_mm`. Soil matric readings use `matric_potential_kpa` and
`matric_temperature_c`. These return decoded numeric values while keeping source packets
private.

UV-A irradiance uses `uv_a_irradiance_w_m2`. PurpleAir provides PM1, PM2.5, and PM10 for both
A/B channels and both stored estimates, plus temperature, humidity, and pressure. Use
`purpleair_pm2_5_atm_a_ug_m3` for channel A atmospheric PM2.5. PurpleAir temperature uses
`purpleair_temperature_f` and retains Fahrenheit units.

Use timezone-aware `start` and `stop` timestamps for a selected window of up to 31 days. Pages
contain up to 50,000 readings. If `next_offset` is not null, request that offset with identical
dates, measurement, and limit. Reuse the response dates when the first request omitted them.
Decoded error packets are omitted, so continue even after an empty page if `next_offset` is
present.

For `429` responses, wait for the `Retry-After` delay before retrying. See the
[public sensor API guide](sensors/influxdb/public_api/README.md) for parameters, privacy
boundaries, limits, and monitoring.

## Read-only object storage

The S3-compatible endpoint is:

```text
https://s3-west.nrp-nautilus.io
```

The bucket is `ihv-cenic`. These prefixes allow anonymous listing and downloads, including all
current and future objects below them:

- `s3://ihv-cenic/IHV/` includes sorted captures, published products, and other IHV files.
- `s3://ihv-cenic/IHV_UPLOAD/_unsorted/` contains raw field intake.

No username, access key, or secret key is required. Anonymous uploads and deletions are denied.
Bucket-root listing and other prefixes, including `IHV_UPLOAD/_reference/`, remain private.
Start clients at a public prefix instead of the bucket root. Keep the trailing slash.

### List and download with the AWS CLI

Install the AWS CLI. Use `--no-sign-request` on each command to access files without
credentials.

List either public prefix:

```bash
aws --endpoint-url https://s3-west.nrp-nautilus.io --no-sign-request \
  s3 ls s3://ihv-cenic/IHV/

aws --endpoint-url https://s3-west.nrp-nautilus.io --no-sign-request \
  s3 ls s3://ihv-cenic/IHV_UPLOAD/_unsorted/
```

Add folder names to the path to browse a capture set. Replace the example key below with an
existing file:

```bash
aws --endpoint-url https://s3-west.nrp-nautilus.io --no-sign-request \
  s3 cp "s3://ihv-cenic/IHV/path/to/file.ext" ./
```

To download a selected folder, replace the example prefix below with that folder:

```bash
aws --endpoint-url https://s3-west.nrp-nautilus.io --no-sign-request \
  s3 cp "s3://ihv-cenic/IHV_UPLOAD/_unsorted/path/to/capture/" ./capture/ --recursive
```

### Use HTTPS or another S3 client

Download a known file using this URL format:

```text
https://s3-west.nrp-nautilus.io/ihv-cenic/<object-key>
```

The object key must start with `IHV/` or `IHV_UPLOAD/_unsorted/`. URL-encode spaces as `%20`
and other special characters within each path segment. Folder URLs are not HTML file browsers.
These links return S3 XML listings:

- [List IHV](https://s3-west.nrp-nautilus.io/ihv-cenic?list-type=2&prefix=IHV%2F&delimiter=%2F)
- [List raw intake](https://s3-west.nrp-nautilus.io/ihv-cenic?list-type=2&prefix=IHV_UPLOAD%2F_unsorted%2F&delimiter=%2F)

For another S3 client, select anonymous access and enter the endpoint, bucket, and public
prefix. Clients that require bucket-root discovery can fail with `403`. Use the AWS CLI
commands above in that case.

Project-issued credentials remain necessary for private prefixes. The existing
`S3_READ_USERNAME` identity has bucket-wide read access. Its credentials are not needed for
these public downloads.

See [Storage](storage/README.md) for maintenance details and [Security](SECURITY.md) for access
boundaries.

## STAC catalog

Use the public STAC endpoint for structured catalog searches:

```text
https://map-ihv-cenic.nrp-nautilus.io/stac/
```

STAC records describe registered datasets and link to published assets. This access path works
well for GIS tools and scripts that do not need direct database access.

See [QGIS and PostGIS Access](map/QGIS.md) for STAC setup in desktop GIS software.

## PostGIS and QGIS

PostGIS access is for spatial queries or desktop GIS. The project provides a read-only database
role. It does not expose the database service directly to the public internet.

Ask a project maintainer for the read-only database credential and approved tunnel setup.

See [QGIS and PostGIS Access](map/QGIS.md) for connection fields, available layers, and STAC
configuration.

## JupyterHub

Approved university users can open [IHV JupyterHub](https://ihv-cenic.nrp-nautilus.io/) and
sign in through CILogon.

Each user workspace includes a read-only shared-data mount. Notebook profiles also provide
tools for sensor, GIS, CVAT, and 3D workflows.

See [Notebook Guide](notebooks/README.md) for sign-in and profile details.

## IHV MCP server

The IHV MCP server lets compatible assistants and tools search indexed documents, code, images,
and video. It exposes two read-only operations:

- `search(query)` finds relevant indexed records.
- `fetch(id)` returns one indexed record and its metadata.

The service endpoint is `https://mcp-ihv-cenic.nrp-nautilus.io`. It requires a project-issued
API key. Ask a project maintainer for the key. Configure an SSE client with
`https://mcp-ihv-cenic.nrp-nautilus.io/sse/` and the `x-api-key` request header. The MCP
service does not provide storage or database mutation tools.

See [Connect an LLM client](../mcp/README.md#connect-an-llm-client) for client settings, Claude
Code configuration, a Python connection check, and tool usage.

## Access boundaries

Public viewing does not grant write access. Use only the credentials and paths assigned to you.
Do not share project-issued storage, database, or MCP credentials.

The default Sensor Data export uses only the sanitized anonymous API. It publishes no raw
Influx read token. Approved device names, IDs and locations are available anonymously with
`include_metadata=true`, across all inventory devices and supported measurement types. The
Python client uses `include_metadata=True`. Missing inventory values and unmatched devices
return null metadata. PurpleAir also returns null inventory metadata. The separate
authenticated exploration notebooks and raw exports require an operator-approved personal read
token. The former shared notebook token is inactive and its public raw-query route is blocked.

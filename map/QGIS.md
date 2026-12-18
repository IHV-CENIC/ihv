# QGIS access to the map PostGIS and STAC services

**Service access:** [STAC catalog](https://map-ihv-cenic.nrp-nautilus.io/stac/) ·
[PostGIS tunnel setup](#foreground-alternative) ·
[QGIS connection fields](#configure-the-postgis-connection). PostGIS requires an approved
read-only account and the local tunnel.

This guide connects a local QGIS installation to the live map services in the `ihv-cenic`
Kubernetes namespace. QGIS is the one production workflow that intrinsically needs a desktop
database connection, so it uses one loopback PostGIS tunnel. The workstation LaunchAgent
`com.ihv.map-port-forwards` starts this tunnel at login and restarts it after an exit. QGIS
uses the existing read-only database role.

## Connection model

PostGIS and pgSTAC share one PostgreSQL database. PostGIS supplies spatial types and tables,
while pgSTAC stores the STAC catalog in the `pgstac` schema. The `map-stac-api` service is a
separate stac-fastapi HTTP layer over that same database. It is not another database or another
set of credentials.

| QGIS target | Endpoint                                      | Backing service    | Use it for                          |
| ----------- | --------------------------------------------- | ------------------ | ----------------------------------- |
| PostgreSQL  | `127.0.0.1:15432`                             | `map-postgis:5432` | Spatial tables and SQL queries      |
| STAC API    | `https://map-ihv-cenic.nrp-nautilus.io/stac/` | frontend proxy     | Catalog discovery and STAC searches |

## Check the QGIS LaunchAgent

The installed agent is `~/Library/LaunchAgents/com.ihv.map-port-forwards.plist`. It uses
Kubernetes context `ihv-cenic` and forwards only PostGIS. Check its state and the database
listener:

```bash
launchctl print gui/$(id -u)/com.ihv.map-port-forwards
lsof -nP -iTCP:15432 -sTCP:LISTEN
```

Restart the loaded agent if needed:

```bash
launchctl kickstart -k gui/$(id -u)/com.ihv.map-port-forwards
```

Logs are in `~/Library/Logs/ihv/postgis-port-forward.log` and
`~/Library/Logs/ihv/postgis-port-forward.err.log`.

## Foreground alternative

On a workstation without the LaunchAgent, run this in a dedicated terminal before opening QGIS:

```bash
kubectl -n ihv-cenic port-forward --address 127.0.0.1 \
  service/map-postgis 15432:5432
```

Leave that foreground command attached only for the interactive QGIS session. In another
terminal, confirm the listener and public STAC root:

```bash
lsof -nP -iTCP:15432 -sTCP:LISTEN
curl -fsS https://map-ihv-cenic.nrp-nautilus.io/stac/
```

The `curl` check should return the STAC API root document. A PostGIS refusal means the tunnel
exited or the Kubernetes context cannot reach `ihv-cenic`.

## Configure the PostGIS connection

1. Open QGIS and choose **Layer > Data Source Manager**, then select **PostgreSQL**.
2. Choose **New** and use a connection name such as `IHV cluster PostGIS`.
3. Set **Host** to `127.0.0.1`, **Port** to `15432`, and **Database** to `ihv-cenic`.
4. Set **Authentication** to a QGIS encrypted Basic authentication configuration. Use username
   `ihv_map_readonly` and obtain the password through the approved Kubernetes Secret workflow.
   Store the credentials in QGIS's authentication storage. Do not put the password in a project
   file, shell script, or repository documentation. The Kubernetes source is the
   `map-postgis-readonly-credentials` Secret in namespace `ihv-cenic`. This role has `SELECT`
   access to the `gis` schema and defaults every transaction to read-only. Application writers
   continue to use the separate owner credential.
5. Select **Test Connection**. A successful connection should expose the `gis`, `pgstac`, and
   `tiger` schemas.

Use the `gis` schema for map-facing spatial tables. The `pgstac` schema is the catalog
implementation and should normally be accessed through the STAC API rather than edited directly
in QGIS.

## Canonical database contents

The checked-in `gis/qgis/ihv-qgis.qgz` project is the live desktop presentation. Its read-only
vector layers use the encrypted `IHV cluster PostGIS` connection through `127.0.0.1:15432`.
They retain the previous fine-grained presentation as filtered PostGIS layer instances:

- 39 individually toggleable, alphabetically ordered vineyard blocks with their established
  colors.
- five UGCS planning boundaries in the bottom `UGCS` subgroup, below the vineyard blocks.
- 41 individually toggleable sensor layers nested under seven block groups, retaining a
  distinct color for each block.
- the existing marker and photo groups, filtered from `gis.map_catalog_gis_features`.
- capture paths and dataset geometries in a separate, disabled-by-default catalog group.

Vineyard and UGCS polygons label from `boundary_name`. Sensor points label from the friendly
`label` value in each canonical PostGIS sensor record rather than from the device-oriented
`sensor_name`. Both use a light buffer so the text remains readable over satellite imagery.

### Shared label styles

Label styling is parameterized at the project level. Open **Project > Properties > Variables**
to change a value. Every label layer in that profile updates without editing the layers one at
a time.

| Profile | Project-variable prefix | Applies to                        |
| ------- | ----------------------- | --------------------------------- |
| Sensor  | `ihv_sensor_label_`     | All 41 individual sensor layers   |
| Block   | `ihv_block_label_`      | The 39 vineyard block layers      |
| UGCS    | `ihv_ugcs_label_`       | The five planning-boundary layers |

Each prefix has `font_size`, `text_color`, `buffer_size`, and `buffer_color` variables. For
example, changing `ihv_sensor_label_font_size` changes all sensor labels while leaving block
and UGCS labels alone. Colors use QGIS RGBA strings such as `50,50,50,255`. Save the project
after changing variables to persist the shared style.

These instances do not copy geometry. Each applies a server-side filter to a canonical PostGIS
table. A single rule-based layer can also expose checkable legend categories and uses fewer
provider instances, but separate filtered layers are intentional here because they preserve the
nested work groups and make cross-layer drawing order explicit. Use QGIS map themes to save
frequently used visibility combinations.

ESRI, Google, and Bing remain optional web basemaps. The project contains no GeoPackage,
memory-layer, absolute-path, or embedded-password data source.

The GeoPackages under `gis/qgis/` remain import, refactoring, and historical presentation
artifacts. Opening the main project does not read them. If this workstation's tunnel port or
QGIS authentication configuration changes, update the project layer sources together. Keep the
database password only in QGIS authentication storage.

The application-owned PostGIS tables are the `gis.map_catalog_*` tables, including
`map_catalog_boundaries` and `map_catalog_sensors`. The `pgstac` schema is managed by pgSTAC,
`public` contains Dagster run metadata, and `tiger`/`topology` are PostGIS extension schemas.
These schemas are expected and must not be removed as QGIS cleanup.

The obsolete `gis.ihv_2026_03_25_features` import from the older `GIS/IHV 2026-03-25.kmz` was
removed from the live database on July 12, 2026. Do not recreate it. Canonical spatial rows now
live in PostGIS. To verify or repeat the complete historical archive migration, use:

```bash
python -m ingestion.commands.cli --store-kind live migrate-gis-reference \
  --source "gis/maps/IHV-2026-06-24.kmz" \
  --archive-id ihv-2026-06-24
```

## Configure the STAC connection

QGIS's native STAC browser is separate from its PostgreSQL connection:

1. Choose **Layer > Add Layer > Add Layer from STAC Catalog...**. In some QGIS layouts the same
   form is available as the **STAC** tab in Data Source Manager.
2. Add a connection named `IHV STAC API`.
3. Set the URL to `https://map-ihv-cenic.nrp-nautilus.io/stac/`.
4. Connect and browse the returned collections. The current catalog includes collections for
   derived 3D assets, derived rasters, drone multispectral imagery, drone RGB imagery/video,
   I360 row video, and sensor time series.

The catalog now includes a concrete loadable proof item in `ihv-derived-rasters`:
`derived-ndvi-20260601`. Its data asset is the public COG at
`https://s3-west.nrp-nautilus.io/ihv-cenic/IHV/PUBLISHED/COG/GIS/IHV-2026-06-01/NDVI.rgb.cog.tif`.
Select that item in the STAC dialog and add its `data` asset as a raster layer.

The older fixture items still use `s3://...` or `influxdb://...` references and are
intentionally not advertised as QGIS-loadable layers. New browser-loadable records carry an
explicit `public_asset_uri` using `http://` or `https://` and, for rasters, the STAC media type
`image/tiff; application=geotiff; profile=cloud-optimized`. The
`storage/scripts/publish_cog.sh` helper writes COGs under the published prefix. The bucket's
public-read policy must already cover that prefix.

## Troubleshooting

### PostgreSQL reports that the local OS user does not exist

QGIS is probably using the default OS username instead of the configured cluster user. Select
the encrypted Basic authentication configuration and set the explicit username from
`map-postgis-readonly-credentials`.

### A local port refuses connections

Confirm the foreground tunnel is still attached and the cluster service is ready:

```bash
lsof -nP -iTCP:15432 -sTCP:LISTEN
kubectl -n ihv-cenic get clusters.postgresql.cnpg.io/map-postgis-west-recovery-20261002 deployment/map-stac-api
```

### The STAC dialog shows `0/0` items or layers

First confirm that the public STAC root and `/collections` request succeed with `curl`. If they
do, inspect the asset hrefs. The current `s3://` and `influxdb://` assets are catalog metadata,
not directly loadable QGIS URLs. Use the PostGIS connection for spatial tables or publish
HTTP/HTTPS assets for QGIS layer loading.

### Stop access when finished

Press `Ctrl-C` in the dedicated port-forward terminal. Do not leave the tunnel detached or
supervised after QGIS closes.

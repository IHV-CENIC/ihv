# QGIS access to the map PostGIS and STAC services

This guide connects a local QGIS installation to the live map services in the
`ihv-cenic` Kubernetes namespace. The services are cluster-internal, so QGIS
uses the macOS LaunchAgent in [macos/](macos/) to create loopback tunnels.

## Connection model

PostGIS and pgSTAC share one PostgreSQL database. PostGIS supplies spatial
types and tables, while pgSTAC stores the STAC catalog in the `pgstac` schema.
The `map-stac-api` service is a separate stac-fastapi HTTP layer over that same
database; it is not another database or another set of credentials.

| QGIS target | Local endpoint | Cluster service | Use it for |
| --- | --- | --- | --- |
| PostgreSQL | `127.0.0.1:${MAP_POSTGIS_LOCAL_PORT}` (default/current: `15432`) | `map-postgis:5432` | Spatial tables and SQL queries |
| STAC API | `http://127.0.0.1:${MAP_STAC_API_LOCAL_PORT}/` (default: `8080`; current workstation: `7979`) | `map-stac-api:8080` | Catalog discovery and STAC searches |

The `${...}` names above are configuration names, not literal QGIS values.
Read the actual values from `~/.config/ihv/map-port-forwards.env` before
configuring QGIS. The installer does not overwrite an existing env file.

## Start local access

The first installation creates the LaunchAgent and its per-user configuration;
it does not start the tunnels:

```bash
map/macos/install.sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ihv.map-port-forwards.plist
launchctl kickstart -k gui/$(id -u)/com.ihv.map-port-forwards
```

If the agent is already loaded, run only the `kickstart` command. Confirm the
configured ports and listeners before opening QGIS:

```bash
source ~/.config/ihv/map-port-forwards.env
printf 'PostGIS port: %s\nSTAC port: %s\n' \
  "${MAP_POSTGIS_LOCAL_PORT}" "${MAP_STAC_API_LOCAL_PORT}"
lsof -nP -iTCP:"${MAP_POSTGIS_LOCAL_PORT}" -sTCP:LISTEN
lsof -nP -iTCP:"${MAP_STAC_API_LOCAL_PORT}" -sTCP:LISTEN
curl -fsS "http://127.0.0.1:${MAP_STAC_API_LOCAL_PORT}/"
```

The `curl` check should return the STAC API root document. A refusal usually
means that the LaunchAgent is not loaded, the port in the env file differs
from the QGIS setting, or the Kubernetes context cannot reach `ihv-cenic`.

## Configure the PostGIS connection

1. Open QGIS and choose **Layer > Data Source Manager**, then select
   **PostgreSQL**.
2. Choose **New** and use a connection name such as `IHV cluster PostGIS`.
3. Set **Host** to `127.0.0.1`, **Port** to `MAP_POSTGIS_LOCAL_PORT` from the
   env file (normally `15432`), and **Database** to `ihv-cenic`.
4. Set **Authentication** to a QGIS encrypted Basic authentication
   configuration. Use username `ihv-cenic` and obtain the password through the
   approved Kubernetes Secret workflow. Store the credentials in QGIS's
   authentication storage; do not put the password in a project file, shell
   script, or repository documentation. The Kubernetes source is the
   `map-postgis-credentials` Secret in namespace `ihv-cenic`.
5. Select **Test Connection**. A successful connection should expose the
   `gis`, `pgstac`, and `tiger` schemas.

Use the `gis` schema for map-facing spatial tables. The `pgstac` schema is the
catalog implementation and should normally be accessed through the STAC API
rather than edited directly in QGIS.

## Configure the STAC connection

QGIS's native STAC browser is separate from its PostgreSQL connection:

1. Choose **Layer > Add Layer > Add Layer from STAC Catalog...**. In some QGIS
   layouts the same form is available as the **STAC** tab in Data Source
   Manager.
2. Add a connection named `IHV STAC API`.
3. Set the URL to `http://127.0.0.1:<MAP_STAC_API_LOCAL_PORT>/`, replacing the
   placeholder with the value from the env file. On this workstation the URL
   is `http://127.0.0.1:7979/`; a new install defaults to `8080`.
4. Connect and browse the returned collections. The current catalog includes
   collections for derived 3D assets, derived rasters, drone multispectral
   imagery, drone RGB imagery/video, I360 row video, and sensor time series.

The STAC endpoint is reachable even when QGIS lists no loadable layers. The
current catalog's assets use `s3://...` and `influxdb://...` hrefs. QGIS's
native STAC browser can query that catalog, but it cannot open those asset
locations as local raster/vector layers without a direct HTTP/HTTPS asset URL
that QGIS supports, such as a published Cloud-Optimized GeoTIFF. This is an
asset-publication limitation, not a failure of the STAC tunnel.

## Troubleshooting

### PostgreSQL reports that the local OS user does not exist

QGIS is probably using the default OS username instead of the configured
cluster user. Select the encrypted Basic authentication configuration and set
the explicit username from `map-postgis-credentials`.

### A local port refuses connections

Check the LaunchAgent and its log, then confirm that the cluster services are
ready:

```bash
launchctl print gui/$(id -u)/com.ihv.map-port-forwards
tail -f ~/Library/Logs/ihv/ihv-map-port-forwards.log
kubectl -n ihv-cenic get statefulset map-postgis deployment map-stac-api
```

The supervisor restarts each `kubectl port-forward` independently. A restarted
Dagster pod should therefore not require a QGIS reconnection to STAC or
PostGIS, but a restarted local LaunchAgent does.

### The STAC dialog shows `0/0` items or layers

First confirm that the STAC root and `/collections` request succeed with
`curl`. If they do, inspect the asset hrefs. The current `s3://` and
`influxdb://` assets are catalog metadata, not directly loadable QGIS URLs;
use the PostGIS connection for spatial tables or publish HTTP/HTTPS assets for
QGIS layer loading.

### Stop access when finished

The LaunchAgent is manual by design. Stop all local tunnels and the optional
reports mount with:

```bash
launchctl bootout gui/$(id -u)/com.ihv.map-port-forwards
```

# ChirpStack DevStatusAns repair

The live server uses ChirpStack 4.19.0 plus `dev-status-margin.patch`. The patch decodes the
signed six-bit margin after masking its two reserved bits. It does not change authentication.
ChirpStack checks the original frame MIC before it decodes MAC commands. The raw gateway
archive retains the original bytes.

Build from a new directory on the target Docker host:

```bash
./sensors/chirpstack/server-patches/build.sh /Users/ihv/chirpstack-build-devstatus-new
```

The script checks upstream commit `eacda534a5bf2ddca64899750c578e4806894fe0`, applies only the
parser patch, and builds the UI and server. Base images and Rust dependencies are pinned. The
UI uses the matching published 4.19.0 generated API package. Tests cover all 256 margin bytes,
the captured packet structure, and acceptance or rejection under a test MIC key. The original
device key is not part of the fixture.

The upstream build emits existing dead-code warnings outside the patch. Those warnings are
recorded in the incident evidence; they are not suppressed with compiler flags.

Deployment uses `ihv/chirpstack:4.19.0-devstatus-1` in the Mac Studio base Compose file. Record
the built image ID and verify that the running container uses it. Preserve the base Compose
file before changing its image. Restart only `chirpstack`, then check fresh native uplinks and
stored measurements. Keep the ADR plugin and all other configuration unchanged. Normal SE0X
status polling is restored to once per day.

To roll back, restore `docker-compose.yml.before-devstatus-fix` as the base Compose file and
restart only `chirpstack` with the archive overlay. Disable SE0X status polling again if the
old parser must run. Rollback does not undo database contents or the archive.

See the
[incident report](../../../tmp/tasks/sensors/chirpstack/packet-processing-defects-2026-09-09.md)
for frequency, deployment, and verification evidence. Reapply or upstream this regression when
upgrading ChirpStack.

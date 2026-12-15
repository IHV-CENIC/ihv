# Nextcloud push review before the cutover (December 15)

We compared each Mac Studio tree with its Nextcloud share before the one-way push replaces the
desktop client. We moved and deleted nothing. The reports are on the Mac in
`~/Library/Logs/ihv/nextcloud-push-review/`.

## Setup

- The Nextcloud app password for `cilogon-415358` is in `~/.config/ihv/nextcloud-push.env` on
  the Mac (mode 600), since 05:12 UTC. A read-only listing of the account root worked.
- The client syncs `/Volumes/ihv-studio-ext/IHV/` with `/IHV` and
  `/Volumes/ihv-cenic-nvme/IHV-UPLOAD/` with `/IHV-UPLOAD`. Client 35.0.3, server 35.0.2.2,
  `moveToTrash=true`.
- The server reports 6.446 TiB used and no quota.

## Size comparison

`rclone check --size-only --combined` with the bisync excludes, 05:13 to 05:26 UTC. The
`IHV-UPLOAD` source was a read-only union of the NVMe and external `IHV-UPLOAD` trees.

| Share        | Same size | Only on the Mac | Only on the server | Different size |
| ------------ | --------- | --------------- | ------------------ | -------------- |
| `IHV-UPLOAD` | 507,794   | 0               | 0                  | 0              |
| `IHV`        | 370,517   | 0               | 0                  | 0              |

A symbolic link in `_reference/sensor-reference/dragino-OTA-Firmware/` is skipped, as rclone
does by default.

## Dry run of the push

`run-nextcloud-push.sh --dry-run --sync-now` from a staged payload, 05:27 to 05:40 UTC. It
compares size and modification time, as each daily sync will.

| Share        | Unchanged | Upload | Replace | Hold | Server-only |
| ------------ | --------- | ------ | ------- | ---- | ----------- |
| `IHV-UPLOAD` | 507,792   | 0      | 2       | 0    | 0           |
| `IHV`        | 370,515   | 0      | 2       | 0    | 0           |

Each replaced file has the same size and a different modification time. The first sync moves
the server copy into `IHV-PUSH-HOLD/<share>/<run stamp>/` and uploads the Mac copy:

- `IHV-UPLOAD/_reference/sensor-reference/SE0X-LS soil sensor quad/Photos/DR-SE-6P.jpg`
- `IHV-UPLOAD/_reference/sensor-reference/SE0X-LS soil sensor quad/Firmware/SE0X-LB v1.0/in865.bin`
- `IHV/SORTED/UGCS/Ca-Cc/2026-07-03/m3m/DJI_202607031423_008/DJI_20260703144056_0003_F_point519.MP4`
- `IHV/SORTED/UGCS/Ca-Cc/2026-07-03/m3m/DJI_202607031452_009/DJI_20260703145643_0001_D_point2.MP4`

## Cutover

1. Quit the Nextcloud client, and set `paused=true` on both of its folders.
2. Run `run-nextcloud-push.sh --sync-now` from the installed payload.
3. Install the agent with `storage/macos/install.sh --only-nextcloud-push`.
4. Deploy the watchdog `nextcloud-push` check.

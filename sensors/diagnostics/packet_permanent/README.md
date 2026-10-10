# Packet-permanent storage diagnostics

Use one complete payload for both storage checks. The `shadow` selector checks all selected
observations. The `renamed` selector checks only the exact DevEUI `a8404117585fd05d`. The
payload defaults to `shadow` when no selector is supplied.

Run the payload in an environment with the existing archive-service imports and credentials. It
uses `ARCHIVE_POSTGRES_DSN`, `CHIRPSTACK_CORE_POSTGRES_DSN`, and `ARCHIVE_THINGSBOARD_API_KEY`.
Send the complete file to Python on standard input.

```sh
python - shadow < sensors/diagnostics/packet_permanent/storage_verification_payload.py
python - renamed < sensors/diagnostics/packet_permanent/storage_verification_payload.py
```

The observation query uses a read-only transaction. The existing integration refresh then
writes current snapshots into the archive. Neither selector replays observations or changes
probe settings. A diagnostic invocation therefore requires the existing snapshot-write role.

Each successful result contains `dev_eui`, `name`, `counter`, and `stored`. Storage exceptions
produce error rows. The renamed mode also retains `http_status`, `configured_device_id`, and
`error_url`. Query, refresh, replay-conversion, and configuration failures propagate. Output is
one final JSON array in query order. An empty selection still refreshes integrations and prints
an empty array. No minimum result count or all-stored success assertion is added.

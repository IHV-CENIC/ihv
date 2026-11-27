# InfluxDB reverse reconciliation

The running bridge sends forward points to TimescaleDB. Its reverse history
scan returned HTTP 400 five times in the captured period. The server rejected
an empty Flux range. The deployed source hashes match the baseline files.

The regression test replayed a seven-day scan. The last two bounds fell in
the same UTC second. The bridge formatted both bounds as the same timestamp,
and the test rejected the query. The patch sets both bounds to whole seconds
before the scan. It retains all 28 adjacent six-hour windows. Both reviewers
approved the frozen diff.

The exact patched function generated one six-hour window in the running
bridge Pod. A read-only adapter sent its final two seconds to InfluxDB.
The server accepted the query and returned zero rows. The deployed container
still runs the older image. A full live reverse cycle remains pending.

The GitLab push dry run failed with macOS Keychain error `-25308`. Publish
through the `influx-runtime` CI job when write access returns. Confirm the
immutable digest, the forward watermark, and a complete reverse cycle after
rollout.

- [Live bridge log](live-reverse-log.txt)
- [Deployed source hashes](deployed-source-sha256.txt)
- [Regression before the patch](red.log)
- [Focused checks](green.log)
- [Bounded native read](native-probe.json)
- [Full validation](full-validation-gis.log)
- [GitLab write check](gitlab-write-dry-run.log)

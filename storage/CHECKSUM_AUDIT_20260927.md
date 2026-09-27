# First scheduled checksum audit

The Mac Studio started its first scheduled Sunday checksum audit at 2026-09-27 11:00:05 UTC
(04:00 local). Its state file said `running`. PID 34837 was still active at the live check. The
audit log showed an active `rclone check` after more than three hours. The scheduled run
started and wrote its state. Neither comparison had finished at this check.

At 2026-09-27 14:22:54 UTC, the archive watchdog reported `checksum-audit` as a separate,
healthy check with a running state. It also reported `nightly-upload` as healthy with
`status=ok`. The nightly upload state kept its 09:11:05 UTC completion time, before the audit
started. The states and watchdog checks are in
[the readback evidence](checksum-audit-2026-09-27-evidence.json), SHA-256
`e42a3912b9ebc92438a269a09de024170fa324a6e823673df7b46e9fede7fe1c`. The two alerts remained
separate at that check. The full watchdog report had other failed checks. The checksum audit
was still running.

When the audit finishes, check its final state and both `raw.txt` and `sorted.txt` under
`~/Library/Logs/ihv/checksum-audit/<UTC timestamp>/` on the Mac Studio. Check any differences
against writes that occurred during the audit before repair. Keep the nightly upload state and
alert separate.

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

The raw comparison finished at 2026-09-27 09:52:39 Pacific time after 5h52m33s. Its log reports
488,806 matching files, 3.092 TiB read, and zero differences. The complete `raw.txt` contains
488,806 `=` lines and no other result markers; its SHA-256 is
`573d4c65bcc02a77861b2b1ca2aef324d99500f619b1de94ce0ad6f6d70a4d73`. At 2026-09-27 17:40:49 UTC,
the audit state was still `running` while the sorted comparison proceeded. The growing
`sorted.txt` contained only `=` lines at that check, but is not a terminal result.

When the audit finishes, check its final state and `sorted.txt` under
`~/Library/Logs/ihv/checksum-audit/20260927T110006Z/` on the Mac Studio. Check any differences
against writes that occurred during the audit before repair. Keep the nightly upload state and
alert separate.

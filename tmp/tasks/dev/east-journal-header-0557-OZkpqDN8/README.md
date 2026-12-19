# East Dagster survey journal guard

The November 23 East backup receipt matched a zero-filled survey journal. The prior writer
could pass its checksum comparison when the source and destination both held those bytes. An
independent reader could pass the same receipt.

The writer now checks its frozen journal snapshot before it replaces the current East journal.
Dagster's JSON writer starts the object with an opening brace. Empty and zero-filled snapshots
fail this check. Rejection keeps the previous journal, receipt and success marker. The earlier
bulk-copy steps can still update other paths.

The independent reader checks the same byte when the receipt includes the journal. It keeps the
full checksum read and supports older bulk-only receipts. The byte check catches the recorded
corruption. It does not validate the full JSON structure.

Both fixtures reproduced a false success before the guard. The corrected commands passed 31
focused checks, both independent reviews, and the native shell controls. The running rclone
image accepted the live source and rejected zero and empty inputs. The existing handoff renders
the guarded reader with the exact receipt and expected count on the original read-only East
claim.

The writer CronJob passed server dry run with only its command changed. NRP denied the reader
fixture on account utilization. The 04:13 UTC writer and its watcher remain active under the
original template. Qualify the scheduled readback after admission and roll out the writer guard
after the current run.

- [Writer failure](red.log), [reader failure](red-reader.log), and
  [passing checks](green-final.log)
- [Native input check](native-applet.log) and [shell syntax check](native-syntax.log)
- [Reader plan control](readback-plan-control.json) and
  [admission result](readback-admission.err)
- [Writer plan control](writer-patch-control.json) and
  [writer admission result](writer-dry-run.json)

# Native scheduled mirror launcher

The cluster's CronJob controller started the scratch writer at 02:01 UTC on November 28.
The writer used the published mirror image from GitLab job 199708. It copied eight files
between two disposable East CephFS claims. It published its first assignment and a
binding with the native writer UID.

The operator copied the two immutable relay records from the writer Pod to a local
directory for this test. The maintained launcher checked the live Job and claim UIDs.
Its dry run and launch succeeded for one indexed reader per claim. Each reader
requested 500 millicores and 512 MiB. Both Jobs completed before the writer. Their
deadlines fit the writer's remaining time. The writer completed at 02:01:55 UTC on
`usra-sti-02.uah.edu`. A separate Job on `epic001.clemson.edu` mounted only the
destination, read-only. It verified all eight files through the exact writer receipt
and made zero writes. See the [native proof](launcher-proof.json).

All 55 focused tests passed. UID-guarded cleanup removed the eight disposable
objects and their Pods. The production schedules remain suspended while the original
seeds finish. A full production run must still qualify its launcher and readback.
See the [cleanup record](cleanup.json).

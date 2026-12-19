# Corrected East Dagster backup startup

Kubernetes created the original 04:13 UTC scheduled writer on November 27. Job
`db0c6357-b12c-443d-883d-40d360e78679` belongs to the original CronJob. The Job template and
deadline match the reviewed journal-inclusive writer. The owned Pod became Ready at 04:13:14
UTC on Fullerton.

The expected West source claim mounts read-only. The copy writes to the existing East
destination claim. At 04:19 UTC the original container was still running its source file-type
check. The watcher remains active for the same scheduled Job. It needs the terminal writer
receipt and an independent full East readback before the backup can be qualified.

- [Scheduled writer](east-dagster-scheduled-writer-start.json),
  [owned Pod](east-dagster-scheduled-writer-start-pod.json), and
  [source check](east-dagster-writer-stage-0420.txt)
- [Readback watcher](watch.log) and [handoff checks](README.md)

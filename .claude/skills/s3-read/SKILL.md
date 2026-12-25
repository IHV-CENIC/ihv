---
name: s3-read
description:
  Read the `ihv-cenic` bucket from inside the cluster with the read-only keys, for a task of
  IHV, coder, or mcp. List a prefix, read the metadata or the versions of an object, fetch a
  file, or fetch the failure bundles of a Job. Use when a task needs a fact from S3, such as a
  receipt, a backup, a bundle, a media listing, or the versions of a key.
---

# Read S3

Each read runs in a Pod of the cluster, which gets the S3 keys from a Secret. Our computer
never holds the keys. Save each script and its output in `tmp/tasks/<area>/<task>/`, with times
in UTC. The tools live in the IHV checkout: run them from there, also for a task of `coder` or
`mcp`, which sit beside it. Pick the tool by the read:

| Read                                                            | Tool                                                          |
| --------------------------------------------------------------- | ------------------------------------------------------------- |
| The failure bundles of a Job, or of the Jobs of a CronJob       | `python3 -m k8s.failure_logging.read_bundles`                 |
| A listing, the metadata or the versions of an object, or a file | `python3 -m k8s.jobs.reader_pod` with `--profile rclone --s3` |

Set `NRP_CONTEXT` to the approved context. Use the tenant account and the namespace of the
reader. Check Cluster access in `k8s/README.md`. Stop on a denial. Keep the start receipts
`context.json` and `created.json` in the original reader folder.

Review the exact reader Pod, pinned image, resources, deadline and read-only Secret references.
The reader checks the manifest locally and runs a server dry run before creation. Resolve
blockers and server warnings before proceeding. An approved read gives no write access.

## Steps

1. **Start.** Run
   `python3 -m k8s.jobs.reader_pod start NAME --profile rclone --s3 --ttl 30m --out FOLDER/reader`.
   `--s3` alone gives the keys of `s3-readonly-credentials`, which only read. Done when it
   prints that the Pod runs.
2. **Read.** Write a short `sh` script in `FOLDER`, and run
   `python3 -m k8s.jobs.reader_pod exec NAME --out FOLDER/reader --script FOLDER/read.sh > FOLDER/read.out`.
   The remote is `s3:` and the bucket is `ihv-cenic`:
   - `rclone lsf --format pst --separator ';' -R --files-only s3:ihv-cenic/PREFIX/` lists the
     path, size, and time of each object.
   - `rclone lsjson -M --stat s3:ihv-cenic/KEY` gives the metadata of one object.
   - `rclone lsf --s3-versions -R --files-only s3:ihv-cenic/PREFIX/` adds each older version.
     Its name has `-vYYYY-MM-DD-HHMMSS-mmm` before the extension.
   - `rclone cat --count 4096 s3:ihv-cenic/KEY` prints the start of a text object.

   Done when the output file holds the answer.

3. **Fetch.** For a file, copy it in the Pod with `rclone copyto s3:ihv-cenic/KEY /tmp/NAME`,
   then run
   `python3 -m k8s.jobs.reader_pod fetch NAME --out FOLDER/reader /tmp/NAME FOLDER/NAME`. Done
   when it prints `Fetched` with the size and the SHA-256, which it prints only when both
   agree.
4. **Stop.** Run `python3 -m k8s.jobs.reader_pod stop NAME --out FOLDER/reader`. Done when it
   confirms deletion or absence. Stop an accepted reader even after a timeout or interruption.
   Check the context, namespace and accepted UID first. Leave a replacement Pod untouched.
   Report an uncertain create or unconfirmed cleanup. Preserve existing local files. Retry into
   a fresh path after checking the reader.

For bundles, run `read_bundles` with `--job` or with `--cronjob` and `--since`, in place of
steps 1 to 4. It starts and stops its own reader.

## Rules

- This skill reads only. Route an approved write to a separate task. Never give this reader
  write keys.
- A delete or an overwrite in S3 follows the section Deleting data of `storage/README.md`, with
  our approval of each object. Never delete a named version.
- Keep the keys in the Pod. Never copy a Secret value to our computer or into a script.
- `exec` prints the output of the script through the redaction of `common.io.redaction`. Write
  a large listing to a file in the Pod, and fetch the file.

## Gotchas

- The top-level prefixes include `IHV/` for media, `_logs/job/` for failure bundles,
  `_backups/` for archives and their receipts, `_recovery/`, and `_splat/`.
- Without `--s3-versions`, rclone shows only the current version of each key. The bucket keeps
  each older version.
- `rclone lsf` exits 3 when the folder does not exist.
- The default reader requests 500m and 1Gi. These fit the separate CPU and memory exemptions.
  The reader requests no GPU. Check actual use when changing its size.

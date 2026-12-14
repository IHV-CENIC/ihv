# Sixth simplify pass follow-ups (December 13)

We approved the four decisions that the sixth pass left open. The pass plan is
[simplify-pass-1213](../simplify-pass-1213/README.md).

## Steps

1. [x] Delete `install_urllib3_service_account_ssl_context`, its marker, and its test. No
   caller remains in this repository or in the mcp repository.
2. [ ] Split `storage/scripts` into subfolders by role. Update the Mac installer and runner,
   the image source lists, the manifests, the docs, and the tests.
3. [ ] Split the sensor-notebook modules out of the `sensors/influxdb` root. Keep the imports
   that generated notebooks use working, or regenerate the notebooks in the repository.
4. [ ] Build, smoke-test, pin, and apply each image with changed code, one image for each
   push. Send the Splat session the live Dagster digest.
5. [ ] Reinstall the Mac bundles: the monitor, the ChirpStack watchdog, and the nightly
   upload bundle if `storage/scripts` moves.

The alert-audit-backup image waits for the December 14 backup check, so it builds last.

## Images to build

| Image | Reason |
| --- | --- |
| Dagster | Pass slices 1 and 2, the Splat commit `22aacc6b`, step 1, step 2 |
| sorter | Pass slice 2 |
| collectors and reconciliation | Pass slices 3 and 7 |
| failure-runtime | Pass slices 4 and 5, step 1 |
| s3-mirror | Pass slices 4, 5, 9, and 10 |
| CVAT semantic launcher | Pass slice 8 |
| operations | Step 1, step 2 if it moves operations scripts |
| sensor ingestion (`Dockerfile.python`) | Step 1 |
| alert-audit-backup | Pass slices 4 and 5, last, after the December 14 check |

## Progress

- Step 1: the focused `tests/k8s/runtime` run passed (33 tests).

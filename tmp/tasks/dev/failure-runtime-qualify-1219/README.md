# Qualify runtime `9d9ef59e`, December 19

Pipeline 98822 (commit `312cda6d8`, GitLab job 211890) built
`ihv-failure-runtime@sha256:9d9ef59e399a1d05fff93269e2bb7fe183479a7ae824b3a25f61a8e29b6ed8ce`.
It holds slices 10 and 18 of the eighth simplify pass: the alert capture writes `events.json`
through `write_job_events`, and the alert archive and the sweeper write bundle files through
`write_bundle_file`. Times are UTC.

## Probes

The probes repeat the [`0421e1c4` qualification](../failure-runtime-qualify-1217/README.md)
with the same scripts and templates. The digest probe takes the node exclusions of the current
manifest.

| Probe                                                    | Time                 | Result                                                                                                                                                                                                                                                     |
| -------------------------------------------------------- | -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| rclone wrapper, `keys-probe-rclone-9d9e-0624`            | 06:25:47 to 06:26:00 | The command got `TERM` at 06:25:58. The delete took 6 seconds. Bundle `20261219T062547Z/` holds the same four files with the same sizes as on December 17. [Log](wrapper-probe/rclone-9d9e-log.txt) and [readback](wrapper-probe/rclone-9d9e-readback.txt) |
| Python wrapper, `keys-probe-python-9d9e-0626`            | 06:26:57 to 06:27:12 | The command got `TERM` at 06:27:07. The delete took 8 seconds. Bundle `20261219T062711Z/` holds the same four files with the same sizes as on December 17. [Log](wrapper-probe/python-9d9e-log.txt) and [readback](wrapper-probe/python-9d9e-readback.txt) |
| Digest, Job `ihv-digest-probe-0627` in `nrp-thingsboard` | 06:27                | The first line is `SMTP alerting suppressed; FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled.` The render had 40 rows, and the normal run returned 0. No message went out. [Job](ihv-digest-probe-0627.yaml) and [log](ihv-digest-probe-0627.log)          |

Each probe disabled every alert channel: `SEND_FAILURE_ALERTS=0`,
`FAILURE_ALERT_NOTIFICATIONS_ENABLED=0`, and blank Slack and webhook URLs. The digest probe
also dropped the SMTP and Slack Secrets and kept its state in a file in its own Pod.

We applied the consumers at 06:16 UTC, before these probes ran. Between 06:16 and 06:22 UTC, 9
Jobs of these consumers ran on the new build and succeeded. None failed. One of them was the
failed Job archive, which runs the sweeper. It found no new failure, so it wrote no bundle. The
two wrapper probes wrote bundles.

## Result

`9d9ef59e` qualifies for all consumers, so `QUALIFIED_RUNTIME_IMAGE` in
`tests/k8s/images/test_failure_runtime_images.py` names it.

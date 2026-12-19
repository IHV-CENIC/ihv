# Qualify runtime `0421e1c4`, December 17

Pipeline 98265 (commit `881ea3f5`, GitLab job 211036) built
`ihv-failure-runtime@sha256:0421e1c4c6b23d85419369482e327662f966e53a5edef1f705693593d3a06e88`.
Its input hash `29e3ff7c51be` still matches `main` on December 17, and its source changes do
not reach the image. Times are UTC.

## Probes

The probes repeat the [`498566eb` qualification](../failure-runtime-qualify-1212/README.md)
with the same scripts and templates.

| Probe                                                    | Time                 | Result                                                                                                                                                                                                                                                      |
| -------------------------------------------------------- | -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| rclone wrapper, `keys-probe-rclone-0421-1543`            | 15:43:50 to 15:44:11 | The command got `TERM` at 15:44:01. The delete took 7 seconds. Bundle `20261217T154350Z/` holds the same four files with the same sizes as on December 12. [Log](wrapper-probe/rclone-0421-log.txt) and [readback](wrapper-probe/rclone-0421-readback.txt)  |
| Python wrapper, `keys-probe-python-0421-1544`            | 15:44:30 to 15:45:00 | The command got `TERM` at 15:44:40. The delete took 10 seconds. Bundle `20261217T154446Z/` holds the same four files with the same sizes as on December 12. [Log](wrapper-probe/python-0421-log.txt) and [readback](wrapper-probe/python-0421-readback.txt) |
| Digest, Job `ihv-digest-probe-1545` in `nrp-thingsboard` | 15:45                | The first line is `SMTP alerting suppressed; FAILURE_ALERT_NOTIFICATIONS_ENABLED is disabled.` The render had 67 rows, and the normal run returned 0. No message went out. [Job](ihv-digest-probe-1545.yaml) and [log](ihv-digest-probe-1545.log)           |

Each probe disabled every alert channel: `SEND_FAILURE_ALERTS=0`,
`FAILURE_ALERT_NOTIFICATIONS_ENABLED=0`, and blank Slack and webhook URLs. The digest probe
also dropped the SMTP and Slack Secrets and kept its state in a file in its own Pod.

We applied the 41 consumers at 15:38 UTC, before these probes ran. The build has no source
change, and every probe passed, so the consumers stay on `0421e1c4`.

## Result

`0421e1c4` qualifies for all consumers.

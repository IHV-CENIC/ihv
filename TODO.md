# IHV - TODO Tasklist

\***\*AVOID TERMINAL COMMANDS >1024 BYTES OR PTY HOST MAY CRASH\*\***

\*\*\*\*WRITE REUSABLE DEV SCRIPTS TO TMP/ INSTEAD OF PASTING TO CONSOLE\*\*

\*\*\*\*SPLIT FILE EDITS INTO DISCRETE STEPS TO AVOID ERRORS\*\*

\*\*\*\*IF ERRORS AFTER EDITS, PREFER INCREMENTAL FIXES OVER LARGE ONES\*\*

\*\*\*\*NEVER USE SLEEP/WAIT COMMANDS >60 SECONDS\*\*

\*\*\*\*DON'T BE LAZY!\*\*

## Pending Tasks

- thingsboard/chirpstack - matric sensor parsing; earthquake sensor; co2 6 transmit rate;
  EM300-DI pulse counter; add uv sensor to thingsboard from chirpstack;

- [x] audit tmp/ for code/artifacts that should be promoted to to appropriate subfolders and
      documented in their relevant README; delete any orphaned or one-off code/artifacts that
      are no longer needed; ensure that all promoted files have clear docstrings and usage
      instructions, and that they are well-organized within their directories for easy
      discovery and reuse; this will help maintain a clean and efficient codebase, making it
      easier for developers to find and use helpful utilities without cluttering the tmp/
      directory with long-term scripts; the goal is to clear out the tmp/ directory while
      preserving and promoting any valuable code or artifacts to their proper places in the
      project structure.

- [x] add explicit alerting on failed `jhub-hub-restart` Jobs
  - [x] move SMTP alerting into the shared failure-logging wrappers, then enable it via
        env/Secret on each CronJob
    - June 18, 2026: added `scripts/send_k8s_failure_alert.py`, wired the bash, Python, and
      rclone failure wrappers to call it on nonzero exits, regenerated and applied the
      `k8s-failure-logging-scripts` ConfigMap, and mounted the optional
      `jhub-hub-restart-email` Secret into every live scheduled job.
    - June 18, 2026: validated the shared wrapper path with a temporary
      `shared-failure-alert-validation` Job. The wrapped command failed as expected and the
      wrapper logged `Failure alert sent`, then the temporary Job and manifest were removed.
  - [x] wire SMTP-backed failure emails into `notebooks/k8s/jhub-hub-restart.yaml`
  - [x] add `notebooks/k8s/jhub-hub-restart-email.secret.yaml.example` as the SMTP secret
        scaffold
  - [x] create the live `jhub-hub-restart-email` Secret in `ihv-cenic` so failure emails can
        actually deliver
    - [x] use gmail smtp
          (<https://support.google.com/mail/answer/7104828?authuser=1&hl=en&authuser=1&visit_id=639165365945577678-3283440627&rd=1>)
          and the GMAIL_USER and GMAIL_PASS vars in `.env` for credentials; send alerts to
          ALERT_RCPT in .env (comma-separated email list)
      - June 18, 2026: created the live `jhub-hub-restart-email` Secret in `ihv-cenic` from
        `.env` with Gmail SMTP host/port/security defaults, `GMAIL_USER`/`GMAIL_PASS` for
        authentication, `GMAIL_USER` as the sender, and `ALERT_RCPT` as the comma-separated
        recipient list.
      - June 18, 2026: applied `notebooks/k8s/jhub-hub-restart.yaml` so the CronJob reads
        `ALERT_EMAIL_TO` from the Secret instead of a hardcoded recipient. A temporary
        validation Job reached Gmail SMTP but failed authentication with
        `535 5.7.8 Username and Password not accepted`; replace `.env` `GMAIL_PASS` with a
        valid Gmail app password, reapply the Secret, and rerun the validation before marking
        delivery complete.
      - June 18, 2026: refreshed the live Secret after replacing `GMAIL_PASS` with a Gmail app
        password. The temporary `jhub-hub-restart-email-validation` Job completed and logged
        `validation email sent`, confirming the Secret can deliver alerts to the configured
        recipient list.

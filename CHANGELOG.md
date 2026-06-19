# Changelog

## 2026-06-19

- Moved the current-pod owner lookup `kubectl` fake into the shared failure-log kubectl test
  support module.

- Centralized wrapped-command failure-log helper argv expectations across Python and shell
  wrapper tests.

- Split persisted failure-log `kubectl` fakes out of the fake S3 harness support module.

- Centralized persisted failure-log bundle content and reported-S3-URI assertions in the fake
  S3 test harness.

- Replaced the wide controller failure-log fake helper signature with a typed scenario config.

- Consolidated controller `kubectl` fakes for S3 failure-log persistence regression tests.

## 2026-06-18

- Split fake S3 failure-log persistence helpers out of the generic failure-logging command test
  support module.

- Removed leftover manual `PATH` wiring from the Kubernetes wrapper failure-logging tests.

- Added a usage example for `setup_shell_arg_logger_harness()` when staging `PATH`-discovered
  command doubles.

- Documented the failure-logging test harness ownership for fake command `PATH` setup.

- Consolidated repeated rclone wrapper fake-bin and `PATH` setup into the shell logger harness.

- Documented the composable failure-logging test harness environment used by wrapped-command
  SMTP alert doubles.

- Reused the generic logged-command harness for wrapped-command SMTP alert test doubles.

- Expanded the logged-command failure-logging test harness docstrings to document environment
  merging and recorded-argument behavior.

- Consolidated repeated logged-command helper setup across the failure-logging wrapper tests.

- Expanded Google-style docstrings for the Python-native Kubernetes failure-log capture helper.

- Consolidated repeated wrapped-command fake SMTP alert setup into the failure-logging test
  support helper.

- Documented the failure-logging regression test coverage and support-helper ownership in the
  test suite README.

- Split failure-log-specific test fakes and alert expectations out of the generic shell-script
  test support helper.

- Expanded shared shell-script test helper docstrings for command doubles, fake S3 paths, and
  wrapped-command alert expectations.

- Consolidated repeated wrapped-command failure-alert expectations across the Python, rclone,
  and shell wrapper regression tests.

- Documented the shared shell-script failure-log test harness, including fake S3 bundle
  assertions and the reusable job `kubectl` fake.

- Consolidated duplicated fake `kubectl` setup and single-bundle assertions for job failure-log
  tests into the shared shell-script test support helpers.

- Documented the split failure-logging wrapper families, Python-native upload helper, and
  shared object-prefix rules in the local failure-logging guides and helper docstrings.

- Resolved the Python failure-log wrapper target once per wrapped command and reused the shared
  wrapped-command reason helper across metadata, persistence, and SMTP alert paths.

- Centralized shell failure-log S3 object-prefix construction in the shared path helper so the
  AWS and rclone bundle writers use one slug/prefix implementation.

- Split Python-native failure-log S3 upload settings and SigV4 upload ownership into
  `failure_log_upload.py`, keeping the capture script below the simplify line-count threshold.

- Removed the unused generic shell failure-alert helper layer now that the wrappers only use
  the wrapped-command alert path.

- Moved the shell wrappers' standard wrapped-command failure reason and alert shape into the
  shared failure-logging helper.

- Consolidated repeated failure-wrapper Python argv loggers into the shared shell-script test
  support helper.

- Consolidated shell SMTP failure-alert invocation into the shared failure-logging path helper
  and regenerated the Kubernetes failure-logging ConfigMap manifest.

- Documented the `tmp/` scratch promotion policy, clarified the root README pointer, and
  cleared ignored one-off artifacts from the scratch workspace.

- Investigated the `shared-failure-alert-validation` email alert and confirmed it came from the
  intentional temporary shared-wrapper SMTP validation Job, with no lingering validation Job,
  matching Pod, or current failed Job count left in `ihv-cenic`.

- Moved scheduled-job SMTP alerts into the shared Kubernetes failure-logging wrappers, mounted
  the optional Gmail alert Secret into every live CronJob, regenerated/applied the failure
  logging ConfigMap, and validated delivery with a temporary shared-wrapper failure Job.

- Wired `jhub-hub-restart` failure emails to the live Gmail-backed `jhub-hub-restart-email`
  Secret, applied the CronJob recipient-list change, refreshed the Secret after replacing the
  Gmail app password, and validated delivery with a temporary in-cluster SMTP Job.

## 2026-06-17

- Created CHANGELOG.md.bak and moved all previous changelog entries into it. CHANGELOG.md will
  continue as the primary source for tracking changes, while the backup file preserves
  historical context.

- [ ] deleted splat/CHANGELOG.md and moved contents to CHANGELOG.md.bak; there should only be
      the single project-level CHANGELOG.md moving forward for all components and subfolders,
      to avoid fragmentation and ensure a single source of truth for change history.

# Changelog

## 2026-06-18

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

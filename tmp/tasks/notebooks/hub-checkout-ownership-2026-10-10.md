# Hub checkout permission repair

Status: complete.

The saved `/home/jovyan/ihv` checkout belonged to UID 0 and group 100, with no group write
permission. The Hub terminal runs as UID 1000 and group 100. A trust exception alone would not
permit fetch or checkout writes.

Enabled group write permission on files and directories within this checkout only. A temporary
Job used UID 0 with all capabilities dropped and privilege escalation disabled. It mounted the
user's existing PVC and used Pod affinity to the user's server. It changed no other home paths.
The completed Job was deleted with its UID as a precondition.

Added the exact `/home/jovyan/ihv` path to the user's global Git `safe.directory` list. No
wildcard exception was added. The repository directory stayed in place.

Fetch revealed that upstream main had been force-updated from
`78ba12c2ef83a37a03fec0d27b0023bedd2cfca5` to `7579b94e440ee4442e02dc59c7f4d12b0a201d3c`.
Before aligning the local branch, verified that HEAD equalled `origin/main@{1}`, the checkout
was clean, and no ignored files conflicted with the incoming tracked tree. Reset main to
origin/main, then verified that another `git pull --ff-only` succeeded with
`Already up to date.` The final working tree is clean.

The user declined a backup. No checkout backup was created. An initial user-owned temporary
copy was removed after success. The original plan to move the root-owned checkout was abandoned
after the filesystem rejected a cross-parent directory rename. No move completed. An attempted
sudo check confirmed that the server's no-new-privileges setting prevents sudo. The setting was
retained.

Evidence is in `tmp/tasks/notebooks/hub-checkout-ownership-2026-10-10/`. The final outcome is
recorded in `update-result.json`. No repository tests were needed for the permission and Git
update checks. No deployment or Hub restart occurred.

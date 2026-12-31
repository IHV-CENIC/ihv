# Git

How we commit and push in IHV. [TESTING.md](TESTING.md) lists the checks to run before a push.
The sibling `mcp` and `coder` repositories, at `../mcp` and `../coder`, use the same rules.
Their CI differs, as [Push](#push) shows.

## Branch and remote

We commit and push straight to `main`. Read `REMOTE=$(git config --get branch.main.remote)` in
each checkout. Check its fetch URL against the expected NRP project, such as
`https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git`. Check every destination with
`git remote get-url --push --all "$REMOTE"`. Redact credentials before display. Stop if the
remote is missing or local, or a destination lacks authorization. A single remote can push to
both GitLab and GitHub. Use a verified single URL when only one destination has approval.
Mirrors can have different tips. A local commit does not authorize a push.

Check each approved URL separately. Another session can replace `FETCH_HEAD`. Fetch the tip
into a new ref for this check. Stop on any error.

```bash
set -eu
CHECK_REF=refs/ihv-review/$(uuidgen)
git fetch -q --no-tags --no-write-fetch-head "$URL" "refs/heads/main:$CHECK_REF"
TIP=$(git rev-parse --verify "$CHECK_REF")
git update-ref -d "$CHECK_REF" "$TIP"
git merge-base --is-ancestor "$TIP" "$REV"
git log --oneline "$TIP..$REV"
```

Review every outgoing commit for that URL. Stop for a missing branch, divergence or an
unapproved commit. Check the tip again before pushing. If it moved, repeat the review.

## What Git tracks

- A tracked file is ours. Lint and format read every tracked file, as the README section on
  [common commands](README.md#common-commands) explains.
- `.gitignore` keeps local output out of Git, such as environments, dependencies, and runtime
  data. It also ignores `tmp/`. Task records, logs, and captures in `tmp/` stay local, as
  [dev/TEMPORARY_FILES.md](dev/TEMPORARY_FILES.md) says. Do not track a file there with
  `git add -f`. `tests/dev/test_project_layout.py` fails when Git tracks a file under `tmp/`.
- `.gitattributes` marks imported files with `ihv-lint-exclude`. Lint and format skip a marked
  file. Git skips whitespace checks on `.patch` files.
- Do not commit secrets, such as `.env` files, credentials, kubeconfigs, or tokens. See
  [SECURITY.md](SECURITY.md).

## One commit for each task

1. Put each completed task in one commit. The commit holds the code, the tests, and the
   records: the `TODO.md` status and a `CHANGELOG.md` entry. The task record under `tmp/tasks/`
   stays local. Before the commit, move reusable code and durable evidence out of `tmp/`, as
   the [promotion rules](dev/TEMPORARY_FILES.md#promotion) say.
2. Write the subject as one sentence in the imperative mood that states the result, without a
   final period. An example is `Keep held-file times when a hold folder cannot be listed`.
3. Add a body only when the reason is not clear from the subject and the records.
4. End a commit that an agent writes with that agent's `Co-Authored-By:` line.
5. Include changes that a person staged in the next commit and push. Do not hold them back.

## Shared checkout

Several sessions work in the main checkout at the same time. They commit, push, and stage files
while we work. Keep their work safe:

- Do the work in a separate worktree, made with
  `git worktree add --detach <path> "$REMOTE/main"`. Or commit from a private index with
  `python3 -m dev.tools.shared_commit`. It stages our whole paths, and only our hunks of
  `TODO.md` and `CHANGELOG.md`, in a private index. It runs the pre-commit hook, commits, and
  moves `main` with a compare-and-swap. It updates only the entries of the shared index that no
  other session staged, and moves a stale entry of an earlier commit forward. For example:

  ```sh
  python3 -m dev.tools.shared_commit -F message.txt --path dev/tools/x.py \
    --hunks 'TODO.md=Stop tmp/ from filling up' --hunks 'CHANGELOG.md=dev.tools.x'
  ```

  `--hunks FILE=TEXT` takes each hunk whose changed lines contain the text, also across line
  breaks. A hunk can join our lines to an adjacent change of another session. So it refuses a
  hunk when the side without the text holds more whole paragraphs than the side with it. Name a
  text of those lines when they are ours too. Add `--dry-run` to see the hunks that it takes
  and the hunks that it leaves. When it stops because another session moved `main`, run it
  again.

- Do not use `git stash`. It also takes the changes of other sessions.
- Do not reset, restore, or check out files that we did not change.

## Remove a worktree or a clone

A worktree or a clone can hold work that Git holds nowhere else. Before we delete one, we check
these facts:

- `git status --porcelain --ignored` lists no change, and no untracked or ignored file other
  than caches, links, and operating system files.
- `git for-each-ref --contains HEAD refs/heads refs/remotes` prints a branch or a remote
  branch, so that no commit on a detached `HEAD` is lost.
- `git worktree list --porcelain` shows no `locked` line for it.
- In a clone, `git log --branches --not --remotes` and `git stash list` print nothing. A
  worktree shares its branches and stashes with the main checkout.

A cleanup keeps each bare repository for a check by hand, because it can hold the only copy of
pushed commits. Remove a worktree with `git worktree remove <path>`. It refuses changes,
untracked files, and a lock, but it deletes ignored files without a check. When the folder is
already gone, the same command removes only the record of that worktree. Our
[rules for deleting data](storage/README.md#deleting-data) apply too.

## Before a push

1. Commit first. The contract tests read tracked files, so they skip a file that Git does not
   track yet.
2. Run `make lint`. It includes the Mypy type gate, which the tests do not run.
3. Run the tests that [TESTING.md](TESTING.md#which-checks-to-run) names for the change.

Run steps 2 and 3 on the commit itself with
`python3 -m dev.tools.check_commit --commit "$REV" lint test`. Add the other targets that the
change needs, such as `test-dagster`. The command checks a clean worktree of the commit, so an
untracked file or an edit of another session cannot make a check pass. It links our environment
folders into the worktree, writes each log below `tmp/check-commit/`, and removes the worktree.

## Push

- Push with `git push "$REMOTE" "${REV}:refs/heads/main"` with the checked commit SHA in `REV`.
  Each push to `main` starts a pipeline in `.gitlab-ci.yml` on the project runner. Its
  `lint-build`, `test`, and `titiler-cases` jobs run the gate of [TESTING.md](TESTING.md) on
  Linux. GitLab emails the pusher when a job fails. The pipeline starts after the push, so it
  does not stop a bad commit from reaching `main`. Fix a failure with a new commit.
- Follow the pipeline with `python3 -m dev.tools.pipeline wait --commit <hash>` in the
  background. Give the commit that we pushed, because `HEAD` can be a local commit of another
  session. Add `--save-dir DIR` to keep the trace of a failed job, and `--image <name>` to wait
  for a publish job and print its digest. The docstring of `dev/tools/pipeline.py` lists the
  exit statuses.
- A push publishes no image unless it names one. To publish one image, push with
  `git push -o ci.variable="REVIEW_IMAGE_FILTER=<name>" "$REMOTE" "${REV}:refs/heads/main"`.
  The name is the `REVIEW_IMAGE` matrix name in `.gitlab-ci.yml`, such as `dagster`. A name
  that is not in the matrix publishes nothing. To publish each catalog image, start a pipeline
  on `main` from the Run pipeline form. Content tags decide which images need a build. After
  the publish job, `python3 -m dev.tools.pipeline digest --pipeline ID` prints the image with
  its digest. [k8s/README.md](k8s/README.md) explains the pipeline.
- A newer pipeline on `main` cancels only the check jobs of an older one. A requested image
  publish runs to the end, also while it waits for the `review-image-builds` resource group, so
  the push route above is enough when other sessions push after us.
- Do not push with `-o ci.skip`. It skips the checks too.
- A push can carry the committed work of other sessions on `main`. That is expected.
- When the push fails because `$REMOTE/main` moved, fetch it, rebase our commit onto it, run
  the checks again, and push.
- An `mcp` pipeline starts only from the Run pipeline form or the pipeline API, so an `mcp`
  push builds nothing. `coder` has no CI.

## After a push

1. Fast-forward the main checkout with `git merge --ff-only "$REMOTE/main"`, when it has no
   changes that conflict.
2. Fast-forward the Mac Studio clone at `/Users/ihv/ihv`:
   `ssh ihv-mac-studio 'cd ~/ihv && r=$(git config --get branch.main.remote) && GIT_TERMINAL_PROMPT=0 git fetch -q "$r" && git merge --ff-only "$r/main"'`.
   That clone stays on `main`. If it has local changes or cannot fast-forward, stop and report.
   Never reset it. No LaunchAgent or CI runner reads that clone, so the update changes no
   running code.

## Hooks

`make install-git-hooks` sets `core.hooksPath` to `.githooks` for the clone. The `pre-commit`
hook runs two checks on the staged files:

- `dev.checks.check_restored_files` stops a staged new file whose bytes an earlier commit
  removed. On December 20 and 30 a bulk commit added two untracked CVAT files that a refactor
  had removed, and both broke the checks. Remove the stale copy. To commit a restore that we
  want, set `IHV_ALLOW_RESTORED_FILES=1`.
- `k8s.dev.check_k8s_resource_ratio` reads the staged `*.yaml` and `*.yml` files and stops a
  manifest with a request/limit ratio violation. Fix the manifest.

Do not skip the hook with `--no-verify`. `dev.tools.shared_commit` runs the hook on its private
index. A plain `git commit-tree` does not run it, so `make lint` and the CI `lint-build` job
also run the ratio check on each maintained manifest.

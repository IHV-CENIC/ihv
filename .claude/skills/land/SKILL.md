---
name: land
description:
  Land a change in a shared checkout of IHV, coder, or mcp. Commit our paths and record hunks
  from a private index, check the commit, push to main, follow its pipeline, and fast-forward
  the Mac Studio clone. Use for every commit or push in these repositories, and when a check or
  pipeline fails after a push.
---

# Land a change

Other sessions edit, stage, commit, and push in these checkouts at the same time. Each step
keeps their work out of our commit. Treat a local commit as published: the next push of any
session carries it to `origin/main`.

Our repositories IHV, `coder`, and `mcp` sit side by side, and the IHV checkout holds the
tools. The steps are for IHV. The section coder and mcp gives each difference for the other
two.

## Steps

1. **Scope.** List our changed paths, and a text that marks each of our hunks in `TODO.md` and
   `CHANGELOG.md`. Git tracks nothing under `tmp/`, so code that a task needs again moves to
   its owner first, as the section Promotion of `dev/TEMPORARY_FILES.md` says. Done when each
   listed path and hunk is ours.
2. **Format.** Run `.venv/bin/ruff format` on our Python, and
   `./node_modules/.bin/prettier --write` on our Markdown and YAML. In a file that another
   session also edits, first confirm that Prettier changes only our lines:
   `./node_modules/.bin/prettier FILE | diff FILE -`. Done when `ruff check` and
   `prettier --check` pass on our paths.
3. **Commit.** Run
   `python3 -m dev.tools.shared_commit -F MESSAGE --path PATH --hunks 'TODO.md=TEXT' --dry-run`
   with one `--path` for each path and one `--hunks` for each record. Read the hunks that it
   takes and leaves, then run it without `--dry-run`. Exit status 2 means that another session
   moved `main`: run it again. Done when it prints `committed <hash> on main`.
4. **Check.** Run `python3 -m dev.tools.check_commit lint test`. Add the targets that the
   section Which checks to run of `TESTING.md` names for the change, such as `test-dagster`.
   Done when each target prints `rc=0`. Fix a failure in a new commit, and check that commit.
5. **Push.** Run `git fetch -q origin` and `git log --oneline origin/main..HEAD` to see what
   the push carries. Commits of other sessions can ride along. Push with
   `git push origin HEAD:refs/heads/main`. To publish an image, add
   `-o ci.variable="REVIEW_IMAGE_FILTER=<name>"` with the matrix name from `.gitlab-ci.yml`,
   such as `dagster`. Done when Git prints `<old>..<new>  HEAD -> main`.
6. **Pipeline.** Run `python3 -m dev.tools.pipeline wait --commit <hash> --save-dir DIR` in the
   background, with `--image <name>` when the push publishes an image. The check jobs follow
   the newest pipeline on `main` that holds our commit, because a newer push cancels the check
   jobs of an older pipeline. A publish job stays in the pipeline of our push. Done when it
   exits 0: the `lint`, `build`, `test`, and `titiler-cases` jobs passed, and each image line
   shows its digest. For the other exit statuses:
   - 1: a job still runs at the timeout, or no pipeline holds the commit yet. Run it again.
   - 2: it prints the end of the failed trace and keeps the whole trace in DIR. Fix the failure
     with a new commit, from step 2.
   - 3: a job was canceled or waits for a manual start. Retry it with `glab ci retry <job id>`,
     or push again.
   - 4: GitLab cannot be read. Read the error line, and run it again when `glab` can read.
7. **Mac Studio.** Run
   `ssh ihv-mac-studio 'cd ~/ihv && GIT_TERMINAL_PROMPT=0 git fetch -q origin && git merge --ff-only origin/main'`.
   Done when the clone holds our commit. When it cannot fast-forward, stop and report it. The
   clone stays on `main`.

## coder and mcp

Run each tool from the IHV checkout, `../ihv` from the other two. Each step keeps its done
condition:

- **Records.** `mcp` has a `TODO.md` and a `CHANGELOG.md`, and `coder` has a `CHANGELOG.md`.
- **Format.** Run the IHV `ruff format` and Prettier on our paths there. Prettier reads the
  settings of the repository of each file.
- **Commit.** Give `shared_commit` the option `--repo ../mcp` or `--repo ../coder`.
- **Check.** `check_commit` does not check these repositories yet. Run `make lint test` in the
  `mcp` checkout. `coder` has no `node_modules` or `.venv`, so give its `make lint test` the
  IHV tools: `PRETTIER=`, `MARKDOWNLINT=`, and `PYTHON=` with their paths in `../ihv`. A check
  in place also reads uncommitted edits, so first confirm that `git status` shows only ours.
- **Push.** Push from that checkout. A push to `mcp` starts no pipeline, and `coder` has no CI.
- **Pipeline and Mac Studio.** After an `mcp` publish that the skill `rollout` starts, run step
  6 with `--repo ../mcp` and `--image <name>`. Skip step 6 otherwise. Skip step 7: the Mac
  Studio holds only the IHV clone.

## Gotchas

- `set -e` has no effect in an inline Bash tool command. Chain dependent commands with `&&`.
- Prettier ignores `tmp/` and each path below `/private/tmp/`, also when the command names the
  file. Format a draft with `./node_modules/.bin/prettier --stdin-filepath TODO.md < DRAFT`.
- The contract tests and Mypy read tracked files only. A check before the commit can pass a
  file that it never read, so step 4 checks the commit.
- `git rev-parse --short A B` fails with "Needed a single revision". Give one revision to each
  call.
- The shared index can hold the staged entries of another session. `shared_commit` commits from
  a private index and keeps them. Keep their work in place: use `shared_commit` where a plain
  `git commit`, `git stash`, `git reset`, or `git restore` would take or drop it.
- Each push runs the checks on NRP. Push with them, without `-o ci.skip` or `--no-verify`.

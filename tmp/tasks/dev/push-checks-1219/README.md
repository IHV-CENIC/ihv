# Push checks on the NRP runner (December 19)

Goal: check each push to `main` on the server, as the test audit's first known risk asked. On
December 19 we chose to run lint, build, and the tests on our NRP GitLab runner on Linux, from
a new CI image. Image builds become on-demand, and we stop pushing with `ci.skip`.

## Design

- One runner. The existing `ihv-review-images` runner takes the check jobs. Its two changes are
  more allowed images and larger jobs. A second runner would need its own registration, Helm
  release, and node exclusion consumer, for no gain in isolation.
- No cluster access for push code. The check jobs select the `ihv-check-jobs` service account.
  No Role binds it, and the runner allows no other override. The jobs unset
  `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT`, so a test cannot find the cluster
  API. The publish jobs keep `ihv-image-builder`.
- The `ci-check` image (`k8s/ci/Dockerfile.ci-check`) holds the Linux toolchain of the gate:
  Python 3.14.7 with both environments, Node 26.7.0, PostgreSQL 18 with PostGIS 3.7, Nginx, and
  the pinned lint tools. `k8s/ci/prepare_check_checkout.sh` links the environments into the
  checkout, adds any requirement that a newer commit names, and runs `npm ci`.
- TiTiler. A CI Pod has no Docker. `make test` now runs `make test-main`, `make test-dagster`,
  and `make test-titiler`. The `test` job runs the first two, and the `titiler-cases` job runs
  the cases module in the pinned TiTiler image. No test is ignored or deselected.
- `plutil` exists only on macOS. `dev/checks/check_plist_files.py` parses the property-list
  templates with `plistlib` on each platform.

## Linux failures and repairs

We built the image for arm64 and ran the gate in it with 4 CPUs and 8 GiB of memory, as a
non-root user.

| Failure                                                         | Repair                                                                                     |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `nginx -t` could not create `/var/lib/nginx/body`               | The test config puts the temporary folders under the `-p` prefix, and Nginx logs to stderr |
| 5 STAC proxy tests and 2 frontend tests: the same Nginx folders | The same config, and `-e stderr` in the test server                                        |
| 2 COLMAP staging tests: `rsync` missing                         | The image installs `rsync`                                                                 |
| 3 image-build helper tests: Bash `pop_var_context`              | The `ci` user's home has no skeleton files, so a login shell runs no `~/.bash_logout`      |
| 2 upload receipt tests expected status 1; Dash exits 2          | The test requires a nonzero status when the upload passed                                  |
| 2 pin rule tests on the new Dockerfile                          | Pinned `GDAL_VERSION`, single-file `COPY`, and the shared exiftool step                    |

The helper tests run each snippet in a login shell (`bash -lc`). A login shell runs
`~/.bash_logout` when it exits, and `useradd --create-home` copied that file from `/etc/skel`.
After an `exit` inside a function, the logout file made Bash report
`pop_var_context: head of shell_variables not a function context` and exit 1. The EXIT trap
also could not call a function that uses `local`. Debian Bash 5.2 and patched Bash 5.3.20 both
fail with the file and pass without it. Our Mac home has no `~/.bash_logout`. The image now
creates the user with `--no-create-home` and an empty home, and it uses the Debian Bash.

`dev.checks.check_nginx_config.testable_nginx_options` now gives the `-e`, `-c`, and `-p`
options to the lint check and to the test server, so both keep the temporary folders in the
prefix.

The pin rule read each `-r` file with the parser for `==` constraint files. It now reads `-r`
files line by line and applies the rule's own test: each line names `==`, `>=`, or a file pin.
A script that runs from the checkout can install a tracked requirements file.

## Results

The last gate ran on December 19 and 20 Pacific, on commit A over the repairs `ae6484e3e` and
`bd7158e98`. The container ran on arm64 with 4 CPUs and 8 GiB of memory.

| Check               | Container                           | Mac          |
| ------------------- | ----------------------------------- | ------------ |
| Prepare script      | Exit 0, 21 s                        | Not used     |
| `make lint`         | Exit 0, 98 s                        | Exit 0, 68 s |
| `make build`        | Exit 0, 2 s                         | Exit 0, 2 s  |
| `make test-main`    | 9191 passed, 224 s                  | 9191 passed  |
| `make test-dagster` | 291 passed, 15 s                    | 291 passed   |
| TiTiler cases       | 7 passed, 3 s, in the TiTiler image | 7 passed     |

Two failures came from outside this work, and each has its own commit:

- Commit `88db1db3e` of another session added `service-01.nrp.mghpcc.org` to the registry.
  Three tests kept old copies of the host lists and failed on both platforms. Commit
  `ae6484e3e` makes them read the registry profiles.
- The first container lint found 9 Mypy errors that our Mac `.venv` hid: typed pika 1.5, PyJWT
  only through the `mcp` package, and the macOS `F_FULLFSYNC` constant. Commit `bd7158e98`
  repairs them, and our Mac environments now have pika 1.5.2.

## Rollout

- At 23:12 Pacific on December 19, pipeline 98973 published
  `ihv-ci-check@sha256:16d20a8887aab40e49fcee916f7f4d198d1486813087f4eb3ce5fbcfc56cd567` from
  commit `ded764ee6`. The native build took 18 minutes.
- We applied `k8s/ci/runner-rbac.yaml`. It created `ihv-check-jobs`, and the Role
  `ihv-image-runner` can read it. No RoleBinding names it.
- We paused runner 2458 and found no active CI job or native build. After a server dry-run,
  Helm revision 9 of `ihv-image-runner` went live at 23:17 with `limit = 4`, `concurrent = 4`,
  the check account, the three allowed images, and the 4 CPU and 8 GiB caps. The new manager
  was ready after its 90-second image pull, and we unpaused the runner.

## First pipelines

| Pipeline | Commit      | `lint` | `build` | `test`                     | `titiler-cases` |
| -------- | ----------- | ------ | ------- | -------------------------- | --------------- |
| 98978    | `374b9e1c3` | 417 s  | 210 s   | Failed, 2 of 9204 tests    | 239 s           |
| 98984    | `7a307312b` | 465 s  | 396 s   | 1156 s, 9207 and 291 tests | 79 s            |
| 99015    | `de63506d7` | 303 s  | 161 s   | Failed, 1 of 9224 tests    | 83 s            |

Pipeline 98978 failed two publish tests. GitLab sets `CI_PROJECT_ID` and `CI_JOB_ID` in each
job, so `NativeBuild.from_environment()` sent the tests down the native build path that they
did not fake. Commit `7a307312b` removes `CI`, `CI_*`, and `GITLAB_*` before each test, and the
main and Dagster suites passed on our Mac with those variables set.

Pipeline 98984 ran from 23:58 on December 19 to 00:18 on December 20 Pacific. Its main pytest
suite took 950 s with 4 workers, where the local container took 214 s. The `test` job used 19
of its 30 minutes.

Pipeline 99015 found a stale match in `same_file_contents`. `filecmp.cmp` caches its result by
size and modification time, and the test rewrote a file with the same size in the same
timestamp tick of the Linux node. The check now reads the bytes on each call, and the test
keeps the size and the time, so it fails on our Mac too when a cache answers.

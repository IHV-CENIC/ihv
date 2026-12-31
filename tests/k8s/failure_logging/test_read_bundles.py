"""Tests for the reader of failure bundles in S3."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest
import yaml

from common.io.kubectl import KubectlError
from k8s.failure_logging import read_bundles as rb
from tests.support.shell_script_test_support import write_executable

NOW = datetime(2026, 12, 24, 5, 0, tzinfo=UTC)
TOKEN = "glpat-abcdefghijklmnopqrst"
# A stub of rclone for the two scripts. It reads the remote tree from the folder $TREE, where
# each file stands for an S3 object, and it copies with cp.
STUB = r"""#!/bin/sh
echo "$*" >>"$TREE/calls"
verb=$1; shift
case "$verb" in
lsf)
    dirs=0; files=0; rules=
    while [ $# -gt 1 ]; do
        case "$1" in
        --dirs-only) dirs=1 ;;
        --files-only) files=1 ;;
        -R) ;;
        --filter-from) rules=$2; shift ;;
        --format|--separator) shift ;;
        esac
        shift
    done
    path="$TREE/${1#s3:}"
    [ -d "$path" ] || { echo "directory not found" >&2; exit 3; }
    if [ "$dirs" = 1 ]; then
        for entry in "$path"/*/; do basename "$entry" | sed 's|$|/|'; done
    elif [ -n "$rules" ]; then
        # Each rule "+ /JOB/**" keeps one top folder, as rclone's filter does.
        cd "$path" && sed -n 's|^+ /\(.*\)/\*\*$|\1|p' "$rules" |
            while read -r job; do [ -d "$job" ] && find "$job" -type f; done | sort |
            sed 's|$|;5;2026-12-24 02:35:14|'
    else
        cd "$path" && find . -type f | sed 's|^\./||' | sort |
            sed 's|$|;5;2026-12-24 02:35:14|'
    fi
    ;;
copy)
    [ "$1" = "--max-size" ] && shift 2
    mkdir -p "$2" && cp -R "$TREE/${1#s3:}/." "$2/"
    ;;
*) exit 9 ;;
esac
"""


@pytest.fixture
def rclone(tmp_path: Path) -> dict[str, str]:
    """Return an environment whose ``rclone`` is the stub, with a small remote tree."""

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "rclone"
    write_executable(stub, STUB)
    tree = tmp_path / "tree"
    base = tree / "ihv-cenic/_logs/job/ns"
    for name in (
        "nightly-29960001/20261224T023507Z/stdout.log",
        "nightly-29960001/20261224T023507Z/logs/pod.log",
        "nightly-29960002/20261224T033507Z/stdout.log",
        "nightly-extra-1/20261224T013507Z/stdout.log",
        "other-29960003/20261224T023507Z/stdout.log",
    ):
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{name}\n")
    return {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "TREE": str(tree)}


def run_script(
    script: str, args: list[str], env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run a reader script with sh, as the reader does."""

    return subprocess.run(
        ["sh", "-c", script, "reader", *args], capture_output=True, text=True, env=env
    )


def test_list_script_lists_the_jobs_of_a_cronjob_and_skips_other_names(
    rclone: dict[str, str],
) -> None:
    """A CronJob takes only NAME-digits folders, and each line is JOB/FOLDER/FILE;SIZE;TIME."""

    result = run_script(
        rb.LIST_SCRIPT, ["s3:ihv-cenic/_logs/job/ns", "--cronjob", "nightly", "0"], rclone
    )

    assert result.returncode == 0, result.stderr
    files = rb.parse_listing(result.stdout)
    assert [item.bundle for item in files] == [
        "nightly-29960001/20261224T023507Z",
        "nightly-29960001/20261224T023507Z",
        "nightly-29960002/20261224T033507Z",
    ]
    assert files[0].path == "logs/pod.log"
    assert files[0].size == 5
    assert files[0].time == datetime(2026, 12, 24, 2, 35, 14, tzinfo=UTC)


def test_list_script_lists_all_jobs_of_a_cronjob_with_one_recursive_call(
    rclone: dict[str, str],
) -> None:
    """One filtered rclone call lists every matching Job folder, not one call per Job.

    On December 26 the CronJob ihv-chirpstack-archive-backup-deadman had 1,874 Job folders.
    One call each ran past the 1800 s life of the reader.
    """

    result = run_script(
        rb.LIST_SCRIPT, ["s3:ihv-cenic/_logs/job/ns", "--cronjob", "nightly", "0"], rclone
    )

    assert result.returncode == 0, result.stderr
    calls = (Path(rclone["TREE"]) / "calls").read_text().splitlines()
    assert len(calls) == 2
    assert calls[0].startswith("lsf --dirs-only ")
    assert "--filter-from" in calls[1] and calls[1].startswith("lsf -R --files-only ")


def test_list_script_filters_the_jobs_of_a_cronjob_with_the_real_rclone(
    tmp_path: Path,
) -> None:
    """The real rclone filter keeps only NAME-digits folders and prints JOB/FOLDER/FILE."""

    binary = shutil.which("rclone")
    assert binary, "These tests need rclone on PATH, as in the CI check image."
    base = tmp_path / "ns"
    stamp = datetime(2026, 12, 24, 2, 35, 14, tzinfo=UTC).timestamp()
    for name in (
        "nightly-29960001/20261224T023507Z/logs/pod.log",
        "nightly-29960002/20261224T033507Z/stdout.log",
        "nightly-extra-1/20261224T013507Z/stdout.log",
        "nightly/20261224T013507Z/stdout.log",
        "other-29960003/20261224T023507Z/stdout.log",
    ):
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("12345")
        os.utime(path, (stamp, stamp))
    env = {**os.environ, "TZ": "UTC", "RCLONE_CONFIG": str(tmp_path / "none.conf")}

    result = run_script(rb.LIST_SCRIPT, [str(base), "--cronjob", "nightly", "0"], env)

    assert result.returncode == 0, result.stderr
    assert sorted(result.stdout.splitlines()) == [
        "nightly-29960001/20261224T023507Z/logs/pod.log;5;2026-12-24 02:35:14",
        "nightly-29960002/20261224T033507Z/stdout.log;5;2026-12-24 02:35:14",
    ]


def test_list_script_skips_the_jobs_scheduled_before_the_first_minute(
    rclone: dict[str, str],
) -> None:
    """The filter keeps only the Jobs whose scheduled minute is at or after the third word.

    On December 29 the 1,935 Jobs of ihv-chirpstack-archive-backup-deadman listed nothing in
    10 minutes, and its 39 Jobs of one day listed in 25 s.
    """

    result = run_script(
        rb.LIST_SCRIPT,
        ["s3:ihv-cenic/_logs/job/ns", "--cronjob", "nightly", "29960002"],
        rclone,
    )

    assert result.returncode == 0, result.stderr
    assert [item.bundle for item in rb.parse_listing(result.stdout)] == [
        "nightly-29960002/20261224T033507Z"
    ]


def test_first_minute_allows_the_deadline_the_archive_window_and_a_margin() -> None:
    """A Job can write a bundle up to its deadline, one archive window, and one hour later."""

    since = datetime(2026, 12, 29, 0, 30, tzinfo=UTC)

    assert rb.first_minute(since, None) == 0
    earliest = datetime(2026, 12, 27, 22, 30, tzinfo=UTC)
    assert rb.first_minute(since, 3600) == int(earliest.timestamp()) // 60
    assert rb.first_minute(datetime(1970, 1, 1, 1, tzinfo=UTC), 3600) == 0


def test_cronjob_deadline_reads_the_job_template_and_keeps_each_job_on_errors(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The deadline comes from the Job template. No CronJob or an error gives None."""

    answers: list[Any] = [
        {"spec": {"jobTemplate": {"spec": {"activeDeadlineSeconds": 330}}}},
        {"spec": {"jobTemplate": {"spec": {}}}},
        None,
        KubectlError(1, ["kubectl"], "", f"Authorization: Bearer {TOKEN}"),
    ]
    calls: list[tuple[Any, ...]] = []

    def run_json(*args: str, **options: Any) -> Any:
        calls.append((args, options["namespace"]))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(rb.kubectl, "run_json", run_json)

    assert [rb.cronjob_deadline("ns", "nightly") for _ in range(4)] == [330, None, None, None]
    assert calls[0] == (
        ("get", "cronjob", "nightly", "--ignore-not-found", "-o", "json"),
        "ns",
    )
    error = capsys.readouterr().err
    assert "Cannot read the CronJob nightly" in error and TOKEN not in error


def test_archive_window_matches_the_failed_job_archive() -> None:
    """The cut uses the --window-minutes of the failed-Job archive CronJob."""

    manifest = Path(__file__).resolve().parents[3] / "k8s/monitoring/failed-job-archive.yaml"
    words = [
        word
        for document in yaml.safe_load_all(manifest.read_text())
        if document and document.get("kind") == "CronJob"
        for container in document["spec"]["jobTemplate"]["spec"]["template"]["spec"][
            "containers"
        ]
        for word in container.get("command", []) + container.get("args", [])
    ]

    assert "--window-minutes" in words
    minutes = int(words[words.index("--window-minutes") + 1])
    assert rb.ARCHIVE_WINDOW == timedelta(minutes=minutes)


def test_list_script_lists_nothing_for_a_cronjob_without_jobs(rclone: dict[str, str]) -> None:
    """A CronJob with no Job folder gives an empty listing and exit status 0."""

    result = run_script(
        rb.LIST_SCRIPT, ["s3:ihv-cenic/_logs/job/ns", "--cronjob", "weekly", "0"], rclone
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


def test_list_script_skips_a_job_without_bundles_and_fails_on_other_errors(
    rclone: dict[str, str],
) -> None:
    """A Job with no folder lists nothing, and another rclone error stops the script."""

    found = run_script(
        rb.LIST_SCRIPT, ["s3:ihv-cenic/_logs/job/ns", "absent", "other-29960003"], rclone
    )
    broken = run_script(
        rb.LIST_SCRIPT,
        ["s3:ihv-cenic/_logs/job/ns", "other-29960003"],
        {**rclone, "PATH": f"{Path(rclone['TREE'])}:/usr/bin:/bin"},
    )

    assert found.returncode == 0, found.stderr
    assert found.stdout == "other-29960003/20261224T023507Z/stdout.log;5;2026-12-24 02:35:14\n"
    assert broken.returncode != 0


def test_copy_script_copies_each_bundle_and_prints_its_files(
    rclone: dict[str, str], tmp_path: Path
) -> None:
    """Each bundle lands under the root, and the script prints the path of each file."""

    root = tmp_path / "copied"
    bundles = ["nightly-29960001/20261224T023507Z", "other-29960003/20261224T023507Z"]

    result = run_script(
        rb.COPY_SCRIPT, ["s3:ihv-cenic/_logs/job/ns", str(root), "50M", *bundles], rclone
    )

    assert result.returncode == 0, result.stderr
    assert sorted(result.stdout.split()) == [
        f"{root}/nightly-29960001/20261224T023507Z/logs/pod.log",
        f"{root}/nightly-29960001/20261224T023507Z/stdout.log",
        f"{root}/other-29960003/20261224T023507Z/stdout.log",
    ]


def test_copy_script_stops_at_a_failed_copy(rclone: dict[str, str], tmp_path: Path) -> None:
    """A bundle that cannot be copied stops the script with an error status."""

    result = run_script(
        rb.COPY_SCRIPT,
        [
            "s3:ihv-cenic/_logs/job/ns",
            str(tmp_path / "copied"),
            "50M",
            "absent/20261224T000000Z",
        ],
        rclone,
    )

    assert result.returncode != 0


def test_parse_listing_refuses_lines_that_are_not_bundle_files() -> None:
    """A line without a folder, a size, or a plain path is an error, not a quiet skip."""

    for line in (
        "job/file.log;5;2026-12-24 02:35:14",
        "job/folder/file.log;x;2026-12-24 02:35:14",
        "job/../file.log;5;2026-12-24 02:35:14",
        "job/folder/file.log;5;yesterday",
        "no separators",
    ):
        with pytest.raises(ValueError):
            rb.parse_listing(line + "\n")


def test_changed_since_keeps_each_whole_bundle_with_a_recent_file() -> None:
    """A bundle with one recent file keeps all its files, and an old bundle drops out."""

    def item(job: str, path: str, hour: int) -> rb.BundleFile:
        """Return a file of one bundle."""

        return rb.BundleFile(job, "f", path, 1, datetime(2026, 12, 24, hour, tzinfo=UTC))

    files = [item("a", "old.log", 1), item("a", "new.log", 4), item("b", "old.log", 1)]

    assert rb.changed_since(files, datetime(2026, 12, 24, 3, tzinfo=UTC)) == files[:2]


def test_safe_parts_refuses_paths_that_leave_the_folder() -> None:
    """A path with an empty, dot, or dot-dot part, or a leading slash, is refused."""

    assert rb.safe_parts("job/folder/file.log") == ("job", "folder", "file.log")
    for path in ("", "/etc/passwd", "a/../b", "a/./b", "a//b"):
        with pytest.raises(ValueError):
            rb.safe_parts(path)


def test_options_need_a_job_or_a_cronjob_with_since(tmp_path: Path) -> None:
    """A CronJob needs --since, a Job with a CronJob is refused, and sizes are checked."""

    out = str(tmp_path / "o")
    for argv in (
        ["-n", "ns", "--cronjob", "c", "--out", out],
        [
            "-n",
            "ns",
            "--job",
            "j",
            "--cronjob",
            "c",
            "--since",
            "2026-12-24T00:00:00Z",
            "--out",
            out,
        ],
        ["-n", "ns", "--out", out],
        ["-n", "ns", "--job", "j", "--max-size", "lots", "--out", out],
        ["-n", "ns", "--job", "J_bad", "--out", out],
    ):
        with pytest.raises(SystemExit) as stopped:
            rb.parse_args(argv)
        assert stopped.value.code == 2
    args = rb.parse_args(
        ["-n", "ns", "--cronjob", "c", "--since", "2026-12-24T00:00:00", "--out", out]
    )
    assert args.since == datetime(2026, 12, 24, tzinfo=UTC)


class FakeReader:
    """Stand in for the reader Pod calls, and record them."""

    def __init__(self, listing: str, *, start: int = 0, list_status: int = 0) -> None:
        """Keep the answers."""

        self.listing = listing
        self.start_status = start
        self.list_status = list_status
        self.calls: list[tuple[Any, ...]] = []
        self.fail_fetch: set[str] = set()
        self.namespaces: set[str] = set()

    def start(self, request: Any, folder: Path) -> int:
        """Record the request."""

        self.folder = folder
        self.calls.append(("start", request))
        if self.start_status != 2:
            folder.mkdir()
            (folder / "created.json").write_text('{"metadata":{"uid":"reader-1"}}')
        self.namespaces.add(request.namespace)
        return self.start_status

    def run_script(
        self, namespace: str, name: str, script: str, args: list[str], *, out: Path
    ) -> int:
        """Print the listing or the copied paths."""

        assert out == self.folder
        self.calls.append(("script", script, list(args)))
        self.namespaces.add(namespace)
        if script == rb.LIST_SCRIPT:
            print(self.listing, end="")
            return self.list_status
        bundles = args[3:]
        paths = [f"{rb.COPY_ROOT}/{bundle}/stdout.log" for bundle in bundles]
        print("\n".join(paths))
        return 0

    def fetch(
        self, namespace: str, name: str, source: str, target: Path, *, out: Path
    ) -> tuple[int, str]:
        """Write a file with a token, or fail."""

        assert out == self.folder
        self.calls.append(("fetch", source))
        self.namespaces.add(namespace)
        if source in self.fail_fetch:
            raise ValueError("size does not match")
        target.write_text(f"Authorization: Bearer {TOKEN}\nfrom {source}\n")
        return 1, "x"

    def stop(self, namespace: str, name: str, out: Path) -> int:
        """Record the stop."""

        assert out == self.folder
        self.calls.append(("stop", name))
        self.namespaces.add(namespace)
        return 0


LISTING = (
    "j1/20261224T023507Z/stdout.log;40;2026-12-24 02:35:14\n"
    "j2/20261224T003507Z/stdout.log;40;2026-12-24 00:35:14\n"
)


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> FakeReader:
    """Replace the reader Pod calls with a fake."""

    fake = FakeReader(LISTING)
    monkeypatch.setattr(rb.reader_pod, "head_text", lambda path: "unused")
    monkeypatch.setattr(
        rb.reader_pod, "pinned_image", lambda profile, text: "rclone/rclone@sha256:1"
    )
    for name in ("start", "run_script", "fetch", "stop"):
        monkeypatch.setattr(rb.reader_pod, name, getattr(fake, name))
    return fake


def test_main_lists_fetches_redacts_and_stops_the_reader(
    reader: FakeReader, tmp_path: Path
) -> None:
    """Each bundle file lands redacted, the listing is saved, and the reader stops."""

    out = tmp_path / "out"

    status = rb.main(["-n", "ns", "--job", "j1", "--job", "j2", "--out", str(out)], now=NOW)

    assert status == 0
    start = reader.calls[0][1]
    assert (start.name, start.namespace, start.profile, start.s3) == (
        "read-bundles-1224050000",
        "ihv-cenic",
        "rclone",
        "read",
    )
    assert reader.calls[1] == (
        "script",
        rb.LIST_SCRIPT,
        ["s3:ihv-cenic/_logs/job/ns", "j1", "j2"],
    )
    assert reader.calls[2][2][:3] == ["s3:ihv-cenic/_logs/job/ns", rb.COPY_ROOT, rb.MAX_SIZE]
    assert reader.calls[-1] == ("stop", "read-bundles-1224050000")
    assert reader.namespaces == {"ihv-cenic"}
    saved = out / "bundles/j1/20261224T023507Z/stdout.log"
    assert TOKEN not in saved.read_text()
    assert "from /tmp/bundles/j1/20261224T023507Z/stdout.log" in saved.read_text()
    assert (out / "listing.tsv").read_text().splitlines()[1] == (
        "j1\t20261224T023507Z\tstdout.log\t40\t2026-12-24T02:35:14Z"
    )


def test_main_with_since_and_list_only_copies_nothing(
    reader: FakeReader, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--since drops the old bundle, the CronJob deadline sets the first minute, and
    --list-only stops after the listing."""

    out = tmp_path / "out"
    monkeypatch.setattr(rb, "cronjob_deadline", lambda namespace, name: 3600)

    status = rb.main(
        [
            "-n",
            "ns",
            "--cronjob",
            "c",
            "--since",
            "2026-12-24T02:00:00Z",
            "--list-only",
            "--out",
            str(out),
        ],
        now=NOW,
    )

    assert status == 0
    first = rb.first_minute(datetime(2026, 12, 24, 2, tzinfo=UTC), 3600)
    assert reader.calls[1][2] == ["s3:ihv-cenic/_logs/job/ns", "--cronjob", "c", str(first)]
    assert [call[0] for call in reader.calls] == ["start", "script", "stop"]
    assert len((out / "listing.tsv").read_text().splitlines()) == 2


def test_main_keeps_each_job_of_a_cronjob_without_a_deadline(
    reader: FakeReader,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A CronJob without a deadline gives first minute 0, so the filter keeps each Job."""

    monkeypatch.setattr(rb, "cronjob_deadline", lambda namespace, name: None)
    argv = ["-n", "ns", "--cronjob", "c", "--since", "2026-12-24T02:00:00Z", "--list-only"]

    status = rb.main([*argv, "--out", str(tmp_path / "out")], now=NOW)

    assert status == 0
    assert reader.calls[1][2] == ["s3:ihv-cenic/_logs/job/ns", "--cronjob", "c", "0"]
    assert "Each Job of the CronJob" in capsys.readouterr().out


def test_main_exits_one_on_a_failed_fetch_and_still_stops(
    reader: FakeReader, tmp_path: Path
) -> None:
    """A fetch that does not match fails the run, but the other file lands."""

    reader.fail_fetch.add(f"{rb.COPY_ROOT}/j2/20261224T003507Z/stdout.log")
    out = tmp_path / "out"

    status = rb.main(["-n", "ns", "--job", "j1", "--job", "j2", "--out", str(out)], now=NOW)

    assert status == 1
    assert (out / "bundles/j1/20261224T023507Z/stdout.log").exists()
    assert reader.calls[-1][0] == "stop"


def test_main_stops_a_reader_that_did_not_run_and_skips_a_refused_one(
    monkeypatch: pytest.MonkeyPatch, reader: FakeReader, tmp_path: Path
) -> None:
    """A reader that did not run stops with exit 1, and a refused one made nothing, exit 2."""

    reader.start_status = 1
    assert rb.main(["-n", "ns", "--job", "j1", "--out", str(tmp_path / "a")], now=NOW) == 1
    assert [call[0] for call in reader.calls] == ["start", "stop"]

    reader.calls.clear()
    reader.start_status = 2
    assert rb.main(["-n", "ns", "--job", "j1", "--out", str(tmp_path / "b")], now=NOW) == 2
    assert [call[0] for call in reader.calls] == ["start"]


def test_main_exits_one_when_the_list_script_fails_or_the_exec_breaks(
    monkeypatch: pytest.MonkeyPatch, reader: FakeReader, tmp_path: Path
) -> None:
    """A failed list script is exit 1, and an exec error still stops the reader."""

    reader.list_status = 3
    assert rb.main(["-n", "ns", "--job", "j1", "--out", str(tmp_path / "a")], now=NOW) == 1
    assert reader.calls[-1][0] == "stop"

    def broken(*args: Any, **kwargs: Any) -> int:
        """Fail as kubectl would."""

        raise KubectlError(1, ["kubectl"], "", "gone")

    monkeypatch.setattr(rb.reader_pod, "run_script", broken)
    reader.calls.clear()
    with pytest.raises(KubectlError):
        rb.main(["-n", "ns", "--job", "j1", "--out", str(tmp_path / "b")], now=NOW)
    assert reader.calls[-1][0] == "stop"


def test_redact_file_keeps_binary_files(tmp_path: Path) -> None:
    """A file that is not UTF-8 stays byte for byte, and clean text is not written again."""

    binary = tmp_path / "a.gz"
    data = b"\x1f\x8b\xff\x00Authorization: Bearer " + TOKEN.encode()
    binary.write_bytes(data)
    clean = tmp_path / "b.log"
    clean.write_text("all fine\n")
    before = clean.stat().st_ino

    rb.redact_file(binary)
    rb.redact_file(clean)

    assert binary.read_bytes() == data
    assert clean.stat().st_ino == before


@pytest.mark.parametrize("accepted", [False, True])
def test_reader_start_interruption_cleans_up_only_after_acceptance(
    monkeypatch: pytest.MonkeyPatch, reader: FakeReader, tmp_path: Path, accepted: bool
) -> None:
    """An interrupted wait can leave a reader. An uncertain create can have a namesake."""

    def interrupt(request: Any, folder: Path) -> int:
        if accepted:
            reader.start(request, folder)
        raise KeyboardInterrupt

    monkeypatch.setattr(rb.reader_pod, "start", interrupt)
    with pytest.raises(KeyboardInterrupt):
        rb.main(["-n", "ns", "--job", "j1", "--out", str(tmp_path)], now=NOW)
    assert [call[0] for call in reader.calls] == (["start", "stop"] if accepted else [])


def test_bundle_read_reports_a_failed_reader_cleanup(
    monkeypatch: pytest.MonkeyPatch, reader: FakeReader, tmp_path: Path
) -> None:
    """A successful listing cannot mask a reader left behind."""

    monkeypatch.setattr(rb.reader_pod, "stop", lambda *args: 1)
    assert (
        rb.main(["-n", "ns", "--job", "j1", "--list-only", "--out", str(tmp_path)], now=NOW)
        == 1
    )


def test_bundle_read_stops_on_identity_loss(
    monkeypatch: pytest.MonkeyPatch, reader: FakeReader, tmp_path: Path
) -> None:
    """A replaced Pod stops all later fetches."""

    attempts: list[str] = []

    def replace(*args: Any, **kwargs: Any) -> None:
        attempts.append(args[2])
        raise LookupError("reader replaced")

    monkeypatch.setattr(rb.reader_pod, "fetch", replace)
    status = rb.main(
        ["-n", "ns", "--job", "j1", "--job", "j2", "--out", str(tmp_path)], now=NOW
    )
    assert status == 1
    assert len(attempts) == 1
    assert reader.calls[-1][0] == "stop"

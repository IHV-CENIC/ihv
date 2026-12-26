"""Read the failure bundles of Jobs from S3 in a reader Pod, after NRP removed their Pods.

Run it from the repository root::

    python3 -m k8s.failure_logging.read_bundles --namespace NS --job NAME [--job NAME ...]
        --out FOLDER [--since TIME] [--list-only] [--max-size 50M]
    python3 -m k8s.failure_logging.read_bundles --namespace NS --cronjob NAME --since TIME
        --out FOLDER [--list-only] [--max-size 50M]

The failure runtime saves a bundle of each failed Job in
``s3://ihv-cenic/_logs/job/<namespace>/<job>/<folder>/``. The command starts one rclone reader
of ``k8s.jobs.reader_pod`` in ``ihv-cenic`` with the read-only S3 keys, so no key reaches this
host or the tool output. Only ``ihv-cenic`` has those keys, so ``--namespace`` names the Jobs,
not the namespace of the reader. Then it does these steps:

1. List the files of each bundle. With ``--cronjob``, the Jobs are the folders whose name is
   the CronJob name, a hyphen, and digits. With ``--since``, a bundle counts when one of its
   files changed at or after TIME.
2. Write ``FOLDER/listing.tsv`` with the Job, the bundle folder, the file, its size, and its
   UTC time.
3. Without ``--list-only``, copy the bundles into the Pod, without files over ``--max-size``.
   Fetch each file with its size and SHA-256 checked, and write it redacted to
   ``FOLDER/bundles/<job>/<folder>/<file>``.
4. Stop the reader, also after an error. Its Pod and log stay in ``FOLDER/reader/``.

Exit status: 0 for success, also when no bundle matches. 1 when the reader does not run, a
script fails, or a fetch does not match. 2 for a usage error or a refused reader.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Iterable, Sequence
import contextlib
from dataclasses import dataclass
from datetime import UTC, datetime
import io
from pathlib import Path
import re
import subprocess
import sys

from common.io.kubectl import KubectlError
from common.io.redaction import redact
from k8s.jobs import reader_pod
from k8s.jobs.job_evidence import dns_label, new_folder

LOG_BASE = "s3:ihv-cenic/_logs/job"
# Only this namespace has the Secret s3-readonly-credentials.
READER_NAMESPACE = "ihv-cenic"
PROFILE = "rclone"
READER_SECONDS = 1800
COPY_ROOT = "/tmp/bundles"
MAX_SIZE = "50M"
SIZE = re.compile(r"\d+[KMG]?")
# rclone gives each file as PATH;SIZE;TIME, with the time in the UTC zone of the Pod.
SEPARATOR = ";"
RCLONE_TIME = "%Y-%m-%d %H:%M:%S"
# Exit status 3 of rclone means "directory not found": a Job without a bundle. A CronJob can
# have thousands of Job folders, so one filtered rclone call lists them all, with rclone's
# parallel listing, in place of one call for each Job.
LIST_SCRIPT = r"""base=$1; shift
if [ "$1" = "--cronjob" ]; then
    jobs=$(rclone lsf --dirs-only "$base/") || exit $?
    rules=$(mktemp) || exit 125
    printf '%s\n' "$jobs" | sed -n "s|^\($2-[0-9][0-9]*\)/\$|+ /\1/**|p" >"$rules"
    echo "- **" >>"$rules"
    rclone lsf -R --files-only --format pst --separator ';' --filter-from "$rules" "$base/"
    status=$?
    rm -f "$rules"
    exit "$status"
fi
files=$(mktemp) && errors=$(mktemp) || exit 125
for job in "$@"; do
    rclone lsf -R --files-only --format pst --separator ';' "$base/$job/" >"$files" 2>"$errors"
    status=$?
    [ "$status" -eq 3 ] && continue
    [ "$status" -eq 0 ] || { cat "$errors" >&2; rm -f "$files" "$errors"; exit "$status"; }
    sed "s|^|$job/|" "$files"
done
rm -f "$files" "$errors"
"""
COPY_SCRIPT = r"""base=$1; root=$2; max=$3; shift 3
for bundle in "$@"; do
    rclone copy --max-size "$max" "$base/$bundle" "$root/$bundle" || exit $?
done
[ -d "$root" ] && find "$root" -type f
exit 0
"""
FETCH_ERRORS = (KubectlError, subprocess.TimeoutExpired, OSError, ValueError)


@dataclass(frozen=True, order=True)
class BundleFile:
    """One file of one bundle.

    Attributes:
        job: Job name.
        folder: Bundle folder, the time of its capture.
        path: Path of the file inside the bundle folder.
        size: Size in bytes.
        time: UTC time of the last change.
    """

    job: str
    folder: str
    path: str
    size: int
    time: datetime

    @property
    def bundle(self) -> str:
        """Return the bundle as ``job/folder``."""

        return f"{self.job}/{self.folder}"


def size_option(text: str) -> str:
    """Return an rclone size such as ``50M``.

    Raises:
        argparse.ArgumentTypeError: If the text is not digits with an optional K, M, or G.
    """

    if SIZE.fullmatch(text) is None:
        raise argparse.ArgumentTypeError(f"needs digits and an optional K, M, or G: {text}")
    return text


def time_option(text: str) -> datetime:
    """Return the UTC time of an RFC 3339 timestamp.

    Raises:
        argparse.ArgumentTypeError: If the text is not a timestamp.
    """

    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"needs an RFC 3339 time: {text}") from None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def safe_parts(path: str) -> tuple[str, ...]:
    """Return the parts of a relative path.

    Raises:
        ValueError: If the path is empty or absolute, or has an empty, ``.``, or ``..`` part.
    """

    parts = tuple(path.split("/"))
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"not a plain relative path: {path!r}")
    return parts


def parse_listing(text: str) -> list[BundleFile]:
    """Return the files of the output of ``LIST_SCRIPT``, in order.

    Raises:
        ValueError: If a line is not ``JOB/FOLDER/FILE;SIZE;TIME``.
    """

    files = []
    for line in text.splitlines():
        if not line.strip():
            continue
        path, size, moment = line.rsplit(SEPARATOR, 2)
        parts = safe_parts(path)
        if len(parts) < 3 or not size.isdigit():
            raise ValueError(f"not JOB/FOLDER/FILE;SIZE;TIME: {line!r}")
        when = datetime.strptime(moment, RCLONE_TIME).replace(tzinfo=UTC)
        files.append(BundleFile(parts[0], parts[1], "/".join(parts[2:]), int(size), when))
    return sorted(files)


def changed_since(files: Iterable[BundleFile], since: datetime) -> list[BundleFile]:
    """Return the files of each bundle that has a file changed at or after ``since``."""

    listed = list(files)
    recent = {item.bundle for item in listed if item.time >= since}
    return [item for item in listed if item.bundle in recent]


def listing_text(files: Iterable[BundleFile]) -> str:
    """Return the listing as tab-separated text with a header line."""

    rows = ["job\tfolder\tfile\tsize\ttime"]
    rows += [
        f"{item.job}\t{item.folder}\t{item.path}\t{item.size}\t"
        f"{item.time.strftime('%Y-%m-%dT%H:%M:%SZ')}"
        for item in files
    ]
    return "\n".join(rows) + "\n"


def run_captured(call: Callable[[], int]) -> tuple[int, str]:
    """Run a call that prints, and return its status and what it printed."""

    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        status = call()
    return status, printed.getvalue()


def redact_file(path: Path) -> None:
    """Write a text file again without credentials. A file that is not UTF-8 stays as it is."""

    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return
    clean = redact(text)
    if clean != text:
        path.unlink()
        path.write_text(clean, encoding="utf-8")


def fetch_bundles(namespace: str, reader: str, remote_paths: Sequence[str], out: Path) -> int:
    """Fetch each copied file to ``out/bundles``, redact it, and return the failure count."""

    failures = 0
    for remote_path in remote_paths:
        try:
            parts = safe_parts(remote_path.removeprefix(f"{COPY_ROOT}/"))
            target = out.joinpath("bundles", *parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            reader_pod.fetch(namespace, reader, remote_path, target, out=out / "reader")
            redact_file(target)
        except FETCH_ERRORS as error:
            failures += 1
            print(f"Could not fetch {remote_path}: {redact(str(error))}", file=sys.stderr)
    return failures


def read(args: argparse.Namespace, reader: str) -> int:
    """List, copy, and fetch the bundles in a running reader, and return the exit status."""

    selector = ["--cronjob", args.cronjob] if args.cronjob else list(args.jobs)
    status, text = run_captured(
        lambda: reader_pod.run_script(
            READER_NAMESPACE,
            reader,
            LIST_SCRIPT,
            [LOG_BASE + "/" + args.namespace, *selector],
            out=args.out / "reader",
        )
    )
    if status:
        print(f"The list script exited with {status}.", file=sys.stderr)
        return 1
    files = parse_listing(text)
    if args.since is not None:
        files = changed_since(files, args.since)
    (args.out / "listing.tsv").write_text(listing_text(files))
    bundles = sorted({item.bundle for item in files})
    print(f"{len(bundles)} bundles, {len(files)} files: {args.out / 'listing.tsv'}")
    if args.list_only or not bundles:
        return 0
    status, text = run_captured(
        lambda: reader_pod.run_script(
            READER_NAMESPACE,
            reader,
            COPY_SCRIPT,
            [LOG_BASE + "/" + args.namespace, COPY_ROOT, args.max_size, *bundles],
            out=args.out / "reader",
        )
    )
    if status:
        print(f"The copy script exited with {status}.", file=sys.stderr)
        return 1
    copied = [line for line in text.splitlines() if line.strip()]
    failures = fetch_bundles(READER_NAMESPACE, reader, copied, args.out)
    skipped = len(files) - len(copied)
    print(
        f"Fetched {len(copied) - failures} of {len(files)} files to {args.out / 'bundles'}."
        + (f" {skipped} were over {args.max_size}." if skipped > 0 else "")
    )
    return 1 if failures else 0


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    """Read the options.

    Raises:
        SystemExit: With status 2 for a usage error.
    """

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--namespace", "-n", type=dns_label, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--job", type=dns_label, action="append", dest="jobs")
    group.add_argument("--cronjob", type=dns_label)
    parser.add_argument("--since", type=time_option, help="RFC 3339 time, needed by --cronjob")
    parser.add_argument("--out", type=new_folder, required=True, help="new or empty folder")
    parser.add_argument("--list-only", action="store_true")
    parser.add_argument("--max-size", type=size_option, default=MAX_SIZE)
    args = parser.parse_args(argv)
    if args.cronjob and args.since is None:
        parser.error("--cronjob needs --since")
    return args


def main(argv: Sequence[str] | None = None, *, now: datetime | None = None) -> int:
    """Start the reader, read the bundles, stop the reader, and return the exit status.

    Args:
        argv: Command-line words, or ``None`` for ``sys.argv``.
        now: Time for the reader name, for tests. Default: the current UTC time.
    """

    args = parse_args(argv)
    moment = now or datetime.now(UTC)
    profile = reader_pod.PROFILES[PROFILE]
    image = reader_pod.pinned_image(profile, reader_pod.head_text(profile.source))
    reader = f"read-bundles-{moment.strftime('%m%d%H%M%S')}"
    request = reader_pod.Request(
        reader, READER_NAMESPACE, PROFILE, image, READER_SECONDS, s3="read"
    )
    args.out.mkdir(parents=True, exist_ok=True)
    folder = args.out / "reader"
    cleanup = 0
    try:
        status = reader_pod.start(request, folder)
        if status == 0:
            status = read(args, reader)
        elif status != 2:
            print(f"The reader {reader} did not start. See {folder}.", file=sys.stderr)
    except LookupError as error:
        print(redact(str(error)), file=sys.stderr)
        status = 1
    finally:
        # A timeout can precede the create reply. Never delete a namesake.
        if (folder / "created.json").is_file():
            cleanup = reader_pod.stop(READER_NAMESPACE, reader, folder)
    return status or cleanup


if __name__ == "__main__":
    raise SystemExit(main())

"""Execute the East copy script against a source that changes during transfer."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
from time import time

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[3]


def _east_copy_script() -> str:
    """Return the shell script of the East copy CronJob."""
    document = next(
        d
        for d in yaml.safe_load_all(
            (ROOT / "storage/k8s/dagster-artifacts-east.yaml").read_text()
        )
        if d["kind"] == "CronJob"
    )
    return document["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0][
        "args"
    ][0]


# The fake follows the rclone 1.75 rules for a local copy. Without `--checksum`, a
# destination file with the size and modification time of its source is skipped unread. For a
# file with only a new time, the fake compares the bytes. `md5sum -C` prints `=`, `*` (differ)
# and `+` (missing) rows. The log of reads names the top folder that each read used.
_FAKE_RCLONE = r"""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import time

command, directory, *args = sys.argv[1:]
source = Path(os.environ["TEST_SOURCE"])
report = os.environ["TEST_REPORT"]
receipt_marker = Path(os.environ["TEST_READS"] + ".receipt")
root = Path(directory)


def argument_path(flag):
    return Path(args[args.index(flag) + 1])


def read(relative, base=root):
    with open(os.environ["TEST_READS"], "a") as log:
        log.write(f"{command} {base.name} {relative}\n")
    return (base / relative).read_bytes()


if "--files-from" in args:
    files = argument_path("--files-from").read_text().splitlines()
else:
    files = [str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()]


def digest(relative):
    return hashlib.md5(read(relative)).hexdigest()


def same(original, destination, relative):
    if "--ignore-times" in args or not destination.exists():
        return False
    if "--checksum" in args:
        return read(relative) == read(relative, Path(args[0]))
    left, right = original.stat(), destination.stat()
    if left.st_size != right.st_size:
        return False
    if left.st_mtime_ns == right.st_mtime_ns:
        return True
    if read(relative) == read(relative, Path(args[0])):
        os.utime(destination, ns=(left.st_atime_ns, left.st_mtime_ns))
        return True
    return False


if command == "lsf" and "--format" in args:
    # Seconds would hide a rewrite within the same second.
    assert args[args.index("--time-format") + 1] == "RFC3339Nano"
    for path in files:
        if (root / path).is_file():
            info = (root / path).stat()
            print(f"{info.st_size}\t{info.st_mtime_ns}\t{path}")
    touch = os.environ.get("TEST_TOUCH", "")
    if touch and root == source:
        # The new time stays older than the one-hour age filter of the next run.
        (source / touch).write_text("changed after listing")
        os.utime(source / touch, (time.time() - 7000, time.time() - 7000))
elif command == "lsf":
    assert args[args.index("--min-age") + 1] == "1h"
    cutoff = time.time() - 3600
    files = [path for path in files if (root / path).stat().st_mtime < cutoff]
    print(*files, sep="\n")
elif command == "copy":
    for relative in files:
        original = root / relative
        destination = Path(args[0]) / relative
        if same(original, destination, relative):
            continue
        if destination.exists():
            archive = argument_path("--backup-dir") / relative
            archive.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(destination, archive)
        destination.parent.mkdir(parents=True, exist_ok=True)
        read(relative)
        shutil.copy2(original, destination)
    remove = os.environ.get("TEST_REMOVE", "")
    if remove and root == source:
        (Path(args[0]) / remove).unlink(missing_ok=True)
    damage = os.environ.get("TEST_DAMAGE", "")
    if damage and root != source:
        (Path(args[0]) / damage).write_text("damaged")
    if report in files:
        # After the receipt, a writer that changes the report again makes the source differ.
        changed = root == source and receipt_marker.exists()
        replacement = "new report" if root == source and not changed else "changed again"
        (source / report).write_text(replacement)
elif "-C" not in args:
    hashes = "".join(f"{digest(path)}  {path}\n" for path in files)
    if "--output-file" in args:
        argument_path("--output-file").write_text(hashes)
    else:
        sys.stdout.write(hashes)
    if root == source and report in files and os.environ["CHANGE_AGAIN"] == "1":
        (source / report).write_text("changed again")
        receipt_marker.touch()
else:
    rows = argument_path("-C").read_text().splitlines()
    expected = {row[34:]: row[:32] for row in rows}
    differ = False
    for path in files:
        if not (root / path).exists():
            print(f"+ {path}")
            differ = True
        elif digest(path) != expected[path]:
            print(f"* {path}")
            differ = True
        else:
            print(f"= {path}")
    sys.exit(1 if differ else 0)
"""

_REQUIRED_SOURCE_DIRS = (
    "map-ingestion-west/reports",
    "map-ingestion-west/dagster-storage",
    "map-ingestion/reports",
    "map-ingestion/cache",
    "map-ingestion/compute-logs",
)


def _source(tmp_path: Path) -> Path:
    """Return a source with the directories that the copy requires."""
    source = tmp_path / "source"
    for directory in _REQUIRED_SOURCE_DIRS:
        (source / directory).mkdir(parents=True)
    return source


def _old_file(path: Path, text: str) -> None:
    """Write a file that is older than the one-hour age filter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    old_time = time() - 7200
    os.utime(path, (old_time, old_time))


def _run_east_copy(
    tmp_path: Path,
    source: Path,
    backup: Path,
    *,
    report: str = "",
    change_again: bool = False,
    damage: str = "",
    touch: str = "",
    remove: str = "",
) -> subprocess.CompletedProcess[str]:
    """Run the CronJob script with fake rclone, flock and df commands.

    Args:
        tmp_path: The folder for scratch files, fake commands and the log of reads.
        source: The source root.
        backup: The East backup root.
        report: A source file that a writer changes during each copy from the source.
        change_again: Whether the writer changes the report again after the receipt.
        damage: A file that each copy from a staged folder damages in the destination.
        touch: A source file that a writer changes after each source identity listing.
        remove: A destination file that disappears after each copy from the source.

    Returns:
        The completed shell process.
    """
    scratch = tmp_path / "scratch"
    scratch.mkdir(exist_ok=True)
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(exist_ok=True)
    rclone = fake_bin / "rclone"
    rclone.write_text(f"#!{sys.executable}\n" + _FAKE_RCLONE)
    rclone.chmod(0o755)
    for name, text in {
        "flock": "#!/bin/sh\nexit 0\n",
        "df": (
            "#!/bin/sh\nprintf 'Filesystem blocks used available capacity mount\\n"
            "fixture 100000000000 60000000000 40000000000 60%% /fixture\\n'\n"
        ),
    }.items():
        path = fake_bin / name
        path.write_text(text)
        path.chmod(0o755)
    script = _east_copy_script()
    # Shrink the fixture's inventory floor. Keep the actual copy/check/publish commands intact.
    # Rewrite script-owned scratch paths before inserting fixture paths containing /tmp/.
    script = script.replace("/tmp/", f"{scratch}/").replace(
        '"${source_files}" -ge 50000', '"${source_files}" -ge 1'
    )
    script = script.replace("source_root=/source", f"source_root='{source}'")
    script = script.replace("backup_root=/backup", f"backup_root='{backup}'")
    env = os.environ | {
        "PATH": f"{fake_bin}:{os.environ['PATH']}",
        "HOSTNAME": "fixture",
        "TEST_SOURCE": str(source),
        "TEST_REPORT": report,
        "TEST_READS": str(tmp_path / "reads.log"),
        "CHANGE_AGAIN": "1" if change_again else "0",
        "TEST_DAMAGE": damage,
        "TEST_TOUCH": touch,
        "TEST_REMOVE": remove,
    }
    return subprocess.run(["bash", "-euc", script], env=env, capture_output=True, text=True)


@pytest.mark.parametrize(
    ("survey_journal", "change_after_receipt", "fresh_journal", "zero_filled_journal"),
    [
        (False, False, False, False),
        (False, True, False, False),
        (True, True, False, False),
        (True, True, True, False),
        pytest.param(True, False, True, True, id="zero-filled-journal"),
    ],
)
def test_east_copy_reconciles_report_race_without_publishing_bad_receipt(
    tmp_path: Path,
    survey_journal: bool,
    change_after_receipt: bool,
    fresh_journal: bool,
    zero_filled_journal: bool,
) -> None:
    """Check journal snapshots and keep the prior journal and receipt on rejection."""

    source = _source(tmp_path)
    backup = tmp_path / "backup"
    report_name = (
        "map-ingestion-west/reports/survey-areas/state.json"
        if survey_journal
        else "map-ingestion-west/reports/reviewed-capture-coverage.json"
    )
    report = source / report_name
    report.parent.mkdir(parents=True, exist_ok=True)
    journal = '{"products": {}, "sources": {}}\n'
    if zero_filled_journal:
        report.write_bytes(bytes(4096))
    else:
        report.write_text(journal if survey_journal else "old report")
    old_time = time() - 7200
    if not fresh_journal:
        os.utime(report, (old_time, old_time))
    _old_file(source / "map-ingestion/cache/stable.txt", "stable file")
    (source / "map-ingestion/cache/fresh.txt").write_text("still changing")
    prior = backup / "current" / report_name
    prior.parent.mkdir(parents=True)
    prior.write_text(journal if zero_filled_journal else "prior backup")
    prior_run = "20261126T041313Z-prior"
    prior_receipt = backup / "receipts" / f"{prior_run}.md5"
    prior_row = f"{hashlib.md5(prior.read_bytes()).hexdigest()}  {report_name}\n"
    if zero_filled_journal:
        prior_receipt.parent.mkdir()
        prior_receipt.write_text(prior_row)
        (backup / "latest-success").write_text(f"{prior_run}\n")
    result = _run_east_copy(
        tmp_path, source, backup, report=report_name, change_again=change_after_receipt
    )
    if zero_filled_journal:
        assert result.returncode != 0
        assert "The survey journal does not start with a JSON object." in result.stderr
        assert (backup / "latest-success").read_text() == f"{prior_run}\n"
        assert prior.read_text() == journal
        assert list(prior_receipt.parent.glob("*.md5")) == [prior_receipt]
        assert prior_receipt.read_text() == prior_row
        assert not list((backup / "receipts/.incoming").glob("journal-*"))
        return
    succeeds = survey_journal or not change_after_receipt
    assert result.returncode == (0 if succeeds else 1), result.stderr
    assert (backup / "latest-success").exists() is succeeds
    if succeeds:
        assert not (backup / "current/map-ingestion/cache/fresh.txt").exists()
        run = (backup / "latest-success").read_text().strip()
        receipt = (backup / f"receipts/{run}.md5").read_text().splitlines()
        assert {row[34:] for row in receipt} == {report_name, "map-ingestion/cache/stable.txt"}
        assert len(receipt) == 2
        expected_report = journal if survey_journal else "new report"
        assert (backup / "current" / report_name).read_text() == expected_report
        archived = list((backup / "versions").rglob(report.name))
        assert len(archived) == (1 if survey_journal else 2)
        assert {p.read_text() for p in archived} == (
            {"prior backup"} if survey_journal else {"prior backup", "old report"}
        )
    if survey_journal:
        assert report.read_text() == "changed again"
        assert not list((backup / "receipts/.incoming").iterdir())


def _receipt(backup: Path) -> dict[str, str]:
    """Return the hash of each path in the receipt of the last verified run."""
    run = (backup / "latest-success").read_text().strip()
    rows = (backup / f"receipts/{run}.md5").read_text().splitlines()
    return {row[34:]: row[:32] for row in rows}


def _hashes(root: Path, *relatives: str) -> dict[str, str]:
    """Return the MD5 hash of each file."""
    return {name: hashlib.md5((root / name).read_bytes()).hexdigest() for name in relatives}


def test_a_second_copy_reads_no_unchanged_file(tmp_path: Path) -> None:
    """Unchanged files keep the hashes of the last verified receipt."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    relative = "map-ingestion/cache/stable.txt"
    _old_file(source / relative, "stable file")
    assert _run_east_copy(tmp_path, source, backup).returncode == 0
    (tmp_path / "reads.log").unlink()

    result = _run_east_copy(tmp_path, source, backup)

    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "reads.log").exists()
    assert _receipt(backup) == _hashes(source, relative)


def test_a_changed_file_is_read_once_on_each_side(tmp_path: Path) -> None:
    """Only a file with a new size or time gets a new hash and a destination check."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    stable, changed = "map-ingestion/cache/stable.txt", "map-ingestion/cache/changed.txt"
    _old_file(source / stable, "stable file")
    _old_file(source / changed, "first version")
    assert _run_east_copy(tmp_path, source, backup).returncode == 0
    (tmp_path / "reads.log").unlink()
    _old_file(source / changed, "second version")
    os.utime(source / changed, (time() - 3700, time() - 3700))

    result = _run_east_copy(tmp_path, source, backup)

    assert result.returncode == 0, result.stderr
    reads = (tmp_path / "reads.log").read_text().splitlines()
    assert sorted(reads) == [
        f"copy source {changed}",
        f"md5sum current {changed}",
        f"md5sum source {changed}",
    ]
    assert _receipt(backup) == _hashes(source, stable, changed)


@pytest.mark.parametrize(("days", "full"), [(4.5, False), (6.5, True)])
def test_every_seventh_copy_reads_every_file_on_both_sides(
    tmp_path: Path, days: float, full: bool
) -> None:
    """A run reads every file when the last full read ended 6 days ago or more."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    relative = "map-ingestion/cache/stable.txt"
    _old_file(source / relative, "stable file")
    assert _run_east_copy(tmp_path, source, backup).returncode == 0
    (tmp_path / "reads.log").unlink()
    last_full = time() - days * 86400
    os.utime(backup / "latest-full", (last_full, last_full))

    result = _run_east_copy(tmp_path, source, backup)

    assert result.returncode == 0, result.stderr
    reads = tmp_path / "reads.log"
    expected = [f"md5sum current {relative}", f"md5sum source {relative}"]
    assert (sorted(reads.read_text().splitlines()) if reads.exists() else []) == (
        expected if full else []
    )
    assert ((backup / "latest-full").stat().st_mtime > time() - 600) is full


def test_identities_from_another_run_give_a_full_read(tmp_path: Path) -> None:
    """Identities that do not belong to the last verified receipt are not used."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    relative = "map-ingestion/cache/stable.txt"
    _old_file(source / relative, "stable file")
    assert _run_east_copy(tmp_path, source, backup).returncode == 0
    (tmp_path / "reads.log").unlink()
    identities = backup / "verified-identities"
    rows = identities.read_text().splitlines()
    identities.write_text("\n".join(["20261101T041300Z-other", *rows[1:]]) + "\n")

    result = _run_east_copy(tmp_path, source, backup)

    assert result.returncode == 0, result.stderr
    reads = sorted((tmp_path / "reads.log").read_text().splitlines())
    assert reads == [f"md5sum current {relative}", f"md5sum source {relative}"]


def test_a_retry_uses_the_identities_of_the_last_verified_run(tmp_path: Path) -> None:
    """A failed run leaves the last verified identities, so a retry reads only changes."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    stable, touched = "map-ingestion/cache/stable.txt", "map-ingestion/cache/touched.txt"
    _old_file(source / stable, "stable file")
    _old_file(source / touched, "touched file")
    assert _run_east_copy(tmp_path, source, backup).returncode == 0
    assert _run_east_copy(tmp_path, source, backup, touch=touched).returncode == 1
    (tmp_path / "reads.log").unlink()

    result = _run_east_copy(tmp_path, source, backup)

    assert result.returncode == 0, result.stderr
    reads = sorted((tmp_path / "reads.log").read_text().splitlines())
    assert reads == [f"md5sum current {touched}", f"md5sum source {touched}"]
    assert _receipt(backup) == _hashes(source, stable, touched)


def test_a_destination_file_that_disappears_stops_the_run(tmp_path: Path) -> None:
    """A destination file that the listing cannot find would escape the check."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    relative = "map-ingestion/cache/stable.txt"
    _old_file(source / relative, "stable file")

    result = _run_east_copy(tmp_path, source, backup, remove=relative)

    assert result.returncode == 1
    assert "A selected Dagster file is missing from the East claim." in result.stderr
    assert not (backup / "latest-success").exists()


def test_a_file_that_changes_after_its_hash_is_reused_stops_the_run(tmp_path: Path) -> None:
    """The destination check catches a copy that no longer matches the reused hash."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    relative = "map-ingestion/cache/stable.txt"
    _old_file(source / relative, "stable file")
    assert _run_east_copy(tmp_path, source, backup).returncode == 0
    first = (backup / "latest-success").read_text()

    result = _run_east_copy(tmp_path, source, backup, touch=relative)

    assert result.returncode == 1
    assert "A copied file does not match the receipt. Retry later." in result.stderr
    assert (backup / "latest-success").read_text() == first
    assert (backup / "verified-identities").read_text().splitlines()[0] == first.strip()


def test_a_destination_file_with_the_source_size_and_time_but_other_bytes_is_copied_again(
    tmp_path: Path,
) -> None:
    """The final check finds the bad copy, and the run replaces it and keeps the old one."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    relative = "map-ingestion/cache/stable.txt"
    _old_file(source / relative, "stable file")
    damaged = backup / "current" / relative
    damaged.parent.mkdir(parents=True)
    damaged.write_text("stable fil3")
    stat = (source / relative).stat()
    os.utime(damaged, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    result = _run_east_copy(tmp_path, source, backup)

    assert result.returncode == 0, result.stderr
    assert damaged.read_text() == "stable file"
    run = (backup / "latest-success").read_text().strip()
    assert (backup / f"versions/{run}-repair" / relative).read_text() == "stable fil3"


def test_a_damaged_journal_is_not_copied_from_the_live_source(tmp_path: Path) -> None:
    """Only the staged journal goes to the destination, so the run stops without a receipt."""
    source = _source(tmp_path)
    backup = tmp_path / "backup"
    journal = "map-ingestion-west/reports/survey-areas/state.json"
    _old_file(source / journal, '{"products": {}}\n')
    _old_file(source / "map-ingestion/cache/stable.txt", "stable file")

    result = _run_east_copy(tmp_path, source, backup, damage=journal)

    assert result.returncode == 1
    assert "A second copy cannot repair the East Dagster check result." in result.stderr
    assert (backup / "current" / journal).read_text() == "damaged"
    assert not (backup / "latest-success").exists()
    assert not list((backup / "receipts").glob("*.md5"))


@pytest.mark.parametrize(
    "journal", [b'{"products": {}}\n', bytes(4096), None], ids=["object", "zeros", "bulk-only"]
)
def test_east_only_readback_rejects_a_zero_filled_journal(
    tmp_path: Path, journal: bytes | None
) -> None:
    """Check the captured journal when present and preserve bulk-only readback."""

    backup = tmp_path / "backup"
    receipts = backup / "receipts"
    receipts.mkdir(parents=True)
    run_id = "20261127T041313Z-fixture"
    (backup / "latest-success").write_text(f"{run_id}\n")
    relative = (
        "map-ingestion-west/reports/survey-areas/state.json"
        if journal is not None
        else "bulk.txt"
    )
    payload = journal if journal is not None else b"older bulk backup\n"
    destination = backup / "current" / relative
    destination.parent.mkdir(parents=True)
    destination.write_bytes(payload)
    (receipts / f"{run_id}.md5").write_text(
        f"{hashlib.md5(payload).hexdigest()}  {relative}\n"
    )
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    rclone = fake_bin / "rclone"
    rclone.write_text("#!/bin/sh\nprintf 'Checked destination bytes.\\n'\n")
    rclone.chmod(0o755)

    manifest = yaml.safe_load(
        (ROOT / "storage/k8s/dagster-artifacts-east-readback.job.yaml").read_text()
    )
    script = manifest["spec"]["template"]["spec"]["containers"][0]["args"][0]
    script = script.replace("/tmp/", f"{tmp_path}/").replace("/backup/", f"{backup}/")
    script = script.replace('"${receipt_files}" -ge 50000', '"${receipt_files}" -ge 1')
    env = os.environ | {"PATH": f"{fake_bin}:{os.environ['PATH']}"}
    result = subprocess.run(["bash", "-euc", script], env=env, capture_output=True, text=True)

    if journal == bytes(4096):
        assert result.returncode != 0
        assert "The survey journal does not start with a JSON object." in result.stderr
        assert "Checked destination bytes." not in result.stdout
    else:
        assert result.returncode == 0, result.stderr
        assert "Checked destination bytes." in result.stdout
        assert f"East-only Dagster readback verified receipt {run_id}." in result.stdout


def test_east_copy_logs_rclone_progress_while_it_runs() -> None:
    """A stopped copy must leave its progress in the log.

    rclone logs ``--stats`` at INFO level by default, and its default log level is NOTICE. So
    a copy that ran for hours printed nothing before a node drain stopped it.
    """
    commands = [
        line.strip()
        for line in _east_copy_script().replace("\\\n", " ").splitlines()
        if line.strip().removeprefix("if ! ").startswith("rclone ") and "--stats " in line
    ]

    assert len(commands) == 6
    for command in commands:
        assert "--stats-log-level NOTICE" in command, command
        assert "--stats-one-line" in command, command

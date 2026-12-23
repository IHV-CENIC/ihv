"""Behavior of the ``tmp/`` audit: classes, the deletion plan, and its guarded apply."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from types import SimpleNamespace
from typing import cast

import pytest

from dev.tools.tmp_audit import apply as audit_apply
from dev.tools.tmp_audit import cli as audit_cli
from dev.tools.tmp_audit import gitcheck
from dev.tools.tmp_audit import names
from dev.tools.tmp_audit import plan as audit_plan
from dev.tools.tmp_audit import walk as audit_walk
from tests.support.git_repository_support import isolated_git_repository

DAY = audit_plan.DAY
NOW = 2_000_000_000.0
STALE = "tmp/tasks/dev/stale-1101"
HISTORY = "tmp/tasks/dev/history-1201"
ACTIVE = "tmp/tasks/dev/active-1222"
SCRIPTED = "tmp/tasks/dev/scripted-1101"


def touch_tree(root: Path, age_days: float, now: float = NOW) -> None:
    """Set the time of each file and folder below and at a root to an age before ``now``."""

    stamp = now - age_days * DAY
    for folder, _dirs, files in os.walk(root):
        for name in files:
            os.utime(Path(folder) / name, (stamp, stamp), follow_symlinks=False)
        os.utime(folder, (stamp, stamp))


def write(path: Path, text: str = "x\n") -> Path:
    """Write a file and its parent folders."""

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def stamp_file(path: Path, age_days: float, text: str = "x\n") -> Path:
    """Write a file and set its content time to an age before ``NOW``."""

    write(path, text)
    stamp = NOW - age_days * DAY
    os.utime(path, (stamp, stamp))
    return path


def run_git(root: Path, *args: str) -> str:
    """Run Git in a repository and return its output."""

    command = ["git", "-C", str(root), *args]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def track(root: Path, name: str, text: str) -> Path:
    """Write a file of a repository and add it to the index, so ``git grep`` reads it."""

    path = write(root / name, text)
    run_git(root, "add", name)
    return path


def clone(source: Path, destination: Path) -> Path:
    """Return a clone of a one-commit repository, so a remote holds each of its commits."""

    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
    if not (source / ".git").exists():
        subprocess.run(["git", "init", "-q", str(source)], check=True)
        write(source / "file.txt")
        run_git(source, "add", "file.txt")
        run_git(source, *identity, "commit", "-q", "-m", "base")
    subprocess.run(["git", "clone", "-q", str(source), str(destination)], check=True)
    return destination


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return a repository whose records cite some task folders under an ignored ``tmp/``."""

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    root = isolated_git_repository(monkeypatch)(
        tmp_path / "repo",
        {
            ".gitignore": "tmp/\n",
            "TODO.md": "- [ ] Open item. [Record](tmp/tasks/dev/open-1222/README.md)\n",
            "map/TODO.md": "- [ ] Area item. [Run](../tmp/tasks/map/area-1201/README.md)\n",
            "CHANGELOG.md": f"- Done. [Record]({HISTORY}/README.md)\n",
            "docs/GUIDE.md": "See [evidence](../tmp/tasks/k8s/cited-1201/result.json).\n",
            "docs/OLD.md": (
                f"[Pinned](https://example.invalid/-/blob/0123456789ab/{STALE}/README.md)\n"
            ),
            "dev/README.md": "Development tools.\n",
            "k8s/README.md": "Cluster tools.\n",
        },
    )
    run_git(root, "config", "user.name", "Test")
    run_git(root, "config", "user.email", "test@example.invalid")
    run_git(root, "commit", "-q", "-m", "base")
    tasks = root / "tmp/tasks"
    for name in ("dev/open-1222", "map/area-1201", "dev/history-1201", "k8s/cited-1201"):
        write(tasks / name / "README.md")
    write(root / HISTORY / "run.log", "log\n" * 100)
    write(tasks / "k8s/cited-1201/result.json", "{}\n")
    write(root / STALE / "README.md")
    write(root / STALE / "out.txt", "out\n" * 50)
    write(root / STALE / "node_modules/pkg/index.js")
    write(root / ACTIVE / "README.md")
    write(tasks / "dev/media-1101/DJI_20260723141823_0005_D.MP4", "video\n")
    write(tasks / "loose-2026-11-17/notes.md")
    write(root / "tmp/report.csv", "a,b\n")
    touch_tree(root / "tmp", 40)
    touch_tree(root / ACTIVE, 1)
    return root


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the clock of the command to ``NOW``, the time that the fixture ages count from."""

    monkeypatch.setattr(audit_apply, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(audit_cli, "time", SimpleNamespace(time=lambda: NOW))


def audit(
    root: Path, keep: audit_plan.Keep = audit_plan.DEFAULT_KEEP
) -> dict[str, audit_plan.Unit]:
    """Return the audit units of a repository by path."""

    survey = audit_plan.survey(root, names.mentions(root), now=NOW, min_age_days=14, keep=keep)
    return {unit.path: unit for unit in survey.units}


def planned(
    root: Path, keep: audit_plan.Keep = audit_plan.DEFAULT_KEEP
) -> list[audit_plan.Entry]:
    """Return the deletion plan of a repository."""

    return audit_plan.plan(audit(root, keep).values(), root, keep)


def planned_paths(root: Path, keep: audit_plan.Keep = audit_plan.DEFAULT_KEEP) -> set[str]:
    """Return the paths of the deletion plan of a repository."""

    return {str(entry["path"]) for entry in planned(root, keep)}


def scripted_unit(root: Path, script: str = "print(1)\n") -> Path:
    """Write a stale unit with scripts, the Markdown files beside them, and other files."""

    unit = root / SCRIPTED
    write(unit / "run.py", script)
    write(unit / "NOTES.md")
    write(unit / "data.bin", "d\n" * 100)
    write(unit / "out/result.json", "{}\n")
    write(unit / "out/summary.md")
    write(unit / "tools/check.sh", "true\n")
    write(unit / "tools/README.md")
    write(unit / "tools/log.txt")
    touch_tree(unit, 40)
    return unit


def run_apply(
    root: Path,
    entries: Iterable[Mapping[str, object]],
    *,
    scratch_base: Path | None = None,
    created: float = NOW,
) -> dict[str, str]:
    """Return the result of apply for each entry path, for a plan made at ``created``."""

    results = audit_apply.apply(root, entries, created=created, scratch_base=scratch_base)
    return {path: str(outcome) for path, outcome in results}


def pads(root: Path, sessions: Path) -> dict[str, audit_plan.Scratchpad]:
    """Return the session folder rows of a survey by folder name."""

    survey = audit_plan.survey(root, {}, now=NOW, min_age_days=14, scratch_base=sessions)
    return {pad.path.name: pad for pad in survey.pads}


def cli(repo: Path, tmp_path: Path) -> list[str]:
    """Return the options that point the command at a repository and an empty session root."""

    sessions = tmp_path / "sessions"
    sessions.mkdir(exist_ok=True)
    return ["--repo", str(repo), "--scratchpads", str(sessions)]


def write_plan(repo: Path, tmp_path: Path, *options: str) -> tuple[Path, str]:
    """Write a plan with the command, and return the plan file and its SHA-256 sum."""

    plan_file = tmp_path / "plan.json"
    assert audit_cli.main([*cli(repo, tmp_path), *options, "--plan", str(plan_file)]) == 0
    return plan_file, hashlib.sha256(plan_file.read_bytes()).hexdigest()


def session_entry(path: Path) -> audit_plan.Entry:
    """Return a plan entry for a scratchpad session folder as it is now."""

    return audit_plan.entry(str(path), str(path), audit_walk.walk(path), "x")


def test_units_are_task_folders_and_loose_entries(repo: Path) -> None:
    """Task folders below an area, dated task folders, and loose entries are units."""

    paths = set(audit(repo))

    assert "tmp/tasks/dev/open-1222" in paths
    assert "tmp/tasks/loose-2026-11-17" in paths
    assert "tmp/report.csv" in paths
    assert "tmp/tasks/dev" not in paths


def test_areas_are_the_top_level_folders_of_the_repository(repo: Path) -> None:
    """A task folder with subfolders is one unit, and the moved ``yolo`` area still splits."""

    write(repo / "tmp/tasks/rebase-1117/step-1/README.md")
    write(repo / "tmp/tasks/rebase-1117/step-2/README.md")
    write(repo / "tmp/tasks/yolo/labels-1101/README.md")

    paths = set(audit(repo))

    assert "tmp/tasks/rebase-1117" in paths
    assert "tmp/tasks/rebase-1117/step-1" not in paths
    assert "tmp/tasks/yolo/labels-1101" in paths


def test_classes_follow_citations_and_age(repo: Path) -> None:
    """TODO lists and other tracked files keep a unit, CHANGELOG makes it history."""

    units = audit(repo)

    assert units["tmp/tasks/dev/open-1222"].kind == "cited"
    assert units["tmp/tasks/map/area-1201"].kind == "cited"
    assert units["tmp/tasks/k8s/cited-1201"].kind == "cited"
    assert units[HISTORY].kind == "history"
    assert units[STALE].kind == "stale"
    assert units[ACTIVE].kind == "active"
    assert units["tmp/tasks/dev/media-1101"].kind == "media"


def test_a_permalink_is_not_a_local_citation(repo: Path) -> None:
    """A link to a file at a commit on the Git host does not keep the local copy."""

    assert audit(repo)[STALE].citations == ()


@pytest.mark.parametrize(
    ("name", "mention"), [("run.log", "run.log:3"), ("run log.txt", "run%20log.txt")]
)
def test_a_line_number_or_url_escape_still_names_a_file(
    repo: Path, name: str, mention: str
) -> None:
    """A CHANGELOG link with a line number or a URL escape keeps the history file it names."""

    write(repo / HISTORY / name)
    write(repo / "CHANGELOG.md", f"- Done. [File]({HISTORY}/{mention})\n")

    assert f"{HISTORY}/{name}" not in planned_paths(repo)


def test_caches_count_inside_a_unit(repo: Path) -> None:
    """A reproducible cache folder counts as cache bytes of its unit."""

    unit = audit(repo)[STALE]

    assert unit.facts.cache_size > 0
    assert unit.facts.size > unit.facts.cache_size


def test_a_capture_in_a_cache_or_a_copy_makes_the_unit_media(
    repo: Path, tmp_path: Path
) -> None:
    """A capture-like file counts in a cache folder and in a repository copy too."""

    write(repo / "tmp/tasks/dev/cached-1101/.cache/DJI_0001.MP4", "video\n")
    copy = clone(tmp_path / "upstream", repo / "tmp/tasks/dev/copied-1101/checkout")
    write(copy / "IMG_0001.HEIC", "photo\n")

    units = audit(repo)

    assert units["tmp/tasks/dev/cached-1101"].kind == "media"
    assert units["tmp/tasks/dev/copied-1101"].kind == "media"


def test_recent_work_in_a_copy_makes_the_unit_active(repo: Path, tmp_path: Path) -> None:
    """A recent change to a file in a repository copy keeps its unit active."""

    copy = clone(tmp_path / "upstream", repo / "tmp/tasks/dev/copied-1101/checkout")
    stamp_file(copy / "file.txt", 1, "edit\n")

    assert audit(repo)["tmp/tasks/dev/copied-1101"].kind == "active"


def test_a_file_is_new_when_made_in_the_minute_of_its_last_change() -> None:
    """A file is new when its birth time is in the minute of its newer change, or unknown."""

    def info(**times: float) -> os.stat_result:
        """Return a stand-in for the file facts that ``is_new`` reads."""

        return cast(os.stat_result, SimpleNamespace(**times))

    assert audit_walk.is_new(info(st_birthtime=100.0, st_mtime=150.0, st_ctime=150.0))
    assert not audit_walk.is_new(info(st_birthtime=100.0, st_mtime=1000.0, st_ctime=1000.0))
    assert audit_walk.is_new(info(st_birthtime=5000.0, st_mtime=100.0, st_ctime=5000.0))
    assert audit_walk.is_new(info(st_mtime=1000.0, st_ctime=1000.0))


def test_a_copy_that_keeps_old_times_counts_from_its_arrival(tmp_path: Path) -> None:
    """A file that a copy gave an old content time still counts as work of today."""

    source = write(tmp_path / "source/run.py")
    old = time.time() - 40 * DAY
    os.utime(source, (old, old))
    copy = tmp_path / "copy/run.py"
    copy.parent.mkdir()
    shutil.copy2(source, copy)

    assert copy.stat().st_mtime == pytest.approx(old)
    assert audit_walk.walk(copy.parent).last_work() > time.time() - 600


def test_a_copy_into_many_units_in_one_minute_is_work(repo: Path, tmp_path: Path) -> None:
    """Only a content change can be part of a bulk rewrite, so a copy of old files is work."""

    source = write(tmp_path / "source/run.py")
    old = time.time() - 40 * DAY
    os.utime(source, (old, old))
    units = [f"tmp/tasks/dev/restored-{number:02}" for number in range(audit_plan.BULK_UNITS)]
    for unit in units:
        (repo / unit).mkdir(parents=True)
        shutil.copy2(source, repo / unit / "run.py")

    survey = audit_plan.survey(repo, names.mentions(repo), now=time.time(), min_age_days=14)

    kinds = {unit.path: unit.kind for unit in survey.units}
    assert {kinds[unit] for unit in units} == {"active"}


def test_system_files_and_bulk_writes_do_not_make_a_unit_active(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new ``.DS_Store`` and a rewrite of old files of many units leave old units stale."""

    monkeypatch.setattr(audit_walk, "is_new", lambda info: False)
    stamp_file(repo / STALE / ".DS_Store", 0.5)
    for number in range(audit_plan.BULK_UNITS):
        stamp_file(repo / f"tmp/tasks/dev/bulk-{number:02}/README.md", 2)

    units = audit(repo)

    assert units[STALE].kind == "stale"
    assert units["tmp/tasks/dev/bulk-00"].kind == "stale"
    assert units[ACTIVE].kind == "active"


def test_new_files_in_many_units_keep_them_active(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Files that were made in the minute of their last change are work, also in a burst."""

    monkeypatch.setattr(audit_walk, "is_new", lambda info: True)
    for number in range(audit_plan.BULK_UNITS):
        stamp_file(repo / f"tmp/tasks/dev/new-{number:02}/README.md", 2)

    assert audit(repo)["tmp/tasks/dev/new-00"].kind == "active"


def test_a_record_of_a_kept_unit_cites_another_unit(repo: Path) -> None:
    """A README of an active unit that names a stale unit keeps it, as a tracked file does."""

    stamp_file(repo / ACTIVE / "README.md", 1, f"Evidence: {STALE}/out.txt\n")

    unit = audit(repo)[STALE]

    assert unit.kind == "cited"
    assert unit.citations == (f"{ACTIVE}/README.md",)


def test_a_relative_link_in_a_record_cites_a_unit(repo: Path) -> None:
    """A relative Markdown link in a kept record names the unit that it points to."""

    stamp_file(repo / ACTIVE / "README.md", 1, "[Output](../stale-1101/out.txt)\n")

    assert audit(repo)[STALE].kind == "cited"


def test_stale_units_that_name_each_other_stay_stale(repo: Path) -> None:
    """Two stale units that name each other do not keep each other."""

    pair = "tmp/tasks/dev/pair-1101"
    write(repo / STALE / "README.md", f"See {pair}/README.md.\n")
    write(repo / pair / "README.md", f"See {STALE}/README.md.\n")
    touch_tree(repo / STALE, 40)
    touch_tree(repo / pair, 40)

    units = audit(repo)

    assert units[STALE].kind == "stale"
    assert units[pair].kind == "stale"


def test_the_kept_record_of_a_history_unit_cites_another_unit(repo: Path) -> None:
    """The top-level README of a history unit stays, so a unit that it names stays too."""

    stamp_file(repo / HISTORY / "README.md", 40, f"Input: {STALE}/out.txt\n")

    assert audit(repo)[STALE].kind == "cited"


def test_a_record_that_names_its_own_unit_keeps_no_artifact(repo: Path) -> None:
    """A history README that links to its own log keeps neither the log nor its unit."""

    stamp_file(repo / HISTORY / "README.md", 40, "[Log](run.log)\n")

    assert audit(repo)[HISTORY].kind == "history"
    assert f"{HISTORY}/run.log" in planned_paths(repo)


def test_a_saved_report_names_no_unit(repo: Path) -> None:
    """A saved report of this command starts with its mark, so its paths keep no unit."""

    stamp_file(repo / ACTIVE / "report.md", 1, f"{names.REPORT_MARK}\n- {STALE}\n")

    assert audit(repo)[STALE].kind == "stale"


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("CHANGELOG.before.md", "stale"),
        ("changelog-proposed.md", "stale"),
        ("commit-map-TODO.md", "stale"),
        ("mastodon.md", "cited"),
        ("todo_sync.py", "cited"),
    ],
)
def test_a_copy_of_a_todo_or_changelog_file_names_nothing(
    repo: Path, name: str, kind: str
) -> None:
    """A Markdown copy or draft of a TODO or CHANGELOG file keeps no unit. A script does."""

    stamp_file(repo / ACTIVE / name, 1, f"- [x] Done. [Record]({STALE}/README.md)\n")

    assert audit(repo)[STALE].kind == kind


def test_the_plan_deletes_stale_units_and_history_artifacts(repo: Path) -> None:
    """The plan deletes a stale unit whole and only the artifacts of a history unit."""

    units = {str(entry["path"]): entry["unit"] for entry in planned(repo)}

    assert units[STALE] == STALE
    assert units[f"{HISTORY}/run.log"] == HISTORY
    assert f"{HISTORY}/README.md" not in units
    assert not any(path.startswith("tmp/tasks/dev/open-1222") for path in units)
    assert not any(path.startswith("tmp/tasks/dev/media-1101") for path in units)
    assert not any(path.startswith(ACTIVE) for path in units)


def test_the_plan_keeps_the_top_level_records_of_a_history_unit(repo: Path) -> None:
    """Markdown files at the top of a history unit stay, also when nothing names them."""

    stamp_file(repo / HISTORY / "notes.md", 40)
    stamp_file(repo / HISTORY / "logs/notes.md", 40)

    paths = planned_paths(repo)

    assert f"{HISTORY}/notes.md" not in paths
    assert f"{HISTORY}/logs" in paths


def test_apply_deletes_each_unchanged_planned_path(repo: Path) -> None:
    """Apply deletes every planned path when nothing changed after the plan."""

    results = run_apply(repo, planned(repo))

    assert all(result.startswith("deleted") for result in results.values())
    assert not (repo / STALE).exists()
    assert not (repo / HISTORY / "run.log").exists()
    assert (repo / HISTORY / "README.md").exists()
    assert (repo / "tmp/tasks/dev/open-1222/README.md").exists()


def test_apply_gives_each_result_before_it_checks_the_next_entry(repo: Path) -> None:
    """Apply yields each result when it is known, so a stopped run shows what it deleted."""

    results = audit_apply.apply(repo, planned(repo), created=NOW)

    path, result = next(results)

    assert path == "tmp/report.csv"
    assert result.deleted
    assert str(result).startswith("deleted ")
    assert (repo / STALE).exists()


def test_apply_stops_at_the_first_path_that_changed(repo: Path) -> None:
    """A path that changed after the plan stays, and apply deletes nothing after it."""

    entries = planned(repo)
    changed = write(repo / HISTORY / "run.log", "new log\n")
    os.utime(changed, (NOW - DAY, NOW - DAY))

    results = run_apply(repo, entries)

    assert results[f"{HISTORY}/run.log"] == "skipped: changed after the plan"
    assert results[STALE] == "not reached"
    assert (repo / HISTORY / "run.log").exists()
    assert (repo / STALE).exists()


def test_apply_looks_again_just_before_the_deletion(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file that arrives during the checks of an entry stops its deletion."""

    entries = [entry for entry in planned(repo) if entry["path"] == STALE]
    check = audit_apply.risks

    def busy(facts: audit_walk.Facts, base: Path) -> tuple[str, ...]:
        """Check the copies as apply does, while another session writes a file."""

        write(repo / STALE / "late.txt", "late\n")
        return check(facts, base)

    monkeypatch.setattr(audit_apply, "risks", busy)

    assert run_apply(repo, entries) == {STALE: "skipped: changed during the checks"}
    assert (repo / STALE / "README.md").exists()


def test_apply_keeps_history_artifacts_when_the_unit_changed_after_the_plan(
    repo: Path,
) -> None:
    """A file that changed in a history unit after the plan keeps each artifact of the unit."""

    entries = planned(repo)
    stamp_file(repo / HISTORY / "notes.md", -0.01)

    results = run_apply(repo, entries)

    assert (
        results[f"{HISTORY}/run.log"] == "skipped: a file in its unit changed after the plan"
    )
    assert (repo / HISTORY / "run.log").exists()


def test_apply_stops_when_a_deletion_fails(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A deletion that the file system refuses gives its error and stops apply."""

    def refuse(path: Path) -> None:
        """Refuse a folder deletion as a read-only folder does."""

        raise PermissionError(13, "Permission denied", str(path))

    entries = planned(repo)
    monkeypatch.setattr(audit_apply.shutil, "rmtree", refuse)

    results = run_apply(repo, entries)

    assert results[STALE].startswith("failed: ")
    assert results["tmp/tasks/loose-2026-11-17"] == "not reached"


@pytest.mark.parametrize(
    ("path", "unit", "result"),
    [
        ("docs/GUIDE.md", "docs", "skipped: not a path below tmp/"),
        ("tmp/../docs", "tmp/../docs", "skipped: not a normal path in its unit"),
        ("tmp/tasks/dev/open-1222", STALE, "skipped: not a normal path in its unit"),
    ],
)
def test_apply_refuses_an_entry_that_is_not_a_normal_path_below_tmp(
    repo: Path, path: str, unit: str, result: str
) -> None:
    """A plan entry outside ``tmp/``, with ``..``, or outside its unit is never deleted."""

    entry = {"path": path, "unit": unit, "files": 1, "bytes": 1, "latest": NOW, "reason": "x"}

    assert run_apply(repo, [entry]) == {path: result}
    assert (repo / "docs/GUIDE.md").exists()
    assert (repo / "tmp/tasks/dev/open-1222/README.md").exists()


def test_apply_never_deletes_a_capture(repo: Path) -> None:
    """An entry for a unit with a capture-like file is refused, even with matching facts."""

    unit = "tmp/tasks/dev/media-1101"
    entry = audit_plan.entry(unit, unit, audit_walk.walk(repo / unit), "x")

    assert run_apply(repo, [entry]) == {unit: "skipped: it holds a capture-like file"}
    assert (repo / unit).exists()


def test_apply_never_deletes_a_copy_with_work(repo: Path, tmp_path: Path) -> None:
    """An entry for a unit whose repository copy holds work is refused, even unchanged."""

    unit = "tmp/tasks/dev/dirty-1101"
    copy = clone(tmp_path / "upstream", repo / unit / "checkout")
    write(copy / "notes.txt", "work\n")
    entry = audit_plan.entry(unit, unit, audit_walk.walk(repo / unit), "x")

    assert run_apply(repo, [entry]) == {unit: f"skipped: {unit}/checkout: untracked files"}
    assert (copy / "notes.txt").exists()


def test_apply_never_deletes_a_tracked_file(repo: Path) -> None:
    """A path below ``tmp/`` that Git tracks stays, because a checkout of a commit needs it."""

    unit = "tmp/tasks/dev/forced-1101"
    write(repo / unit / "README.md")
    run_git(repo, "add", "-f", f"{unit}/README.md")
    entry = audit_plan.entry(unit, unit, audit_walk.walk(repo / unit), "x")

    assert run_apply(repo, [entry]) == {unit: "skipped: Git tracks a file in it"}
    assert (repo / unit / "README.md").exists()


def test_apply_refuses_a_path_through_a_link(repo: Path, tmp_path: Path) -> None:
    """A plan entry below a linked folder in ``tmp/`` is never deleted."""

    outside = write(tmp_path / "outside/keep.txt")
    (repo / "tmp/tasks/linked").symlink_to(outside.parent)
    entry = {
        "path": "tmp/tasks/linked/keep.txt",
        "unit": "tmp/tasks/linked",
        "files": 1,
        "bytes": 2,
        "latest": NOW,
        "reason": "x",
    }

    results = run_apply(repo, [entry])

    assert outside.exists()
    assert results["tmp/tasks/linked/keep.txt"] == "skipped: a link is on the way to it"


def test_apply_skips_a_path_that_became_cited(repo: Path) -> None:
    """A unit that a tracked file cites after the plan stays."""

    entries = planned(repo)
    track(repo, "docs/NEW.md", f"[x](../{STALE}/README.md)\n")

    results = run_apply(repo, entries)

    assert results[STALE] == "skipped: a file names it"
    assert (repo / STALE / "README.md").exists()


def test_apply_skips_a_unit_that_a_record_names_after_the_plan(repo: Path) -> None:
    """A kept record that names a planned unit after the plan keeps that unit."""

    entries = planned(repo)
    stamp_file(repo / ACTIVE / "README.md", 1, f"Next: {STALE}/README.md\n")

    results = run_apply(repo, entries)

    assert results[STALE] == "skipped: a file names it"
    assert (repo / STALE / "README.md").exists()


def test_apply_keeps_history_when_a_tracked_file_names_its_unit(repo: Path) -> None:
    """A file other than a CHANGELOG that names a unit after the plan keeps its artifacts."""

    entries = planned(repo)
    track(repo, "docs/NEW.md", f"[x](../{HISTORY}/README.md)\n")

    results = run_apply(repo, entries)

    assert results[f"{HISTORY}/run.log"] == (
        "skipped: a file other than a CHANGELOG names its unit"
    )
    assert (repo / HISTORY / "run.log").exists()


def test_apply_keeps_a_stale_unit_with_a_file_from_after_the_plan(repo: Path) -> None:
    """A file that arrives between the survey and the plan step keeps its whole unit."""

    units = audit(repo)
    stamp_file(repo / STALE / "input.json", -0.01)
    entries = [
        entry for entry in audit_plan.plan(units.values(), repo) if entry["path"] == STALE
    ]

    results = run_apply(repo, entries)

    assert results == {STALE: "skipped: a file in its unit changed after the plan"}
    assert (repo / STALE / "input.json").exists()


def test_apply_skips_a_unit_whose_cache_changed_after_the_plan(repo: Path) -> None:
    """A change inside a cache of a planned unit stops its deletion."""

    entries = planned(repo)
    stamp_file(repo / STALE / "node_modules/pkg/index.js", 1)

    results = run_apply(repo, entries)

    assert results[STALE] == "skipped: changed after the plan"
    assert (repo / STALE / "README.md").exists()


@pytest.mark.usefixtures("clock")
def test_the_plan_command_prints_the_sum_of_the_plan_file(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The plan step writes the plan as JSON and prints the SHA-256 sum that apply needs."""

    plan_file, digest = write_plan(repo, tmp_path)

    saved = json.loads(plan_file.read_text(encoding="utf-8"))
    assert f"sha256: {digest}" in capsys.readouterr().out
    assert saved["tmp_audit"] == "plan"
    assert saved["created"] == NOW
    assert any(entry["path"] == STALE for entry in saved["entries"])


@pytest.mark.usefixtures("clock")
@pytest.mark.parametrize("approve", [None, "0" * 64])
def test_apply_needs_the_sum_of_the_approved_plan(
    repo: Path, tmp_path: Path, approve: str | None
) -> None:
    """Apply without the SHA-256 sum of the plan file, or with another sum, deletes nothing."""

    plan_file, _digest = write_plan(repo, tmp_path)
    options = ["--approve", approve] if approve else []

    assert audit_cli.main([*cli(repo, tmp_path), "--apply", str(plan_file), *options]) == 2
    assert (repo / "tmp/report.csv").exists()
    assert (repo / STALE).exists()


def test_apply_refuses_a_file_that_is_not_a_plan(repo: Path, tmp_path: Path) -> None:
    """A JSON file without the plan mark and fields deletes nothing, even with its sum."""

    other = write(tmp_path / "other.json", json.dumps({"entries": [{"path": STALE}]}))
    digest = hashlib.sha256(other.read_bytes()).hexdigest()

    status = audit_cli.main([*cli(repo, tmp_path), "--apply", str(other), "--approve", digest])

    assert status == 2
    assert (repo / STALE).exists()


@pytest.mark.usefixtures("clock")
def test_apply_reads_the_citation_folders_of_the_plan(repo: Path, tmp_path: Path) -> None:
    """A note in a plan's citation folder that names a unit after the plan keeps the unit."""

    notes = tmp_path / "notes"
    notes.mkdir()
    plan_file, digest = write_plan(repo, tmp_path, "--cite-dir", str(notes))
    write(notes / "memory.md", f"See {STALE}/README.md.\n")

    status = audit_cli.main(
        [*cli(repo, tmp_path), "--apply", str(plan_file), "--approve", digest]
    )

    assert status == 1
    assert not (repo / HISTORY / "run.log").exists()
    assert (repo / STALE / "README.md").exists()
    assert (repo / "tmp/tasks/loose-2026-11-17/notes.md").exists()


@pytest.mark.parametrize("value", ["0", "nan"])
def test_the_minimum_age_is_one_day_or_more(repo: Path, value: str) -> None:
    """A minimum age below one day, or no number, is refused, so a plan keeps today's work."""

    with pytest.raises(SystemExit):
        audit_cli.main(["--repo", str(repo), "--min-age-days", value])


def test_scratchpads_report_size_and_age(repo: Path, tmp_path: Path) -> None:
    """Each session scratchpad folder reports its size and the age of its newest file."""

    sessions = tmp_path / "s"
    write(sessions / "111/scratchpad/a.py", "print(1)\n")
    write(sessions / "222/scratchpad/b.log", "log\n")
    touch_tree(sessions / "111", 10)
    touch_tree(sessions / "222", 0.1)

    rows = pads(repo, sessions)

    assert rows["111"].age_days == pytest.approx(10, abs=0.01)
    assert rows["222"].age_days < 1
    assert rows["111"].facts.size > 0
    assert rows["111"].facts.code_files == 1


def test_a_scratchpad_with_a_capture_is_held(repo: Path, tmp_path: Path) -> None:
    """A session folder that holds a capture-like file stays out of the plan."""

    sessions = tmp_path / "s"
    write(sessions / "333/scratchpad/DJI_20260723141823_0005_D.MP4", "video\n")
    touch_tree(sessions / "333", 30)

    assert pads(repo, sessions)["333"].held == ("a capture-like file",)


def test_only_a_folder_with_a_scratchpad_is_a_session(repo: Path, tmp_path: Path) -> None:
    """A link, or a folder without a ``scratchpad`` folder, is not a session of the root."""

    sessions = tmp_path / "s"
    outside = write(tmp_path / "outside/scratchpad/run.py")
    touch_tree(outside.parent.parent, 30)
    (sessions / "plain").mkdir(parents=True)
    write(sessions / "plain/run.py")
    touch_tree(sessions / "plain", 30)
    (sessions / "link").symlink_to(outside.parent.parent)

    assert pads(repo, sessions) == {}


@pytest.mark.usefixtures("clock")
def test_the_plan_lists_only_old_scratchpads_that_no_file_names(
    repo: Path, tmp_path: Path
) -> None:
    """A session folder joins the plan after seven days, unless a file names it."""

    sessions = tmp_path / "tmp/s"
    for name, age in (("old", 10), ("named", 10), ("recent", 3)):
        write(sessions / name / "scratchpad/out.txt", "1\n")
        touch_tree(sessions / name, age)
    notes = tmp_path / "notes"
    write(notes / "memory.md", f"See /{names.scratch_key(sessions / 'named')}/scratchpad.\n")
    plan_file = tmp_path / "plan.json"
    options = ["--repo", str(repo), "--scratchpads", str(sessions), "--min-age-days", "1"]
    options += ["--include-scratchpads", "--cite-dir", str(notes)]

    assert audit_cli.main([*options, "--plan", str(plan_file)]) == 0

    entries = json.loads(plan_file.read_text(encoding="utf-8"))["entries"]
    paths = {entry["path"] for entry in entries}
    assert str(sessions / "old") in paths
    assert str(sessions / "named") not in paths
    assert str(sessions / "recent") not in paths


@pytest.mark.usefixtures("clock")
def test_apply_uses_the_scratchpad_root_of_the_plan(repo: Path, tmp_path: Path) -> None:
    """Apply reads the scratchpad root from the approved plan, not from its own options."""

    sessions = tmp_path / "s"
    write(sessions / "old/scratchpad/out.txt", "1\n")
    touch_tree(sessions / "old", 20)
    other = tmp_path / "other"
    other.mkdir()
    plan_file = tmp_path / "plan.json"
    options = ["--repo", str(repo), "--scratchpads", str(sessions), "--include-scratchpads"]
    assert audit_cli.main([*options, "--plan", str(plan_file)]) == 0
    digest = hashlib.sha256(plan_file.read_bytes()).hexdigest()

    status = audit_cli.main(
        ["--repo", str(repo), "--scratchpads", str(other), "--apply", str(plan_file)]
        + ["--approve", digest]
    )

    assert status == 0
    assert not (sessions / "old").exists()


def test_apply_waits_seven_days_before_it_deletes_a_scratchpad(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Apply deletes a session folder only seven days after its newest change."""

    sessions = tmp_path / "s"
    write(sessions / "111/scratchpad/run.py", "print(1)\n")
    entries = [session_entry(sessions / "111")]
    newest = audit_walk.walk(sessions / "111").latest

    def clock_at(days: float) -> None:
        """Set the clock of the command to some days after the newest change."""

        monkeypatch.setattr(
            audit_apply, "time", SimpleNamespace(time=lambda: newest + days * DAY)
        )

    clock_at(6.9)
    first = run_apply(repo, entries, scratch_base=sessions)
    clock_at(7.1)
    second = run_apply(repo, entries, scratch_base=sessions)

    assert first == {str(sessions / "111"): "skipped: changed in the last 7 days"}
    assert second[str(sessions / "111")].startswith("deleted")
    assert not (sessions / "111").exists()


def test_apply_refuses_a_scratchpad_entry_that_is_not_a_session_folder(
    repo: Path, tmp_path: Path
) -> None:
    """Apply deletes a scratchpad path only when it is a session folder below the root."""

    sessions = tmp_path / "s"
    write(sessions / "111/scratchpad/a.py")
    write(sessions / "plain/keep.txt")
    outside = write(tmp_path / "outside/scratchpad/keep.txt")
    (sessions / "link").symlink_to(outside.parent.parent)
    paths = [sessions / "..", sessions, sessions / "111/scratchpad", sessions / "link"]
    paths += [sessions / "plain", outside.parent.parent]

    results = [
        run_apply(repo, [session_entry(path)], scratch_base=sessions)[str(path)]
        for path in paths
    ]

    assert results == [
        "skipped: not a normal path in its unit",
        "skipped: not a session folder of the scratchpad root",
        "skipped: not a session folder of the scratchpad root",
        "skipped: not a session folder of the scratchpad root",
        "skipped: not a session folder of the scratchpad root",
        "skipped: not a session folder of the scratchpad root",
    ]
    assert (sessions / "111/scratchpad/a.py").exists()
    assert (sessions / "plain/keep.txt").exists()
    assert outside.exists()


def test_a_copy_with_work_keeps_its_unit_out_of_the_plan(repo: Path, tmp_path: Path) -> None:
    """A clean clone goes with its stale unit, and a clone with a new file keeps its unit."""

    upstream = tmp_path / "upstream"
    clean = clone(upstream, repo / "tmp/tasks/dev/clean-1101/checkout")
    (clean / "node_modules").symlink_to(tmp_path)
    write(clean / ".git/info/exclude", ".venv/\n")
    write(clean / ".venv/bin/python")
    dirty = clone(upstream, repo / "tmp/tasks/dev/dirty-1101/checkout")
    write(dirty / "notes.txt", "work\n")

    units = audit(repo)
    paths = planned_paths(repo)

    assert units["tmp/tasks/dev/clean-1101"].facts.copy_size > 0
    assert "tmp/tasks/dev/clean-1101" in paths
    assert "tmp/tasks/dev/dirty-1101" not in paths
    assert units["tmp/tasks/dev/dirty-1101"].risks == (
        "tmp/tasks/dev/dirty-1101/checkout: untracked files",
    )


def test_a_copy_with_an_ignored_file_keeps_its_unit(repo: Path, tmp_path: Path) -> None:
    """An ignored file in a repository copy is work that Git does not hold, unless a cache."""

    copy = clone(tmp_path / "upstream", repo / "tmp/tasks/dev/ignored-1101/checkout")
    write(copy / ".git/info/exclude", "node_modules/\ntmp/\n")
    write(copy / "node_modules/pkg/index.js")
    write(copy / "tmp/notes.txt", "work\n")

    unit = audit(repo)["tmp/tasks/dev/ignored-1101"]

    assert unit.risks == (
        "tmp/tasks/dev/ignored-1101/checkout: ignored files that Git does not hold",
    )


def test_a_copy_inside_a_cache_is_checked_for_work(repo: Path, tmp_path: Path) -> None:
    """A repository copy inside a cache folder can hold work, so its unit stays."""

    copy = clone(tmp_path / "upstream", repo / "tmp/tasks/dev/cachecopy-1101/.cache/checkout")
    write(copy / "notes.txt", "work\n")

    assert audit(repo)["tmp/tasks/dev/cachecopy-1101"].risks == (
        "tmp/tasks/dev/cachecopy-1101/.cache/checkout: untracked files",
    )


def test_a_bare_repository_keeps_its_unit(repo: Path) -> None:
    """A bare repository can hold the only copy of pushed commits, so its unit stays."""

    subprocess.run(
        ["git", "init", "-q", "--bare", str(repo / "tmp/tasks/dev/bare-1101/origin.git")],
        check=True,
    )

    assert audit(repo)["tmp/tasks/dev/bare-1101"].risks == (
        "tmp/tasks/dev/bare-1101/origin.git: a bare repository",
    )


def test_a_locked_worktree_keeps_its_unit(repo: Path) -> None:
    """A lock on a worktree means that a session still needs it."""

    checkout = repo / "tmp/tasks/dev/locked-1101/checkout"
    run_git(repo, "worktree", "add", "-q", "--detach", str(checkout), "HEAD")
    run_git(repo, "worktree", "lock", str(checkout))

    assert audit(repo)["tmp/tasks/dev/locked-1101"].risks == (
        "tmp/tasks/dev/locked-1101/checkout: a locked worktree",
    )


def test_a_clone_with_linked_worktrees_keeps_its_unit(repo: Path, tmp_path: Path) -> None:
    """A clone holds the records of its linked worktrees, so its unit stays."""

    checkout = clone(tmp_path / "upstream", repo / "tmp/tasks/dev/linked-1101/checkout")
    run_git(checkout, "worktree", "add", "-q", "--detach", str(tmp_path / "linked"), "HEAD")

    assert audit(repo)["tmp/tasks/dev/linked-1101"].risks == (
        "tmp/tasks/dev/linked-1101/checkout: linked worktrees",
    )


def test_apply_removes_only_the_records_of_the_worktrees_that_it_deletes(
    repo: Path, tmp_path: Path
) -> None:
    """Apply drops the Git record of a deleted worktree and keeps each other record."""

    unit = "tmp/tasks/dev/gate-1101"
    run_git(repo, "worktree", "add", "-q", "--detach", str(repo / unit / "checkout"), "HEAD")
    elsewhere = tmp_path / "elsewhere"
    run_git(repo, "worktree", "add", "-q", "--detach", str(elsewhere), "HEAD")
    shutil.rmtree(elsewhere)
    entries = [entry for entry in planned(repo) if entry["path"] == unit]

    results = run_apply(repo, entries)

    records = run_git(repo, "worktree", "list", "--porcelain")
    assert entries[0]["worktree_records"] == [str(repo / unit / "checkout")]
    assert len(entries[0]["copies_left"]) == 1
    assert results[unit].startswith("deleted")
    assert "gate-1101" not in records
    assert records.count("prunable") == 1


def test_the_plan_names_the_remote_branch_that_keeps_a_clone(
    repo: Path, tmp_path: Path
) -> None:
    """A planned clone names the remote branch of its HEAD, without a password."""

    checkout = clone(tmp_path / "upstream", repo / "tmp/tasks/dev/clone-1101/checkout")
    touch_tree(repo / "tmp/tasks/dev/clone-1101", 40)
    run_git(
        checkout, "remote", "set-url", "origin", "https://user:secret@example.invalid/x.git"
    )
    branch = run_git(checkout, "branch", "--show-current").strip()

    entries = [e for e in planned(repo) if e["path"] == "tmp/tasks/dev/clone-1101"]

    assert entries[0]["copies_left"] == [
        f"{checkout}: HEAD is on origin/{branch}, of https://example.invalid/x.git"
    ]


def test_the_plan_names_the_branch_that_keeps_a_worktree(repo: Path) -> None:
    """A planned linked worktree names the branch in the shared Git folder that holds HEAD."""

    unit = "tmp/tasks/dev/gate-1101"
    run_git(repo, "worktree", "add", "-q", "--detach", str(repo / unit / "checkout"), "HEAD")
    branch = run_git(repo, "branch", "--show-current").strip()

    entries = [entry for entry in planned(repo) if entry["path"] == unit]

    kept = entries[0]["copies_left"][0]
    assert kept.startswith(f"{repo / unit / 'checkout'}: HEAD is on {branch}, in ")
    assert kept.endswith("/.git")


def test_a_submodule_has_no_worktree_record(tmp_path: Path) -> None:
    """A submodule keeps its Git folder in the superproject, so apply removes no record."""

    plain_clone = clone(tmp_path / "upstream", tmp_path / "plain")
    superproject = clone(tmp_path / "upstream", tmp_path / "super")
    subprocess.run(
        [
            "git",
            "-C",
            str(superproject),
            "-c",
            "protocol.file.allow=always",
            "submodule",
            "add",
            "-q",
            str(tmp_path / "upstream"),
            "sub",
        ],
        check=True,
        capture_output=True,
    )
    run_git(
        superproject, "worktree", "add", "-q", "--detach", str(tmp_path / "linked"), "HEAD"
    )

    assert (superproject / "sub/.git").is_file()
    assert gitcheck.shared_folder(superproject / "sub") is None
    assert gitcheck.shared_folder(tmp_path / "linked") is not None
    assert gitcheck.shared_folder(plain_clone) is None
    kept = gitcheck.kept_copy(superproject / "sub")
    assert kept.startswith(f"{superproject / 'sub'}: HEAD is on ")
    assert "modules/sub" in kept


def test_a_remote_name_with_a_slash_names_its_address(tmp_path: Path) -> None:
    """The remote of a ref is the remote name that starts it, also a name with a slash."""

    checkout = clone(tmp_path / "upstream", tmp_path / "checkout")
    run_git(checkout, "remote", "rename", "origin", "up/stream")
    branch = run_git(checkout, "branch", "--show-current").strip()

    assert gitcheck.kept_copy(checkout) == (
        f"{checkout}: HEAD is on up/stream/{branch}, of {tmp_path / 'upstream'}"
    )


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        (
            "https://user:secret@example.invalid:port/x.git",
            "https://example.invalid:port/x.git",
        ),
        ("https://user:secret@[::1]:8443/x.git", "https://[::1]:8443/x.git"),
        ("https://user:secret@[::1/x.git", "a remote address that does not parse"),
    ],
)
def test_a_remote_address_never_shows_its_password(
    tmp_path: Path, url: str, shown: str
) -> None:
    """A remote address loses its user part, and an address that cannot parse is not shown."""

    checkout = clone(tmp_path / "upstream", tmp_path / "checkout")
    run_git(checkout, "remote", "set-url", "origin", url)

    kept = gitcheck.kept_copy(checkout)

    assert kept.endswith(f", of {shown}")
    assert "secret" not in kept


def test_apply_skips_a_worktree_that_the_plan_does_not_name(repo: Path) -> None:
    """Apply deletes no worktree whose Git record the plan does not list."""

    unit = "tmp/tasks/dev/gate-1101"
    run_git(repo, "worktree", "add", "-q", "--detach", str(repo / unit / "checkout"), "HEAD")
    entries = [entry for entry in planned(repo) if entry["path"] == unit]
    entries[0]["worktree_records"] = []

    results = run_apply(repo, entries)

    assert results == {unit: "skipped: its worktrees differ from the plan"}
    assert (repo / unit / "checkout").exists()


def test_apply_stops_when_git_keeps_the_record_of_a_deleted_worktree(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A worktree record that stays is an error, so apply stops after that entry."""

    unit = "tmp/tasks/dev/gate-1101"
    run_git(repo, "worktree", "add", "-q", "--detach", str(repo / unit / "checkout"), "HEAD")
    entries = [entry for entry in planned(repo) if entry["path"] in (unit, STALE)]
    monkeypatch.setattr(
        audit_apply,
        "drop_records",
        lambda records: [f"{copy}: refused" for _, copy in records],
    )

    results = run_apply(repo, entries)

    assert results[unit].startswith("failed: deleted ")
    assert results[unit].endswith(
        f"Git keeps the record of {repo / unit / 'checkout'}: refused"
    )
    assert results[STALE] == "not reached"
    assert (repo / STALE).exists()


def test_a_name_in_a_planned_file_that_changed_after_the_plan_counts(repo: Path) -> None:
    """A planned record that a session changed after the plan names paths again."""

    first, later = "tmp/tasks/dev/a-1101", "tmp/tasks/dev/z-1101"
    for unit in (first, later):
        stamp_file(repo / unit / "README.md", 40)
    entries = [entry for entry in planned(repo) if entry["unit"] in (first, later)]
    stamp_file(repo / later / "README.md", -0.01, f"Input: {first}/README.md\n")

    results = run_apply(repo, entries)

    assert results[first] == "skipped: a file names it"
    assert (repo / first / "README.md").exists()


def test_apply_reads_the_names_again_after_a_minute(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A record that names a planned path while apply runs keeps that path."""

    first, second = "tmp/tasks/dev/a-1101", "tmp/tasks/dev/b-1101"
    for unit in (first, second):
        stamp_file(repo / unit / "README.md", 40)
    entries = [entry for entry in planned(repo) if entry["unit"] in (first, second)]
    now = [NOW]
    monkeypatch.setattr(audit_apply, "time", SimpleNamespace(time=lambda: now[0]))
    checks = audit_apply.risks

    def late_name(facts: audit_walk.Facts, base: Path) -> tuple[str, ...]:
        """Write a record that names the second unit, and let a minute pass."""

        write(repo / "tmp/tasks/dev/late-1222/README.md", f"Input: {second}/README.md\n")
        now[0] += audit_apply.INDEX_SECONDS
        return checks(facts, base)

    monkeypatch.setattr(audit_apply, "risks", late_name)

    results = run_apply(repo, entries)

    assert results[first].startswith("deleted")
    assert results[second] == "skipped: a file names it"
    assert (repo / second / "README.md").exists()


@pytest.mark.usefixtures("clock")
def test_apply_refuses_the_plan_of_another_checkout(repo: Path, tmp_path: Path) -> None:
    """A plan applies only to the checkout that it was made for."""

    plan_file, _ = write_plan(repo, tmp_path)
    saved = json.loads(plan_file.read_text(encoding="utf-8"))
    saved["root"] = str(tmp_path / "other")
    plan_file.write_text(json.dumps(saved), encoding="utf-8")
    digest = hashlib.sha256(plan_file.read_bytes()).hexdigest()

    status = audit_cli.main(
        [*cli(repo, tmp_path), "--apply", str(plan_file), "--approve", digest]
    )

    assert status == 2
    assert (repo / STALE).exists()


def test_a_changelog_in_lower_case_records_only_history(repo: Path) -> None:
    """A tracked changelog file in any case makes a unit history, not cited."""

    write(repo / "docs/changelog.md", f"- Done. [Record]({STALE}/README.md)\n")
    run_git(repo, "add", "docs/changelog.md")
    run_git(repo, "commit", "-q", "-m", "changelog")

    assert audit(repo)[STALE].kind == "history"


def test_apply_runs_when_the_scratchpad_root_of_the_plan_is_gone(
    repo: Path, tmp_path: Path
) -> None:
    """A restart can clear the scratchpad root, and apply still checks the ``tmp/`` entries."""

    entries = [entry for entry in planned(repo) if entry["path"] == STALE]

    results = run_apply(repo, entries, scratch_base=tmp_path / "gone")

    assert results[STALE].startswith("deleted")


def test_the_plan_keeps_scripts_and_the_markdown_beside_them(repo: Path) -> None:
    """In a planned folder, the plan keeps each script and the Markdown files beside it."""

    scripted_unit(repo)

    entries = {str(e["path"]): e for e in planned(repo) if e["unit"] == SCRIPTED}

    assert set(entries) == {
        f"{SCRIPTED}/data.bin",
        f"{SCRIPTED}/out",
        f"{SCRIPTED}/tools/log.txt",
    }
    assert {entry["reason"] for entry in entries.values()} == {"stale artifact"}
    assert all(entry["code_files"] == 0 for entry in entries.values())


def test_include_scripts_lists_the_whole_unit(repo: Path) -> None:
    """Without the script rule, the plan lists a stale unit with scripts whole."""

    scripted_unit(repo)

    paths = {e["path"] for e in planned(repo, audit_plan.Keep(scripts=False))}

    assert SCRIPTED in paths
    assert not any(path.startswith(f"{SCRIPTED}/") for path in paths)


@pytest.mark.parametrize(
    ("kept", "still_planned"),
    [
        (f"{SCRIPTED}/out", {f"{SCRIPTED}/data.bin", f"{SCRIPTED}/tools/log.txt"}),
        (SCRIPTED, set()),
        ("tmp/tasks/dev", set()),
    ],
)
def test_a_keep_path_keeps_each_path_in_it(
    repo: Path, kept: str, still_planned: set[str]
) -> None:
    """A ``--keep`` path stays out of the plan, with each path in it."""

    scripted_unit(repo)

    paths = planned_paths(repo, audit_plan.Keep(paths=frozenset({kept})))

    assert {path for path in paths if path.startswith(f"{SCRIPTED}/")} == still_planned
    assert (STALE in paths) == (kept != "tmp/tasks/dev")


def test_a_kept_script_keeps_the_units_that_it_names(repo: Path) -> None:
    """The names in a kept script count, so the unit that it names is cited."""

    other = "tmp/tasks/dev/input-1101"
    write(repo / other / "input.json", "{}\n")
    touch_tree(repo / other, 40)
    scripted_unit(repo, f"open('{other}/input.json')\n")

    assert audit(repo)[other].kind == "cited"
    assert other not in planned_paths(repo)
    assert {other, SCRIPTED} <= planned_paths(repo, audit_plan.Keep(scripts=False))


def test_a_history_unit_keeps_its_scripts(repo: Path) -> None:
    """The plan keeps the scripts of a history unit, beside its top-level records."""

    write(repo / HISTORY / "work/run.sh", "true\n")
    write(repo / HISTORY / "work/notes.md")
    write(repo / HISTORY / "work/out.log")
    touch_tree(repo / HISTORY, 40)

    planned_reasons = {e["path"]: e["reason"] for e in planned(repo) if e["unit"] == HISTORY}
    listed = {e["path"] for e in planned(repo, audit_plan.Keep(scripts=False))}

    assert planned_reasons == {
        f"{HISTORY}/run.log": "history artifact",
        f"{HISTORY}/work/out.log": "history artifact",
    }
    assert f"{HISTORY}/work" in listed


def test_a_history_unit_that_is_a_copy_stays_whole(repo: Path, tmp_path: Path) -> None:
    """A history unit that is a repository copy stays whole: the plan never splits a copy.

    A split lists the ``.git`` folder alone, which apply refuses as a bare repository, and
    apply stops there.
    """

    source = tmp_path / "source"
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    for name in ("README.md", "file.txt"):
        track(source, name, "x\n")
    run_git(
        source, "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "b"
    )
    unit = "tmp/tasks/dev/clone-1101"
    clone(source, repo / unit)
    touch_tree(repo / unit, 40)
    track(
        repo, "CHANGELOG.md", f"- Done. [Record]({HISTORY}/README.md)\n- Ran. [Run]({unit})\n"
    )

    assert audit(repo)[unit].kind == "history"
    assert not [e["path"] for e in planned(repo) if e["unit"] == unit]


def test_a_copy_that_holds_a_kept_path_stays_whole(repo: Path, tmp_path: Path) -> None:
    """A copy in a history unit that holds a ``--keep`` path stays whole, and its unit not."""

    clone(tmp_path / "source", repo / HISTORY / "upstream")
    touch_tree(repo / HISTORY, 40)
    keep = audit_plan.Keep(paths=frozenset({f"{HISTORY}/upstream/file.txt"}))

    paths = {str(e["path"]) for e in planned(repo, keep) if e["unit"] == HISTORY}

    assert paths == {f"{HISTORY}/run.log"}


def test_a_changelog_link_to_a_history_folder_keeps_only_its_records(repo: Path) -> None:
    """A CHANGELOG link to a history unit keeps its records and scripts, not its artifacts."""

    unit = "tmp/tasks/dev/named-1101"
    for name in ("README.md", "run.log", "tool.py"):
        write(repo / unit / name)
    touch_tree(repo / unit, 40)
    track(
        repo, "CHANGELOG.md", f"- Done. [Record]({HISTORY}/README.md)\n- Ran. [Run]({unit})\n"
    )

    def listed(keep: audit_plan.Keep) -> set[str]:
        """Return the plan paths of the unit with these keep options."""

        return {str(e["path"]) for e in planned(repo, keep) if e["unit"] == unit}

    assert audit(repo)[unit].kind == "history"
    assert listed(audit_plan.DEFAULT_KEEP) == {f"{unit}/run.log"}
    assert listed(audit_plan.Keep(scripts=False)) == {f"{unit}/run.log", f"{unit}/tool.py"}


@pytest.mark.usefixtures("clock")
def test_apply_deletes_the_other_files_and_keeps_the_scripts(
    repo: Path, tmp_path: Path
) -> None:
    """An approved plan deletes the other files of a unit and keeps its scripts."""

    unit = scripted_unit(repo)
    plan_file, digest = write_plan(repo, tmp_path)

    status = audit_cli.main(
        [*cli(repo, tmp_path), "--apply", str(plan_file), "--approve", digest]
    )

    assert status == 0
    for name in ("run.py", "NOTES.md", "tools/check.sh", "tools/README.md"):
        assert (unit / name).exists(), name
    for name in ("data.bin", "out", "tools/log.txt"):
        assert not (unit / name).exists(), name


@pytest.mark.usefixtures("clock")
def test_the_plan_file_records_the_keep_options(repo: Path, tmp_path: Path) -> None:
    """``--include-scripts`` and ``--keep`` change the plan, and the plan file names them."""

    scripted_unit(repo)

    plan_file, _digest = write_plan(repo, tmp_path, "--include-scripts", "--keep", STALE)

    saved = json.loads(plan_file.read_text(encoding="utf-8"))
    paths = {entry["path"] for entry in saved["entries"]}
    assert SCRIPTED in paths
    assert STALE not in paths
    assert saved["include_scripts"] is True
    assert saved["keep"] == [STALE]


@pytest.mark.parametrize("kept", ["docs", "tmp/../docs", "tmp/tasks/dev/missing-1101"])
def test_a_keep_path_must_be_below_tmp_or_in_a_scratchpad(
    repo: Path, tmp_path: Path, kept: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing ``--keep`` path, or one outside ``tmp/`` and the scratchpads, is an error."""

    status = audit_cli.main([*cli(repo, tmp_path), "--keep", kept])

    assert status == 2
    assert "--keep" in capsys.readouterr().err


def test_a_keep_path_holds_its_session_folder(repo: Path, tmp_path: Path) -> None:
    """A session folder that holds a ``--keep`` path stays out of the plan whole."""

    sessions = tmp_path / "sessions"
    write(sessions / "old/scratchpad/run.py", "print(1)\n")
    touch_tree(sessions, 40)
    kept = frozenset({str(sessions / "old/scratchpad/run.py")})
    keep = audit_plan.Keep(scripts=False, paths=kept)

    survey = audit_plan.survey(
        repo, {}, now=NOW, min_age_days=14, scratch_base=sessions, scratch_days=14, keep=keep
    )

    assert survey.pads[0].held == ("--keep keeps it",)
    assert audit_plan.scratch_entries(survey.pads, 14) == []


def test_a_session_folder_with_scripts_stays_out_by_default(
    repo: Path, tmp_path: Path
) -> None:
    """Apply deletes only whole session folders, so a folder with a script stays out."""

    sessions = tmp_path / "sessions"
    write(sessions / "old/scratchpad/run.py", "print(1)\n")
    touch_tree(sessions, 40)

    def due(keep: audit_plan.Keep) -> list[audit_plan.Entry]:
        """Return the session entries of a survey with these keep options."""

        survey = audit_plan.survey(
            repo,
            {},
            now=NOW,
            min_age_days=14,
            scratch_base=sessions,
            scratch_days=14,
            keep=keep,
        )
        return audit_plan.scratch_entries(survey.pads, 14)

    assert due(audit_plan.DEFAULT_KEEP) == []
    assert [entry["path"] for entry in due(audit_plan.Keep(scripts=False))] == [
        str(sessions / "old")
    ]


def test_a_kept_file_keeps_the_paths_of_its_unit_that_it_names(repo: Path) -> None:
    """A kept file keeps each path of its unit that it names, and their names count too."""

    unit = scripted_unit(repo, f"open('{SCRIPTED}/data.bin')\n")
    write(unit / "NOTES.md", "[Summary](out/summary.md)\n")
    write(unit / "out/summary.md", "[Result](result.json)\n")
    touch_tree(unit, 40)

    paths = {e["path"] for e in planned(repo) if e["unit"] == SCRIPTED}

    assert paths == {f"{SCRIPTED}/tools/log.txt"}


def test_a_loose_script_keeps_the_markdown_files_beside_it(repo: Path) -> None:
    """A script that is a unit of its own keeps the Markdown units in its folder."""

    for name in ("fix.py", "fix.md", "fix.log"):
        stamp_file(repo / "tmp/tasks/dev" / name, 40)

    paths = planned_paths(repo)

    assert "tmp/tasks/dev/fix.log" in paths
    assert not {"tmp/tasks/dev/fix.py", "tmp/tasks/dev/fix.md"} & paths
    assert {"tmp/tasks/dev/fix.py", "tmp/tasks/dev/fix.md"} <= planned_paths(
        repo, audit_plan.Keep(scripts=False)
    )


def test_a_walk_that_starts_in_a_cache_finds_no_scripts(tmp_path: Path) -> None:
    """A unit or entry named like a cache, such as ``node_modules``, holds no work."""

    write(tmp_path / "node_modules/pkg/index.js")

    facts = audit_walk.walk(tmp_path / "node_modules")

    assert facts.code_files == 0
    assert facts.cache_size == facts.size > 0

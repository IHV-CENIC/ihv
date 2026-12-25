"""A duplicate leaves a Mac drive only with a verified twin, an S3 copy, and a ledger line."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil

import pytest

from storage.scripts.removals import duplicate_removal as removal
from storage.scripts.removals import removal_ledger as ledger_module


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _md5(text: str) -> str:
    return hashlib.md5(text.encode(), usedforsecurity=False).hexdigest()


def _twins(tmp_path: Path, relative: str, text: str) -> removal.Pair:
    """Write the same bytes below the NVMe and the archive roots and return their pair."""

    remove = _write(tmp_path / "nvme/IHV/SORTED" / relative, text)
    kept = _write(tmp_path / "ext/IHV/SORTED" / relative, text)
    return removal.Pair(str(remove), str(kept), f"IHV/SORTED/{relative}")


def test_same_layout_pairs_skip_finder_files(tmp_path: Path) -> None:
    """Each content file pairs with the same path below the kept root and the S3 prefix."""

    _write(tmp_path / "nvme/B/2026-07-13/clip.MP4", "x")
    _write(tmp_path / "nvme/B/.DS_Store", "x")
    _write(tmp_path / "nvme/B/._clip.MP4", "x")

    pairs = removal.same_layout_pairs(tmp_path / "nvme", tmp_path / "ext", "IHV/SORTED/")

    assert pairs == [
        removal.Pair(
            str(tmp_path / "nvme/B/2026-07-13/clip.MP4"),
            str(tmp_path / "ext/B/2026-07-13/clip.MP4"),
            "IHV/SORTED/B/2026-07-13/clip.MP4",
        )
    ]


def test_plan_admits_only_a_twin_that_s3_holds(tmp_path: Path) -> None:
    """Other bytes, a missing or other S3 copy, or a missing kept copy each refuse a pair."""

    good = _twins(tmp_path, "a/good.MP4", "same")
    other = _twins(tmp_path, "b/other.MP4", "mine")
    Path(other.kept).write_text("your")
    no_s3 = _twins(tmp_path, "c/no-s3.MP4", "same")
    s3_size = _twins(tmp_path, "d/size.MP4", "same")
    s3_md5 = _twins(tmp_path, "e/md5.MP4", "same")
    gone = _twins(tmp_path, "f/gone.MP4", "same")
    Path(gone.kept).unlink()
    listing = {
        good.s3_key: (4, _md5("same")),
        other.s3_key: (4, _md5("mine")),
        s3_size.s3_key: (5, ""),
        s3_md5.s3_key: (4, _md5("else")),
        gone.s3_key: (4, ""),
    }

    plan = removal.make_plan(
        [good, other, no_s3, s3_size, s3_md5, gone], listing, "", removal.PlanOptions()
    )

    assert [entry["path"] for entry in plan["entries"]] == [good.path]
    assert {row["path"]: row["reason"] for row in plan["refused"]} == {
        other.path: "the bytes differ",
        no_s3.path: "S3 does not list the key",
        s3_size.path: "S3 lists 5 bytes, not 4",
        s3_md5.path: "S3 lists another MD5",
        gone.path: "the kept copy is not a regular file",
    }


def test_plan_keeps_media_and_sidecars_together(tmp_path: Path) -> None:
    """A folder leaves whole, so a sidecar never outlives its video."""

    video = _twins(tmp_path, "g/DJI_0001_D.MP4", "video")
    caption = _twins(tmp_path, "g/DJI_0001_D.SRT", "caption")
    listing = {video.s3_key: (5, ""), caption.s3_key: (7, "")}

    alone = removal.make_plan([video], listing, "", removal.PlanOptions())
    whole = removal.make_plan([video, caption], listing, "", removal.PlanOptions())

    assert alone["count"] == 0
    assert alone["refused"][0]["reason"] == "its folder keeps 1 other files"
    assert whole["count"] == 2


def test_plan_refuses_a_mirror_copy_or_one_that_a_report_names(tmp_path: Path) -> None:
    """A copy in IHV-UPLOAD needs --mirror, and a report that names it refuses it."""

    text = "clip"
    remove = _write(tmp_path / "ext/IHV-UPLOAD/_unsorted/NO_GPS/x/clip.insv", text)
    kept = _write(tmp_path / "ext/IHV-UPLOAD/_unsorted/NO_GPS/y/clip.insv", text)
    pair = removal.Pair(str(remove), str(kept), "IHV_UPLOAD/_unsorted/NO_GPS/y/clip.insv")
    listing = {pair.s3_key: (4, "")}
    mirror = removal.PlanOptions(mirror=True)
    report = '{"source": "_unsorted/NO_GPS/x/clip.insv"}'

    assert removal.make_plan([pair], listing, "", removal.PlanOptions())["refused"][0][
        "reason"
    ] == ("the copy is in a mirrored IHV-UPLOAD tree")
    assert removal.make_plan([pair], listing, "", mirror)["count"] == 1
    assert removal.make_plan([pair], listing, report, mirror)["refused"][0]["reason"] == (
        "a report names the copy"
    )


def test_apply_writes_the_ledger_first_and_stops_at_a_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Each removal has its ledger line, and a kept copy changed after the plan stops apply."""

    first = _twins(tmp_path, "h/first.MP4", "one")
    second = _twins(tmp_path, "i/second.MP4", "two")
    third = _twins(tmp_path, "j/third.MP4", "six")
    listing = {p.s3_key: (3, "") for p in (first, second, third)}
    plan = removal.make_plan([first, second, third], listing, "", removal.PlanOptions())
    entries = [removal.Entry(**row) for row in plan["entries"]]
    Path(second.kept).write_text("TWO")
    ledger = tmp_path / "ledger/removals.jsonl"

    assert removal.apply_plan(entries, listing, ledger, "f" * 64) == 1

    out = capsys.readouterr().out
    assert not Path(first.path).exists()
    assert Path(second.path).exists() and Path(third.path).exists()
    assert f"skipped {second.path}: a SHA-256 sum changed after the plan" in out
    assert f"not reached {third.path}" in out
    records = ledger_module.read(ledger)
    assert ledger_module.removed_paths(records) == {first.path}
    assert records[0].kept == first.kept and records[0].plan_sha256 == "f" * 64


def test_read_plan_needs_the_sum_of_the_plan_file(tmp_path: Path) -> None:
    """Apply refuses a plan whose sum is not the approved one."""

    plan_file = tmp_path / "plan.json"
    plan_file.write_text(json.dumps({"kind": removal.PLAN_KIND, "entries": []}))
    digest = hashlib.sha256(plan_file.read_bytes()).hexdigest()

    assert removal.read_plan(plan_file, digest) == ([], digest)
    with pytest.raises(removal.PlanRefused):
        removal.read_plan(plan_file, "0" * 64)


def test_ledger_refuses_a_line_that_is_not_a_removal(tmp_path: Path) -> None:
    """A guard must not read a damaged ledger as a list of removals."""

    ledger = tmp_path / "removals.jsonl"
    ledger.write_text('{"path": "/x"}\n')

    with pytest.raises(ValueError):
        ledger_module.read(ledger)
    assert ledger_module.read(tmp_path / "absent.jsonl") == []


def test_list_s3_asks_only_for_the_named_keys(tmp_path: Path) -> None:
    """The lookup returns each named key that the bucket holds, and nothing else."""

    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the listing test")
    bucket = tmp_path / "bucket"
    _write(bucket / "IHV/SORTED/a/clip.MP4", "clip bytes")
    _write(bucket / "IHV/SORTED/a/other.MP4", "other bytes")
    _write(bucket / "IHV_UPLOAD/b/note.txt", "note")

    listing = removal.list_s3(
        rclone,
        str(bucket),
        ["IHV/SORTED/a/clip.MP4", "IHV_UPLOAD/b/note.txt", "IHV/SORTED/a/absent.MP4"],
    )

    assert listing == {
        "IHV/SORTED/a/clip.MP4": (10, _md5("clip bytes")),
        "IHV_UPLOAD/b/note.txt": (4, _md5("note")),
    }
    assert removal.list_s3(rclone, str(bucket), []) == {}


def test_main_plans_and_applies_with_real_rclone(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The commands list a local stand-in for S3 with rclone and remove the planned copy."""

    rclone = shutil.which("rclone")
    if rclone is None:
        pytest.skip("rclone is required for the listing test")
    pair = _twins(tmp_path, "k/clip.MP4", "clip bytes")
    _write(tmp_path / "bucket" / pair.s3_key, "clip bytes")
    pairs_file = tmp_path / "pairs.tsv"
    plan_file = tmp_path / "plan.json"
    ledger = tmp_path / "ledger/removals.jsonl"
    common = ["--rclone", rclone, "--s3-remote", str(tmp_path / "bucket")]

    assert (
        removal.main(
            [
                "pairs",
                "--remove-root",
                str(tmp_path / "nvme/IHV/SORTED"),
                "--kept-root",
                str(tmp_path / "ext/IHV/SORTED"),
                "--s3-prefix",
                "IHV/SORTED",
                "--out",
                str(pairs_file),
            ]
        )
        == 0
    )
    assert (
        removal.main(["plan", "--pairs", str(pairs_file), "--out", str(plan_file), *common])
        == 0
    )
    digest = hashlib.sha256(plan_file.read_bytes()).hexdigest()
    apply = [
        "apply",
        "--plan",
        str(plan_file),
        "--ledger",
        str(ledger),
        "--lock-file",
        str(tmp_path / "media.lock"),
        *common,
    ]

    assert removal.main([*apply, "--approve", "0" * 64]) == 2
    assert removal.main([*apply, "--approve", digest]) == 0
    assert not Path(pair.path).exists()
    assert Path(pair.kept).read_text() == "clip bytes"
    assert (tmp_path / "bucket/IHV/BACKUPS/mac-removal-ledger/removals.jsonl").exists()
    assert "Removed 1 of 1 copies" in capsys.readouterr().out

"""Contracts for the sidecar audit that shares the Nextcloud chunk audit's tree walk."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from storage.scripts.mac_watchdog import media_sidecars, watchdog_nextcloud_audit
from storage.scripts.mac_watchdog.media_sidecars import SidecarFinding, SidecarIndex
from storage.scripts.mac_watchdog.nextcloud_temp_audit import audit_nextcloud_temp_files
from storage.scripts.mac_watchdog.watchdog_contracts import (
    DEFAULT_MEDIA_SIDECAR_FINDINGS_FILE,
)
from tests.support.mac_watchdog_test_support import watchdog_config


NOW = datetime(2026, 12, 15, 3, tzinfo=timezone.utc)


def _touch(root: Path, *paths: str) -> None:
    for relative in paths:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")


def _findings(*roots: Path) -> list[SidecarFinding]:
    index = SidecarIndex()
    audit_nextcloud_temp_files(list(roots), now=NOW, visit=index.visit)
    return index.findings()


def test_sidecars_pair_with_their_media_in_the_same_folder(tmp_path: Path) -> None:
    """Pass a DJI track, an Insta360 preview, and an xmp file that sit beside their media."""

    tree = tmp_path / "IHV-UPLOAD"
    _touch(
        tree,
        "M3M/set/DJI_0001_D.SRT",
        "M3M/set/DJI_0001_D.MP4",
        "I360/LRV_20260715_101010_01_004.lrv",
        "I360/VID_20260715_101010_00_004.insv",
        "glasses/photo-1_fullPicture.xmp",
        "glasses/photo-1_fullPicture.jpg",
    )

    assert _findings(tree) == []


def test_an_insta360_preview_pairs_with_a_video_that_has_a_part_suffix(tmp_path: Path) -> None:
    """Pair an Insta360 preview with a ``VID_..._00_033-004.insv`` video in any tree.

    The sorter keys the capture on the name before the part suffix. On December 25 the check
    did not, and two restored June 9 captures failed the watchdog.
    """

    upload = tmp_path / "IHV-UPLOAD"
    sorted_tree = tmp_path / "IHV"
    _touch(
        upload,
        "NO_GPS/2026-06-09/i360/LRV_20260609_125239_01_033.lrv",
        "NO_GPS/2026-06-09/i360/VID_20260609_125239_00_033-004.insv",
        "_quarantine/I360/LRV_20260107_120100_01_023.lrv",
    )
    _touch(sorted_tree, "SORTED/H5/VID_20260107_120100_00_023-002.insv")

    assert _findings(upload, sorted_tree) == [
        SidecarFinding(
            "IHV-UPLOAD", "_quarantine/I360/LRV_20260107_120100_01_023.lrv", "split"
        )
    ]


def test_lone_sidecars_are_missing_and_chunks_do_not_count_as_media(tmp_path: Path) -> None:
    """Report each sidecar whose media is in no tree, even beside its Nextcloud chunk."""

    tree = tmp_path / "IHV-UPLOAD"
    _touch(
        tree,
        "M3M/set/DJI_0002_D.SRT",
        "M3M/set/DJI_0002_D.MP4-chunking-2453901686-4-0",
        "glasses/video-6388_singular_display.xmp",
        "misc/notes.txt",
    )

    assert _findings(tree) == [
        SidecarFinding("IHV-UPLOAD", "M3M/set/DJI_0002_D.SRT", "missing"),
        SidecarFinding("IHV-UPLOAD", "glasses/video-6388_singular_display.xmp", "missing"),
    ]


def test_media_in_another_tree_makes_a_split_finding(tmp_path: Path) -> None:
    """Report a preview whose video the sorter filed in IHV as split, not missing."""

    upload = tmp_path / "IHV-UPLOAD"
    sorted_tree = tmp_path / "IHV"
    _touch(upload, "_quarantine/I360/LRV_20260107_120100_01_022.lrv")
    _touch(sorted_tree, "SORTED/H5/20260107_120100_022/VID_20260107_120100_00_022.insv")

    assert _findings(upload, sorted_tree) == [
        SidecarFinding(
            "IHV-UPLOAD", "_quarantine/I360/LRV_20260107_120100_01_022.lrv", "split"
        )
    ]


def test_twin_upload_trees_report_one_finding(tmp_path: Path) -> None:
    """Count a finding once when the NVMe and external IHV-UPLOAD trees both hold it."""

    nvme = tmp_path / "nvme/IHV-UPLOAD"
    external = tmp_path / "ext/IHV-UPLOAD"
    for tree in (nvme, external):
        _touch(tree, "M3M/set/DJI_0003_D.SRT")

    assert _findings(nvme, external) == [
        SidecarFinding("IHV-UPLOAD", "M3M/set/DJI_0003_D.SRT", "missing")
    ]


def test_tracked_doc_lists_each_finding_with_its_tree() -> None:
    """Parse every row of the tracked findings doc that the watchdog bundle ships."""

    known = media_sidecars.acknowledged_findings(DEFAULT_MEDIA_SIDECAR_FINDINGS_FILE)

    assert len(known) == 11
    assert {kind for kind, _ in known} == {"missing", "split"}
    assert all(path.startswith(("IHV-UPLOAD/", "IHV/")) for _, path in known)


def _write_state(tmp_path: Path, *findings: SidecarFinding) -> None:
    state = {
        "version": 1,
        "checked_at": NOW.isoformat(),
        "findings": [
            {"share": item.share, "path": item.path, "finding": item.finding}
            for item in findings
        ],
    }
    config = watchdog_config(tmp_path)
    config.media_sidecar_state_file.write_text(json.dumps(state), encoding="utf-8")


def test_check_passes_before_the_first_audit(tmp_path: Path) -> None:
    """Pass when no tree audit has written sidecar findings yet."""

    result = media_sidecars.media_sidecar_check(watchdog_config(tmp_path))

    assert (result.name, result.ok) == ("media-sidecars", True)


def test_check_fails_only_on_findings_the_doc_does_not_list(tmp_path: Path) -> None:
    """Fail on a new finding or a changed finding kind, and pass on listed ones."""

    config = watchdog_config(tmp_path)
    config.media_sidecar_findings_file.write_text(
        "| Finding | Sidecar | Note |\n| --- | --- | --- |\n"
        "| missing | `IHV-UPLOAD/a/old.SRT` | known loss |\n"
        "| split | `IHV-UPLOAD/b/moved.lrv` | video in IHV |\n"
        "| missing | `IHV/c/gone.xmp` | resolved since |\n",
        encoding="utf-8",
    )
    known = SidecarFinding("IHV-UPLOAD", "a/old.SRT", "missing")
    changed = SidecarFinding("IHV-UPLOAD", "b/moved.lrv", "missing")
    new = SidecarFinding("IHV", "d/new.SRT", "missing")

    _write_state(tmp_path, known)
    passing = media_sidecars.media_sidecar_check(config)
    _write_state(tmp_path, known, changed, new)
    failing = media_sidecars.media_sidecar_check(config)

    assert passing.ok
    assert passing.details["known_resolved"] == [
        {"finding": "missing", "path": "IHV/c/gone.xmp"},
        {"finding": "split", "path": "IHV-UPLOAD/b/moved.lrv"},
    ]
    assert not failing.ok
    assert failing.summary == (
        "2 sidecar finding(s) not in media-sidecar-findings.md: "
        "missing IHV-UPLOAD/b/moved.lrv, missing IHV/d/new.SRT"
    )


def test_check_fails_when_the_doc_is_unreadable(tmp_path: Path) -> None:
    """Fail rather than pass when the tracked doc is missing from the bundle."""

    _write_state(tmp_path, SidecarFinding("IHV", "c/gone.xmp", "missing"))

    result = media_sidecars.media_sidecar_check(watchdog_config(tmp_path))

    assert not result.ok
    assert "cannot read the sidecar findings doc" in result.summary


def test_fresh_tree_audit_writes_the_sidecar_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Write sidecar findings from the audit agent's walk, so the trees are read once."""

    monkeypatch.setattr(watchdog_nextcloud_audit, "_upload_bisync_is_running", lambda: False)
    config = watchdog_config(tmp_path)
    _touch(config.nextcloud_roots[0], "M3M/set/DJI_0004_D.SRT")

    watchdog_nextcloud_audit.run_audit(config, now=NOW)

    state = json.loads(config.media_sidecar_state_file.read_text(encoding="utf-8"))
    assert state["checked_at"] == NOW.isoformat()
    assert state["findings"] == [
        {"share": "_unsorted", "path": "M3M/set/DJI_0004_D.SRT", "finding": "missing"}
    ]

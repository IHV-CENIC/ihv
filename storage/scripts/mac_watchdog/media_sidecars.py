"""Find media sidecars whose video or photo is not beside them, for the Mac archive watchdog.

A DJI ``.SRT`` track, an Insta360 ``.lrv`` preview, or an ``.xmp`` sidecar outlives its media
when a sync or a cleanup removes only the media. The sidecar is then the only trace of a lost
capture. The chunk audit passes each folder that it lists to :class:`SidecarIndex`, so the
watchdog reads each tree once every six hours.

A sidecar whose media is in another folder of any tree is a ``split`` finding. A sidecar whose
media is in no tree is a ``missing`` finding. The tracked findings doc lists the findings that
we know about, and the check fails only on a finding that the doc does not list.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import re
from typing import Any

from common.io.json_helpers import load_json_object_or_empty
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts
from storage.scripts.nextcloud_temp_files import is_nextcloud_temporary_file


NAME = "media-sidecars"
_LRV = re.compile(r"^LRV_(\d{8}_\d{6})_\d+_(\d+)\.lrv$", re.IGNORECASE)
# A video can carry a part suffix, as in VID_20260609_125239_00_033-004.insv. The sorter keys
# the capture on the name before it (ingestion/sorter/scan/discovery_i360.py).
_VID = re.compile(r"^VID_(\d{8}_\d{6})_\d+_(\d+)(?:-\d+)?\.insv$", re.IGNORECASE)
# One findings-doc table row: | missing | `IHV-UPLOAD/path/to/sidecar.SRT` | note |
_DOC_ROW = re.compile(r"^\|\s*(missing|split)\s*\|\s*`([^`]+)`\s*\|", re.MULTILINE)


@dataclass(frozen=True, order=True, slots=True)
class SidecarFinding:
    """One sidecar without its media in the same folder.

    Attributes:
        share: Tree folder name, ``IHV-UPLOAD`` or ``IHV``. Both ``IHV-UPLOAD`` trees share it.
        path: Sidecar path relative to the tree root.
        finding: ``split`` when the media is in another folder, else ``missing``.
    """

    share: str
    path: str
    finding: str

    @property
    def key(self) -> str:
        """Return the finding's path as the findings doc writes it."""

        return f"{self.share}/{self.path}"


class SidecarIndex:
    """Collect sidecars without media beside them, and the media keys seen in every tree."""

    def __init__(self) -> None:
        self._unpaired: list[tuple[str, str, str]] = []
        self._media: set[str] = set()

    def visit(self, root: Path, directory: str, file_names: Sequence[str]) -> None:
        """Index one listed folder, in the shape of the chunk audit's folder visitor.

        Args:
            root: Tree root. Its folder name is the finding's share.
            directory: Absolute path of the listed folder.
            file_names: Names of the files in that folder.
        """

        beside: set[str] = set()
        sidecars: list[tuple[str, str]] = []
        for name in file_names:
            wanted = _wanted_media(name)
            if wanted is not None:
                sidecars.append((name, wanted))
            elif not is_nextcloud_temporary_file(name):
                beside.update(_media_keys(name))
        self._media |= beside
        folder = Path(directory).relative_to(root).as_posix()
        for name, wanted in sidecars:
            if wanted not in beside:
                path = name if folder == "." else f"{folder}/{name}"
                self._unpaired.append((root.name, path, wanted))

    def findings(self) -> list[SidecarFinding]:
        """Return each sidecar without media beside it, once per share and path, in order."""

        return sorted(
            {
                SidecarFinding(share, path, "split" if wanted in self._media else "missing")
                for share, path, wanted in self._unpaired
            }
        )

    def payload(self, checked_at: datetime) -> dict[str, Any]:
        """Return the state that the per-minute check reads between audits."""

        return {
            "version": 1,
            "checked_at": checked_at.astimezone(timezone.utc).isoformat(),
            "findings": [
                {"share": item.share, "path": item.path, "finding": item.finding}
                for item in self.findings()
            ],
        }


def _wanted_media(name: str) -> str | None:
    """Return the media key that a sidecar name needs, or ``None`` for other files."""

    stem, extension = os.path.splitext(name)
    extension = extension.lower()
    if extension == ".srt":
        return f"mp4:{stem.lower()}"
    if extension == ".lrv":
        match = _LRV.match(name)
        return f"insv:{match.group(1)}_{match.group(2)}" if match else None
    if extension == ".xmp":
        return f"stem:{stem.lower()}"
    return None


def _media_keys(name: str) -> Iterable[str]:
    """Return the keys under which a non-sidecar file can pair with a sidecar."""

    stem, extension = os.path.splitext(name)
    yield f"stem:{stem.lower()}"
    if extension.lower() == ".mp4":
        yield f"mp4:{stem.lower()}"
    match = _VID.match(name)
    if match:
        yield f"insv:{match.group(1)}_{match.group(2)}"


def acknowledged_findings(doc: Path) -> set[tuple[str, str]]:
    """Read the ``(finding, path)`` pairs that the tracked findings doc lists.

    Raises:
        OSError: If the doc cannot be read.
    """

    return {(kind, path) for kind, path in _DOC_ROW.findall(doc.read_text(encoding="utf-8"))}


def media_sidecar_check(
    config: watchdog_contracts.WatchdogConfig,
) -> monitor_checks.CheckResult:
    """Report sidecar findings from the last tree audit that the findings doc does not list.

    Args:
        config: Paths of the sidecar audit state and the tracked findings doc.

    Returns:
        A failed result naming each new finding, or a passed result with the count of known
        findings. Missing audit state passes, because the first audit has not run. An
        unreadable findings doc fails.
    """

    state = load_json_object_or_empty(config.media_sidecar_state_file)
    if not state:
        return monitor_checks.CheckResult(
            name=NAME,
            ok=True,
            summary="media sidecars have not been audited yet",
            details={"state_recorded": False},
        )
    try:
        known = acknowledged_findings(config.media_sidecar_findings_file)
    except OSError as exc:
        return monitor_checks.CheckResult(
            name=NAME,
            ok=False,
            summary=f"cannot read the sidecar findings doc: {exc}",
            details={"findings_file": str(config.media_sidecar_findings_file)},
        )
    found = [
        SidecarFinding(str(item["share"]), str(item["path"]), str(item["finding"]))
        for item in state.get("findings") or ()
    ]
    new = [item for item in found if (item.finding, item.key) not in known]
    resolved = sorted(known - {(item.finding, item.key) for item in found})
    if new:
        listed = ", ".join(f"{item.finding} {item.key}" for item in new[:5])
        more = f" and {len(new) - 5} more" if len(new) > 5 else ""
        summary = (
            f"{len(new)} sidecar finding(s) not in {config.media_sidecar_findings_file.name}: "
            f"{listed}{more}"
        )
    else:
        summary = f"no new sidecar findings; {len(found)} known finding(s) still present"
    return monitor_checks.CheckResult(
        name=NAME,
        ok=not new,
        summary=summary,
        details={
            "checked_at": state.get("checked_at"),
            "new": [{"finding": item.finding, "path": item.key} for item in new],
            "known_present": len(found) - len(new),
            "known_resolved": [{"finding": kind, "path": path} for kind, path in resolved],
        },
    )


__all__ = [
    "NAME",
    "SidecarFinding",
    "SidecarIndex",
    "acknowledged_findings",
    "media_sidecar_check",
]

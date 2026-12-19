"""Watch the Trash and hold folders where Mac Studio media waits before a person removes it.

The Nextcloud client moves a removed file to the Trash, and bisync and the pre-upload
reconciler move files into ``IHV-UPLOAD-HOLD`` instead of deleting them. A file in either place
can be the last copy of a capture, so the watchdog reports it. Both folder sets are small, so
these checks list them on every watchdog run.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
import os
from pathlib import Path

from common.io.json_helpers import load_json_object_or_empty, write_json_object_atomically
from common.values.time_helpers import parse_aware_rfc3339_utc
from k8s.monitoring import monitor_checks
from storage.scripts.mac_watchdog import watchdog_contracts


TRASH = "media-trash"
HOLDS = "media-holds"
MEDIA_EXTENSIONS = frozenset(
    {
        ".arw",
        ".dng",
        ".heic",
        ".hif",
        ".insp",
        ".insv",
        ".jpeg",
        ".jpg",
        ".lrv",
        ".mov",
        ".mp4",
        ".png",
        ".srt",
        ".tif",
        ".tiff",
        ".xmp",
    }
)


def media_trash_check(config: watchdog_contracts.WatchdogConfig) -> monitor_checks.CheckResult:
    """Fail while a media file sits in our user's Trash on any volume.

    A missing Trash folder passes, because macOS creates it on first use. A Trash folder that
    the watchdog cannot list fails, because the check cannot rule out media there.

    Args:
        config: The Trash folders to list.

    Returns:
        A named result with the media files found, up to 20 paths.
    """

    found: list[str] = []
    unreadable: list[str] = []
    for trash in config.media_trash_roots:
        try:
            found.extend(
                str(path) for path in _listed(trash) if path.suffix.lower() in MEDIA_EXTENSIONS
            )
        except FileNotFoundError:
            continue
        except OSError as exc:
            unreadable.append(f"{trash}: {exc.strerror or exc}")
    if unreadable:
        summary = f"cannot list a Trash folder: {'; '.join(unreadable)}"
    elif found:
        summary = f"{len(found)} media file(s) in a Trash, first {found[0]}"
    else:
        summary = "no media files in a Trash"
    return monitor_checks.CheckResult(
        name=TRASH,
        ok=not found and not unreadable,
        summary=summary,
        details={
            "media_files": found[:20],
            "media_count": len(found),
            "unreadable": unreadable,
        },
    )


def media_hold_check(
    config: watchdog_contracts.WatchdogConfig,
    *,
    now: datetime | None = None,
) -> monitor_checks.CheckResult:
    """Fail for a while after a file first appears in a hold folder, once per new batch.

    The check records when it first saw each held file. It fails while any held file was
    first seen less than ``media_hold_alert_seconds`` ago, so each new batch raises one alert
    and then passes. The files stay held until we decide what to do with them. A hold folder
    that the run cannot list fails the check and keeps its earlier first-seen times.

    Args:
        config: Hold folders, the first-seen state file, and the alert window.
        now: Observation time. Defaults to the current UTC time.

    Returns:
        A named result with the new held files, up to 20 paths, and the held total.
    """

    observed_at = now or datetime.now(timezone.utc)
    held: list[str] = []
    problems: list[str] = []
    unlisted: list[Path] = []
    for hold in config.media_hold_roots:
        try:
            held.extend(str(path) for path in _listed(hold))
        except OSError as exc:
            problems.append(f"{hold}: {exc.strerror or exc}")
            unlisted.append(hold)
    previous = load_json_object_or_empty(config.media_hold_state_file).get("first_seen") or {}
    first_seen = {path: str(previous.get(path) or observed_at.isoformat()) for path in held}
    # Keep the record of a folder that this run could not list. Without it, the next run
    # that lists the folder reports every file there as new.
    first_seen.update(
        (path, str(seen))
        for path, seen in previous.items()
        if any(Path(path).is_relative_to(hold) for hold in unlisted)
    )
    if first_seen != previous:
        write_json_object_atomically(
            config.media_hold_state_file,
            {"version": 1, "first_seen": first_seen},
            parent_mode=0o700,
            file_mode=0o600,
        )
    new = sorted(
        path
        for path, seen in first_seen.items()
        if (observed_at - _parse_or(seen, observed_at)).total_seconds()
        < config.media_hold_alert_seconds
    )
    if problems:
        summary = f"cannot list a hold folder: {'; '.join(problems)}"
    elif new:
        summary = f"{len(new)} new held file(s) to review, first {new[0]}"
    else:
        summary = f"no new held files; {len(held)} held in total"
    return monitor_checks.CheckResult(
        name=HOLDS,
        ok=not new and not problems,
        summary=summary,
        details={
            "new_files": new[:20],
            "new_count": len(new),
            "held_count": len(held),
            "alert_seconds": config.media_hold_alert_seconds,
            "problems": problems,
        },
    )


def _listed(root: Path) -> list[Path]:
    """Return every file below one folder, and list it again after an interrupted call.

    On December 19 one listing of the Mac Studio hold folder stopped with ``EINTR``.
    """

    try:
        return list(_files(root))
    except InterruptedError:
        return list(_files(root))


def _files(root: Path) -> Iterator[Path]:
    """Yield every file below one folder, raising when a folder cannot be listed.

    Raises:
        FileNotFoundError: If the root itself is missing.
        OSError: If a folder cannot be listed.
    """

    if not root.is_dir():
        raise FileNotFoundError(2, "No such folder", str(root))

    def stop(error: OSError) -> None:
        raise error

    for directory, _, names in os.walk(root, onerror=stop):
        for name in names:
            if name != ".DS_Store":
                yield Path(directory) / name


def _parse_or(value: str, fallback: datetime) -> datetime:
    try:
        return parse_aware_rfc3339_utc(value)
    except ValueError:
        return fallback


__all__ = ["HOLDS", "MEDIA_EXTENSIONS", "TRASH", "media_hold_check", "media_trash_check"]

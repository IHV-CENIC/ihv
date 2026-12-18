"""Own the run state that each Mac media agent publishes after every run.

The media-landing and Nextcloud push agents each write one state file to the internal disk.
The watchdog's ``media-landing`` and ``nextcloud-push`` checks read its ``status``,
``reason``, and ``last_success_at`` fields, so both agents build those fields here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from common.io.json_helpers import write_json_object_atomically


def finish_run(
    path: Path,
    previous: Mapping[str, Any],
    *,
    started: datetime,
    errors: Sequence[str],
    skipped: str = "",
    fields: Mapping[str, Any],
    write: bool = True,
) -> dict[str, Any]:
    """Build the state of one finished run and write it owner-only.

    Args:
        path: State file on the internal disk.
        previous: State of the previous run, or an empty object. Its ``last_success_at``
            stays when this run does not succeed.
        started: Time that this run began.
        errors: Reasons that this run failed. One error makes the status ``failing``.
        skipped: Reason that this run did no work, such as a held lock. With no error, it
            makes the status ``skipped``.
        fields: Fields of the agent, such as its counts, after the common fields.
        write: Whether to write the file. A dry run returns the state and writes nothing.

    Returns:
        The state: ``version``, ``status``, ``reason``, ``run_started_at``, ``updated_at``,
        ``last_success_at``, then the agent fields.
    """

    status = "failing" if errors else "skipped" if skipped else "ok"
    state = {
        "version": 1,
        "status": status,
        "reason": "; ".join([*errors, skipped] if skipped else errors),
        "run_started_at": started.isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "last_success_at": (
            started.isoformat() if status == "ok" else str(previous.get("last_success_at", ""))
        ),
        **fields,
    }
    if write:
        write_json_object_atomically(path, state, parent_mode=0o700, file_mode=0o600)
    return state


__all__ = ["finish_run"]

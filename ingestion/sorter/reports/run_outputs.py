"""Own sorter report output and progress for the complete run lifecycle."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common.io.json_helpers import write_json as _write_json
from common.values.time_helpers import utc_now_iso_offset as _utc_now_iso_offset
from ingestion.sorter.field_extraction import as_dict, text_field
from ingestion.sorter.models import S3Context, MediaSet
from ingestion.sorter.reports.plaintext_file import (
    append_change_summary,
    append_report_set as _append_report_set,
    write_report_header,
)
from ingestion.sorter.reports.paths import build_source_payload
from ingestion.sorter.scan.inventory_reports import inventory_counts, load_json_report
from ingestion.sorter.set_reuse import (
    count_reused_set_reports,
    media_set_relative_path as _media_set_relative_path,
)


@dataclass
class SorterRunOutputs:
    """Own report paths, progress, and output ordering for one sorter run.

    Setup creates this owner before any report writes. Initialize loads the prior
    report before truncating text output. Per-set execution updates the same counters.
    Final output writes summary text and JSON before the completed heartbeat.

    Attributes:
        progress_path: Heartbeat JSON destination.
        unsorted_root: Source root shown in reports.
        run_date: Requested report date.
        source: Source description captured for progress updates.
        report_text_path: Plaintext report destination.
        json_report_path: Structured report destination.
        processed_sets: Number of handled sets.
        total_sets: Number of discovered sets, when known.
        current_set: Active set label, when available.
        current_file: Active file label, when available.
        previous_json_path: Optional prior report to load during initialization.
        s3ctx: Optional source context used for the final source description.
    """

    progress_path: Path
    unsorted_root: Path
    run_date: str
    source: dict[str, Any]
    report_text_path: Path
    json_report_path: Path
    processed_sets: int = 0
    total_sets: int | None = None
    current_set: str | None = None
    current_file: str | None = None

    previous_json_path: Path | None = None
    s3ctx: S3Context | None = None
    _previous_report: dict[str, Any] | None = field(default=None, init=False, repr=False)

    def write(self, *, status: str, phase: str, message: str | None = None) -> None:
        """Write the current heartbeat and emit its console status.

        Args:
            status: Current run status.
            phase: Current processing phase.
            message: Optional progress detail.

        Raises:
            OSError: If the heartbeat file cannot be written.
        """
        # Capture the same run fields before either file or console output.
        progress_path = self.progress_path
        unsorted_root = self.unsorted_root
        run_date = self.run_date
        processed_sets = self.processed_sets
        total_sets = self.total_sets
        source = self.source
        report_text_path = self.report_text_path
        json_report_path = self.json_report_path
        current_set = self.current_set
        current_file = self.current_file

        payload: dict[str, Any] = {
            "status": status,
            "phase": phase,
            "heartbeat_at": _utc_now_iso_offset(),
            "run_date": run_date,
            "unsorted_root": str(unsorted_root),
            "processed_sets": processed_sets,
            "total_sets": total_sets,
            "report_text_path": str(report_text_path),
            "json_report_path": str(json_report_path),
            "source": source,
        }
        if current_set is not None:
            payload["current_set"] = current_set
        if current_file is not None:
            payload["current_file"] = current_file
        if message is not None:
            payload["message"] = message

        _write_json(progress_path, payload, create_parents=True, ensure_ascii=False)

        total_sets_text = str(total_sets) if total_sets is not None else "?"
        parts = [
            "HEARTBEAT",
            f"status={status}",
            f"phase={phase}",
            f"processed={processed_sets}/{total_sets_text}",
        ]
        if current_set:
            parts.append(f"set={current_set}")
        if current_file:
            parts.append(f"file={current_file}")
        if message:
            parts.append(f"message={message}")
        print(" ".join(parts), flush=True)

    def initialize(self) -> dict[str, Any] | None:
        """Load prior state, seed text output, and write startup progress.

        Returns:
            The prior JSON report, or None when unavailable.

        Raises:
            OSError: If prior report reading or output writing fails.
            json.JSONDecodeError: If the prior report contains malformed JSON.
            RuntimeError: If the prior report is not a JSON object.
        """
        self._previous_report = load_json_report(self.previous_json_path)
        write_report_header(
            self.report_text_path,
            self.unsorted_root,
            None,
        )
        self.write(
            status="running",
            phase="startup",
            message="initializing sorter run",
        )
        return self._previous_report

    def record_discovery(self, count: int) -> None:
        """Set the discovered count and rewrite the text header.

        Args:
            count: Number of discovered media sets.

        Raises:
            OSError: If the text report cannot be written.
        """
        self.total_sets = count
        write_report_header(self.report_text_path, self.unsorted_root, count)
        with self.report_text_path.open("a", encoding="utf-8") as handle:
            handle.write(f"Discovered sets: {count}\n\n")
            handle.flush()

    def append_set_report(self, set_record: dict[str, Any]) -> dict[str, Any]:
        """Append one completed set record before advancing progress.

        Args:
            set_record: Complete record selected by set execution.

        Returns:
            The same record after its append and heartbeat succeed.

        Raises:
            OSError: If text append or heartbeat writing fails.
        """
        _append_report_set(self.report_text_path, set_record)
        self._mark_set_processed(message="set complete")
        return set_record

    def append_failed_set_report(
        self, set_record: dict[str, Any], error: Exception
    ) -> dict[str, Any]:
        """Append a failed record before formatting its error detail and progress.

        Args:
            set_record: Failed record constructed by set execution.
            error: Processing exception included in the heartbeat after the text append.

        Returns:
            The same failed record after its append and heartbeat succeed.

        Raises:
            OSError: If text append or heartbeat writing fails.
            Exception: If formatting error raises, after the text append succeeds.
        """
        _append_report_set(self.report_text_path, set_record)
        self._mark_set_processed(message=f"set failed; continuing: {error}")
        return set_record

    def append_reused_set_report(
        self,
        set_record: dict[str, Any],
        *,
        media_set: MediaSet,
        source_root: Path,
    ) -> dict[str, Any]:
        """Append a reused record before deriving its label and advancing progress.

        Args:
            set_record: Independent record selected from the previous report.
            media_set: Reused source set whose path supplies the active label.
            source_root: Execution root used for relative labels, independent of display paths.

        Returns:
            The same reused record after its append and heartbeat succeed.

        Raises:
            OSError: If text append or heartbeat writing fails.
            ValueError: If the set path is outside source_root, after the append succeeds.
        """
        _append_report_set(self.report_text_path, set_record)
        self._mark_set_processed(
            message="reused unchanged set from previous report",
            current_set=_media_set_relative_path(media_set, source_root),
        )
        return set_record

    def _mark_set_processed(self, *, message: str, current_set: str | None = None) -> None:
        """Advance counters and write a heartbeat after a successful text append.

        Args:
            message: Completion detail for the heartbeat.
            current_set: Reused set label, or None to retain the current label.

        Raises:
            OSError: If heartbeat writing fails after the counters advance.
        """
        self.processed_sets += 1
        if current_set is not None:
            self.current_set = current_set
        self.current_file = None
        self.write(status="running", phase="processing_sets", message=message)

    def finish(
        self,
        *,
        changes: dict[str, list[dict[str, Any]]],
        inventory: dict[str, dict[str, Any]],
        tree: dict[str, Any],
        set_reports: list[dict[str, Any]],
        media_metadata: dict[str, dict[str, Any]],
    ) -> None:
        """Write summary text, structured output, and the completed heartbeat.

        Args:
            changes: Inventory differences from the prior report.
            inventory: Current inventory keyed by relative path.
            tree: Current inventory tree.
            set_reports: Handled set records in processing order.
            media_metadata: Metadata cache included for S3 sources.

        Raises:
            OSError: If summary, JSON, or heartbeat writing fails.
        """
        self.write(
            status="running",
            phase="writing_summary",
            message="writing final report outputs",
        )
        append_change_summary(
            self.report_text_path,
            changes,
            _previous_generated_at_from_report(self._previous_report),
            _collect_discrepancy_notes(set_reports),
            reused_sets=count_reused_set_reports(set_reports),
        )
        _write_json(
            self.json_report_path,
            self._build_report_payload(
                inventory_summary=inventory_counts(inventory),
                inventory=inventory,
                tree=tree,
                changes=changes,
                set_reports=set_reports,
                source=build_source_payload(self.unsorted_root, self.s3ctx),
                media_metadata=media_metadata,
            ),
            create_parents=True,
            ensure_ascii=False,
        )
        self.write(
            status="completed",
            phase="completed",
            message="final report written",
        )

    def _build_report_payload(
        self,
        *,
        inventory_summary: dict[str, int],
        inventory: dict[str, dict[str, Any]],
        tree: dict[str, Any],
        changes: dict[str, list[dict[str, Any]]],
        set_reports: list[dict[str, Any]],
        source: dict[str, Any],
        media_metadata: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """Build this run's JSON report with the final source and inventory snapshot.

        Args:
            inventory_summary: Current inventory counts.
            inventory: Current normalized inventory entries.
            tree: Current inventory tree.
            changes: Differences from the prior report.
            set_reports: Handled set records in traversal order.
            source: Final source description, including current S3 context.
            media_metadata: Metadata cache retained for S3 sources.

        Returns:
            A JSON report using schema version 3.
        """
        unsorted_root = self.unsorted_root
        run_date = self.run_date
        report_text_path = self.report_text_path
        processed_sets = self.processed_sets

        reused_sets = count_reused_set_reports(set_reports)
        payload: dict[str, Any] = {
            "schema_version": 3,
            "generated_at": _utc_now_iso_offset(),
            "unsorted_root": str(unsorted_root),
            "run_date": run_date,
            "report_text_path": str(report_text_path),
            "inventory_summary": inventory_summary,
            "inventory": inventory,
            "tree": tree,
            "changes": changes,
            "sets": set_reports,
            "processed_sets": processed_sets,
            "source": source,
            "processing_summary": {
                "total_sets": len(set_reports),
                "handled_sets": processed_sets,
                "fresh_sets": max(0, processed_sets - reused_sets),
                "reused_sets": reused_sets,
            },
        }
        if source.get("mode") == "s3":
            payload["media_metadata"] = media_metadata
        return payload


def _previous_generated_at_from_report(previous_report: dict[str, Any] | None) -> str | None:
    """Extract the previous generated-at timestamp from a report payload.

    Args:
        previous_report: Prior JSON report payload, if available.

    Returns:
        The previous generated-at timestamp or ``None``.
    """
    if previous_report is None:
        return None
    return str(previous_report.get("generated_at") or "") or None


def _collect_discrepancy_notes(set_reports: list[dict[str, Any]]) -> list[str]:
    """Collect discrepancy notes from the set report payloads.

    Args:
        set_reports: List of structured set report payloads.

    Returns:
        A list of non-empty discrepancy notes.
    """
    notes: list[str] = []
    for set_report in set_reports:
        if str(set_report.get("status") or "").lower() == "failed":
            error_text = str(set_report.get("error") or "").strip()
            if error_text:
                notes.append(f"Set {set_report.get('set', 'UNKNOWN')} failed: {error_text}")
            continue

        set_created_info = as_dict(set_report.get("set_created"))
        note = text_field(set_created_info, "discrepancy_note")
        if note:
            notes.append(note)
    return notes


__all__ = ["SorterRunOutputs"]

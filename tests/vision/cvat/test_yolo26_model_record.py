"""Keep one owner for the YOLO26 ``model.json`` record that the writer and readers share."""

from __future__ import annotations

import pytest

from vision.cvat.yolo26_model_record import check_model_record, model_record

LABELS = ("vine", "trunk")
DIGEST = "a" * 64


def _record(**changes: object) -> dict[str, object]:
    record = model_record(
        role="instance",
        checkpoint="best.pt",
        checkpoint_sha256=DIGEST,
        labels=LABELS,
        training_run="runs/instance-v1",
        created_at="2026-12-18T00:00:00+00:00",
    )
    record.update(changes)
    return record


def _check(record: object) -> object:
    return check_model_record(record, role="instance", checkpoint="best.pt", labels=LABELS)


def test_a_written_record_passes_the_reader_check() -> None:
    """The fields the writer sets are the fields both readers require."""
    record = _record()

    assert _check(record) is record
    assert record == {
        "model_family": "YOLO26",
        "model_role": "instance",
        "checkpoint": "best.pt",
        "checkpoint_sha256": DIGEST,
        "labels": ["vine", "trunk"],
        "training_run": "runs/instance-v1",
        "created_at": "2026-12-18T00:00:00+00:00",
    }
    assert "validation_status" not in record


def test_the_writer_refuses_an_unknown_role() -> None:
    """Write no record for a detector role that no shim serves."""
    with pytest.raises(ValueError, match="role must be semantic or instance"):
        model_record(
            role="panoptic",
            checkpoint="best.pt",
            checkpoint_sha256=DIGEST,
            labels=LABELS,
            training_run=None,
            created_at="2026-12-18T00:00:00+00:00",
        )


@pytest.mark.parametrize(
    ("record", "message"),
    [
        (["not", "an", "object"], "must be a JSON object"),
        (_record(model_family="YOLO11"), "must declare model_family=YOLO26"),
        (_record(model_role="semantic"), "role does not match this detector service"),
        (_record(checkpoint="last.pt"), "checkpoint name does not match the staged file"),
        (_record(labels=["trunk", "vine"]), "labels do not match the fixed detector"),
        (_record(checkpoint_sha256="a" * 63), "needs a SHA-256 checkpoint digest"),
        (_record(checkpoint_sha256=None), "needs a SHA-256 checkpoint digest"),
    ],
)
def test_the_reader_check_names_the_first_field_that_does_not_match(
    record: object, message: str
) -> None:
    """Name the mismatched field, so a detector refuses the record with a clear reason."""
    with pytest.raises(ValueError, match=message):
        _check(record)

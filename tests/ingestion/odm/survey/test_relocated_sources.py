"""Keep moved and split captures in the survey under the identity it first saw."""

from __future__ import annotations

from pathlib import Path
import time
from typing import Any

import pytest

import ingestion.odm.survey.source_collection as collection
from common.io.json_helpers import write_json_object_atomically
from ingestion.odm.survey.relocations import SourceRelocations
from ingestion.odm.survey.source_inventory import source_inventory

BUCKET = "ihv-cenic"
UNSORTED = "IHV_UPLOAD/_unsorted/M3M/DJI_202606291149_001/"
ROUTE_1 = "IHV/SORTED/UGCS/Big-1/2026-06-29/m3m/"
ROUTE_2 = "IHV/SORTED/UGCS/Big-2/2026-06-29/m3m/"
BIG_1 = ROUTE_1 + "DJI_202606291149_001/"
BIG_2 = ROUTE_2 + "DJI_202606291149_001/"
NAMES = [
    "DJI_20260629115001_0001_D.JPG",
    "DJI_20260629115001_0001_MS_G.TIF",
    "DJI_20260629115201_0002_D.JPG",
    "DJI_20260629115201_0002_MS_G.TIF",
    "DJI_202606291149_001_Timestamp.MRK",
]


class _Bucket:
    """Serve delimiter listings from an in-memory map of key to size and ETag."""

    def __init__(self, objects: dict[str, tuple[int, str]]):
        self.objects = dict(objects)

    def list_objects_v2(self, *, Prefix: str, **_: Any) -> dict[str, Any]:
        contents, folders = [], set()
        for key, (size, etag) in sorted(self.objects.items()):
            if key.startswith(Prefix):
                rest = key[len(Prefix) :]
                if "/" in rest:
                    folders.add(Prefix + rest.split("/")[0] + "/")
                else:
                    contents.append(dict(Key=key, Size=size, ETag=etag))
        return dict(
            Contents=contents,
            CommonPrefixes=[dict(Prefix=f) for f in sorted(folders)],
            IsTruncated=False,
        )

    def move(self, pieces: dict[str, list[str]]) -> None:
        """Copy each named file of the original folder into its piece, then delete it."""
        for prefix, names in pieces.items():
            for name in names:
                self.objects[prefix + name] = self.objects.pop(UNSORTED + name)


@pytest.fixture
def survey(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Return a bucket, a journal with one qualified capture, and its first survey result."""
    bucket = _Bucket({UNSORTED + n: (100 + i, f'"{i:032x}"') for i, n in enumerate(NAMES)})
    inventory = source_inventory(bucket, UNSORTED, bucket=BUCKET)
    report = tmp_path / "qualified.json"
    write_json_object_atomically(report, dict(status="qualified", families=[], tag="kept"))
    state = dict(
        schema_version=1,
        products={},
        sources={
            UNSORTED: dict(
                status="qualified",
                inventory_sha256=inventory["inventory_sha256"],
                stable_since=time.time() - 10_000,
                report=str(report),
            )
        },
        crawl=dict(queue=[], token=None),
    )
    reviews: list[str] = []

    def review(client, value, root, *, budget_seconds):
        reviews.append(value["prefix"])
        return dict(status="qualified", families=[], tag="kept")

    monkeypatch.setattr(collection, "advance_survey_source_review", review)
    before = collection.collect_survey_sources(bucket, dict(bucket=BUCKET), state, tmp_path)
    return dict(
        bucket=bucket,
        inventory=inventory,
        state=state,
        before=before,
        reviews=reviews,
        root=tmp_path,
    )


def _relocate(survey: dict[str, Any], pieces: dict[str, list[str]]) -> SourceRelocations:
    """Move the capture into its pieces and record the verified relocation."""
    survey["bucket"].move(pieces)
    survey["state"]["crawl"] = dict(queue=[ROUTE_1, ROUTE_2], token=None)
    return SourceRelocations().record(
        [survey["inventory"]],
        [source_inventory(survey["bucket"], p, bucket=BUCKET) for p in pieces],
        at="2026-12-22T19:00:00Z",
    )


def _collect(survey: dict[str, Any], ledger: SourceRelocations) -> list[dict[str, Any]]:
    return collection.collect_survey_sources(
        survey["bucket"], dict(bucket=BUCKET), survey["state"], survey["root"], ledger
    )


@pytest.mark.parametrize(
    "pieces",
    [{BIG_1: NAMES}, {BIG_1: NAMES[:2] + NAMES[4:], BIG_2: NAMES[2:4]}],
    ids=["move", "split"],
)
def test_a_relocated_capture_keeps_its_first_seen_source_record(survey, pieces):
    """The survey sees the same qualified source, so discovery plans the same version."""
    reviews = list(survey["reviews"])
    ledger = _relocate(survey, pieces)

    after = _collect(survey, ledger)

    assert after == survey["before"]
    assert after[0]["prefix"] == UNSORTED and after[0]["status"] == "qualified"
    assert set(survey["state"]["sources"]) == {UNSORTED}
    assert (
        survey["state"]["sources"][UNSORTED]["inventory_sha256"]
        == survey["inventory"]["inventory_sha256"]
    )
    assert survey["reviews"] == reviews


def test_a_piece_found_before_the_ledger_leaves_the_journal(survey):
    """A crawl during the copy records the piece as pending, and the ledger removes it."""
    ledger = _relocate(survey, {BIG_1: NAMES})
    survey["state"]["sources"][BIG_1] = dict(first_seen=time.time(), status="pending")

    after = _collect(survey, ledger)

    assert set(survey["state"]["sources"]) == {UNSORTED}
    assert [s["status"] for s in after] == ["qualified"]


def test_a_relocated_capture_that_changed_is_held_without_native_reads(survey):
    """A file that changed after the move holds the capture instead of reading old keys."""
    reviews = list(survey["reviews"])
    ledger = _relocate(survey, {BIG_1: NAMES})
    survey["bucket"].objects[BIG_1 + NAMES[1]] = (999, '"' + "f" * 32 + '"')

    after = _collect(survey, ledger)

    assert after[0]["status"] == "held"
    assert after[0]["reason"] == "relocated_source_changed"
    assert survey["reviews"] == reviews


def test_a_relocated_capture_with_an_unfinished_review_is_held(survey):
    """Native review reads first-seen keys, so a relocated capture cannot resume it."""
    ledger = _relocate(survey, {BIG_1: NAMES})
    survey["state"]["sources"][UNSORTED].update(status="pending_layout")

    after = _collect(survey, ledger)

    assert after[0]["status"] == "held"
    assert after[0]["reason"] == "relocated_source_review_incomplete"

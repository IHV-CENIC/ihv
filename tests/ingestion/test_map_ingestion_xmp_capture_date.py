"""Capture-date evidence from XMP sidecars must survive intake."""

import pytest
from ingestion.media.media_set_record_options import MediaInspectionReaders
from ingestion.intake.unsorted_intake import build_unsorted_media_intake_report
from ingestion.intake.unsorted_intake_options import UnsortedIntakeOptions
from tests.support.map_ingestion_unsorted_report_support import object_lister, s3_object


def test_glasses_xmp_capture_date_precedes_upload_date() -> None:
    """A real glasses export keeps its capture day without inventing GPS."""
    stem = "IHV_UPLOAD/_unsorted/glasses/od_photo-1142_singular_display_fullPicture"
    content = """<x:xmpmeta xmlns:x="adobe:ns:meta/">
      <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
        <rdf:Description xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/">
          <photoshop:DateCreated>2026-07-24T12:35:13-07:00</photoshop:DateCreated>
        </rdf:Description>
      </rdf:RDF></x:xmpmeta>"""
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_sidecar_content=True),
        object_lister=object_lister(
            [
                s3_object(stem + ".heic", size=2565351, modified="2026-08-18T15:07:35+00:00"),
                s3_object(stem + ".xmp", size=367, modified="2026-08-18T15:07:34+00:00"),
            ]
        ),
        readers=MediaInspectionReaders(sidecar_loader=lambda *_args: content),
    )
    record = report["sets"][0]
    assert record["extracted_metadata"]["capture_date"] == "2026-07-24"
    assert record["extracted_metadata"]["capture_date_source"] == "xmp_sidecar"
    assert record["sorting_candidate"]["status"] == "needs_review"
    assert "no_gps" in record["set_flags"]


@pytest.mark.parametrize(
    "content",
    [
        "<broken",
        "<x/>",
        '<x xmlns:p="http://ns.adobe.com/photoshop/1.0/" p:DateCreated="invalid"/>',
    ],
)
def test_invalid_xmp_keeps_upload_fallback(content: str) -> None:
    """Broken or dateless XMP sidecars leave the S3 upload time as the capture date source."""
    stem = "IHV_UPLOAD/_unsorted/glasses/photo"
    report = build_unsorted_media_intake_report(
        UnsortedIntakeOptions(parse_sidecar_content=True),
        object_lister=object_lister(
            [
                s3_object(stem + ".heic", size=20),
                s3_object(stem + ".xmp", size=10),
            ]
        ),
        readers=MediaInspectionReaders(sidecar_loader=lambda *_: content),
    )
    assert report["sets"][0]["extracted_metadata"]["capture_date_source"] == "s3_last_modified"

"""Sorter set-date regression tests."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from tests.test_sort_unsorted_media_test_support import (
    GPS_LOCALIZATION,
    MODELS,
    SCAN_INVENTORY,
    SET_DATE_CACHE,
    SET_DATE_RESOLUTION,
)


class SortUnsortedMediaSetDateTests(unittest.TestCase):
    """Validate set-date cache and resolution helpers."""

    def test_load_media_metadata_cache_filters_to_current_inventory_keys(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
            key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
            object_map={},
        )
        previous_report = {
            "media_metadata": {
                "IHV_UPLOAD/_unsorted/I360/clip.mp4#etag-clip": {
                    "metadata_date": "2026-03-16"
                },
                "IHV_UPLOAD/_unsorted/I360/stale.mp4#etag-stale": {
                    "metadata_date": "2026-03-12"
                },
            }
        }
        current_inventory = {
            "I360/clip.mp4": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "I360/clip.mp4",
                    "type": "file",
                    "size": 1024,
                    "modified": "2026-03-14T12:34:56+00:00",
                    "etag": "etag-clip",
                }
            )
        }

        result = SET_DATE_RESOLUTION.load_media_metadata_cache(
            previous_report,
            current_inventory,
            s3ctx,
            s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
        )

        self.assertEqual(
            result,
            {"IHV_UPLOAD/_unsorted/I360/clip.mp4#etag-clip": {"metadata_date": "2026-03-16"}},
        )

    def test_extract_metadata_capture_date_uses_shared_runner(self) -> None:
        proc = subprocess.CompletedProcess(
            ["exiftool"],
            0,
            stdout=json.dumps(
                [
                    {
                        "CreateDate": "2026:03:17 12:00:00",
                    }
                ]
            ),
            stderr="",
        )

        with patch.object(SET_DATE_CACHE, "run_quiet_command", return_value=proc) as run_mock:
            parsed, tag = SET_DATE_CACHE.extract_metadata_capture_date(
                Path("/tmp/clip.mp4"),
                use_exiftool=True,
                exiftool_cmd="exiftool",
            )

        self.assertEqual(parsed, dt.date(2026, 3, 17))
        self.assertEqual(tag, "CreateDate")
        run_mock.assert_called_once_with(
            [
                "exiftool",
                "-json",
                "-DateTimeOriginal",
                "-CreateDate",
                "-MediaCreateDate",
                "-TrackCreateDate",
                "-ContentCreateDate",
                "-CreationDate",
                "-FileCreateDate",
                "/tmp/clip.mp4",
            ]
        )

    def test_extract_metadata_capture_date_accepts_warning_exit_codes(self) -> None:
        proc = subprocess.CompletedProcess(
            ["exiftool"],
            1,
            stdout=json.dumps(
                [
                    {
                        "CreateDate": "2026:03:17 12:00:00",
                    }
                ]
            ),
            stderr="warning: minor metadata issue",
        )

        with patch.object(SET_DATE_CACHE, "run_quiet_command", return_value=proc):
            parsed, tag = SET_DATE_CACHE.extract_metadata_capture_date(
                Path("/tmp/clip.mp4"),
                use_exiftool=True,
                exiftool_cmd="exiftool",
            )

        self.assertEqual(parsed, dt.date(2026, 3, 17))
        self.assertEqual(tag, "CreateDate")

    def test_resolve_created_date_candidate_prefers_expected_evidence_order(self) -> None:
        filename_candidate = SET_DATE_CACHE.SetDateCandidate(
            date=dt.date(2026, 3, 13),
            media_file=Path("/tmp/from-name.jpg"),
            source="filename",
        )
        last_modified_candidate = SET_DATE_CACHE.SetDateCandidate(
            date=dt.date(2026, 3, 14),
            media_file=Path("/tmp/from-mtime.jpg"),
            source="S3 LastModified",
        )
        metadata_candidate = SET_DATE_CACHE.SetDateCandidate(
            date=dt.date(2026, 3, 15),
            media_file=Path("/tmp/from-meta.jpg"),
            source="DateTimeOriginal",
        )

        created_date, resolved_via, created_file = (
            SET_DATE_RESOLUTION.resolve_created_date_candidate(
                "2026-03-20",
                filename_candidate=filename_candidate,
                last_modified_candidate=last_modified_candidate,
                metadata_candidate=metadata_candidate,
                metadata_from_cache=True,
            )
        )
        self.assertEqual(created_date.isoformat(), "2026-03-13")
        self.assertEqual(resolved_via, "filename")
        self.assertEqual(created_file, Path("/tmp/from-name.jpg"))

        created_date, resolved_via, created_file = (
            SET_DATE_RESOLUTION.resolve_created_date_candidate(
                "2026-03-20",
                filename_candidate=None,
                last_modified_candidate=last_modified_candidate,
                metadata_candidate=metadata_candidate,
                metadata_from_cache=True,
            )
        )
        self.assertEqual(created_date.isoformat(), "2026-03-14")
        self.assertEqual(resolved_via, "S3 LastModified")
        self.assertEqual(created_file, Path("/tmp/from-mtime.jpg"))

        created_date, resolved_via, created_file = (
            SET_DATE_RESOLUTION.resolve_created_date_candidate(
                "2026-03-20",
                filename_candidate=None,
                last_modified_candidate=None,
                metadata_candidate=metadata_candidate,
                metadata_from_cache=True,
            )
        )
        self.assertEqual(created_date.isoformat(), "2026-03-15")
        self.assertEqual(resolved_via, "embedded metadata cache")
        self.assertEqual(created_file, Path("/tmp/from-meta.jpg"))

    def test_build_set_date_info_prefers_filename_and_reuses_cached_metadata(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=[
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG"
            ],
            key_set={
                "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG"
            },
            object_map={},
        )
        media_set = MODELS.MediaSet(
            source="M3M",
            mode="folder-set",
            set_path=s3ctx.virtual_root / "M3M" / "DJI_202603130000_001",
            media_files=[
                s3ctx.virtual_root
                / "M3M"
                / "DJI_202603130000_001"
                / "DJI_20260313000000_0001_D.JPG"
            ],
        )
        inventory = {
            "M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG": (
                SCAN_INVENTORY.normalize_inventory_entry(
                    {
                        "path": "M3M/DJI_202603130000_001/DJI_20260313000000_0001_D.JPG",
                        "type": "file",
                        "size": 42,
                        "modified": "2026-03-18T00:00:00+00:00",
                        "etag": "etag-1",
                    }
                )
            )
        }
        cache_key = (
            "IHV_UPLOAD/_unsorted/M3M/DJI_202603130000_001/"
            "DJI_20260313000000_0001_D.JPG#etag-1"
        )
        media_metadata = {
            cache_key: {
                "metadata_date": "2026-03-16",
                "metadata_source": "DateTimeOriginal",
            }
        }

        with patch.object(
            GPS_LOCALIZATION,
            "ensure_s3_media_local",
            side_effect=AssertionError("should not download cached set-date metadata"),
        ):
            info = SET_DATE_RESOLUTION.build_set_date_info(
                media_set,
                "2026-03-20",
                s3ctx.virtual_root,
                inventory,
                media_metadata,
                s3ctx=s3ctx,
                use_exiftool=True,
                exiftool_cmd="exiftool",
                s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
                ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
            )

        self.assertEqual(info.created_date, "2026-03-13")
        self.assertEqual(info.resolved_via, "filename")
        self.assertEqual(info.metadata_date, "2026-03-16")
        self.assertEqual(info.filename_date, "2026-03-13")
        self.assertEqual(info.metadata_source, "DateTimeOriginal")
        self.assertEqual(info.last_modified_date, "2026-03-18")
        self.assertIn("differ by 3 days", info.discrepancy_note or "")
        self.assertEqual(media_metadata[cache_key]["created_date"], "2026-03-13")
        self.assertEqual(media_metadata[cache_key]["resolved_via"], "filename")

    def test_build_set_date_info_prefers_s3_last_modified_without_download(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
            key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
            object_map={},
        )
        media_set = MODELS.MediaSet(
            source="I360",
            mode="i360-video-set",
            set_path=s3ctx.virtual_root / "I360" / "clip.mp4",
            media_files=[s3ctx.virtual_root / "I360" / "clip.mp4"],
        )
        inventory = {
            "I360/clip.mp4": SCAN_INVENTORY.normalize_inventory_entry(
                {
                    "path": "I360/clip.mp4",
                    "type": "file",
                    "size": 1024,
                    "modified": "2026-03-14T12:34:56+00:00",
                    "etag": "etag-clip",
                }
            )
        }
        media_metadata: dict[str, dict[str, str]] = {}

        with patch.object(
            GPS_LOCALIZATION,
            "ensure_s3_media_local",
            side_effect=AssertionError("should not download when S3 LastModified is enough"),
        ):
            info = SET_DATE_RESOLUTION.build_set_date_info(
                media_set,
                "2026-03-20",
                s3ctx.virtual_root,
                inventory,
                media_metadata,
                s3ctx=s3ctx,
                use_exiftool=True,
                exiftool_cmd="exiftool",
                s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
                ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
            )

        cache_key = "IHV_UPLOAD/_unsorted/I360/clip.mp4#etag-clip"
        self.assertEqual(info.created_date, "2026-03-14")
        self.assertEqual(info.resolved_via, "S3 LastModified")
        self.assertIsNone(info.filename_date)
        self.assertIsNone(info.metadata_date)
        self.assertEqual(media_metadata[cache_key]["last_modified_date"], "2026-03-14")
        self.assertEqual(media_metadata[cache_key]["created_date"], "2026-03-14")

    def test_resolve_metadata_date_candidate_localizes_s3_before_extracting(self) -> None:
        s3ctx = MODELS.S3Context(
            bucket="ihv-cenic",
            prefix="IHV_UPLOAD/_unsorted",
            endpoint_url=None,
            virtual_root=Path("/__s3__/ihv-cenic/IHV_UPLOAD/_unsorted"),
            temp_root=Path("/__tmp__"),
            keys=["IHV_UPLOAD/_unsorted/I360/clip.mp4"],
            key_set={"IHV_UPLOAD/_unsorted/I360/clip.mp4"},
            object_map={},
        )
        media_file = s3ctx.virtual_root / "I360" / "clip.mp4"
        local_media = Path("/__tmp__/localized-clip.mp4")
        media_details = {
            media_file: SET_DATE_CACHE.MediaCacheDetails(
                rel_posix="I360/clip.mp4",
                inventory_entry={},
                cache_entry={},
            )
        }

        with (
            patch.object(
                GPS_LOCALIZATION,
                "ensure_s3_media_local",
                return_value=nullcontext(local_media),
            ) as ensure_local,
            patch.object(
                SET_DATE_RESOLUTION,
                "extract_metadata_capture_date",
                return_value=(dt.date(2026, 3, 17), "DateTimeOriginal"),
            ) as extract_metadata,
        ):
            candidate, from_cache = SET_DATE_RESOLUTION.resolve_metadata_date_candidate(
                [media_file],
                unsorted_root=s3ctx.virtual_root,
                inventory={},
                media_metadata={},
                media_details=media_details,
                filename_candidate=None,
                last_modified_candidate=None,
                s3ctx=s3ctx,
                use_exiftool=True,
                exiftool_cmd="exiftool",
                s3_key_from_rel=GPS_LOCALIZATION.s3_key_from_rel,
                ensure_s3_media_local=GPS_LOCALIZATION.ensure_s3_media_local,
            )

        self.assertFalse(from_cache)
        assert candidate is not None
        self.assertEqual(candidate.date, dt.date(2026, 3, 17))
        self.assertEqual(candidate.media_file, media_file)
        self.assertEqual(candidate.source, "DateTimeOriginal")
        ensure_local.assert_called_once_with(s3ctx, media_file)
        extract_metadata.assert_called_once_with(
            local_media,
            use_exiftool=True,
            exiftool_cmd="exiftool",
        )
        self.assertEqual(media_details[media_file].cache_entry["metadata_date"], "2026-03-17")
        self.assertEqual(
            media_details[media_file].cache_entry["metadata_source"],
            "DateTimeOriginal",
        )
        self.assertEqual(media_details[media_file].cache_entry["metadata_file"], "clip.mp4")


if __name__ == "__main__":
    unittest.main()

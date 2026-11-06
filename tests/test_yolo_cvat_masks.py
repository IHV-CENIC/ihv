"""Protect accepted CVAT mask conversion, overlap and ignored pixels."""

import xml.etree.ElementTree as ET

import pytest

from yolo.scripts.cvat_semantic_export_to_yolo import decode_mask, semantic_map


def test_smaller_cvat_mask_wins_overlap_and_unknown_pixels_stay_ignored():
    """Prefer the smaller accepted mask and preserve ignored pixels."""
    image = ET.fromstring("""<image width="3" height="2">
      <mask label="canopy" left="0" top="0" width="2" height="2" rle="0, 4" />
      <mask label="pipe" left="0" top="0" width="1" height="1" rle="0, 1" />
    </image>""")
    classes, stats = semantic_map(image)
    assert classes.tolist() == [[7, 0, 255], [0, 0, 255]]
    assert stats == {"regions": 2, "overlap_pixels": 1, "ignored_pixels": 2}


def test_cvat_mask_decoder_rejects_invalid_extent():
    """Reject a mask extent outside its declared image bounds."""
    mask = ET.fromstring('<mask left="1" top="0" width="2" height="1" rle="0, 2" />')
    with pytest.raises(ValueError, match="bounds"):
        decode_mask(mask, (2, 2))

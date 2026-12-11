"""Check person-mask geometry without loading an optional model runtime."""

import pytest

from ingestion.workflows.splat_video_masks import padded_person_boxes


def test_person_boxes_exclude_other_classes_and_pad_within_image_bounds():
    """Mask only confident person boxes, padded and clipped to the image bounds."""
    prediction = {
        "boxes": [[-5, 5, 40, 100], [50, 20, 80, 70], [2, 3, 8, 10]],
        "labels": [1, 3, 1],
        "scores": [0.9, 0.99, 0.4],
    }
    assert padded_person_boxes(prediction, width=100, height=80) == [(0, 0, 45, 80)]


def test_person_boxes_reject_invalid_coordinates_instead_of_leaving_people_unmasked():
    """Fail on a nonfinite person box instead of leaving that person unmasked."""
    prediction = {"boxes": [[1, 5, float("nan"), 10]], "labels": [1], "scores": [0.9]}
    with pytest.raises(ValueError, match="nonfinite"):
        padded_person_boxes(prediction, width=100, height=80)


@pytest.mark.parametrize("threshold", [0, 1.1, float("nan")])
def test_invalid_mask_threshold_fails_before_prediction(threshold):
    """Reject a zero, above-one, or NaN score threshold before reading any prediction."""
    with pytest.raises(ValueError, match="threshold"):
        padded_person_boxes({}, width=100, height=80, score_threshold=threshold)

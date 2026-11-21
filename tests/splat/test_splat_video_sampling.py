"""Keep frame budgets distributed across the entire selected recording interval."""

import pytest

from ingestion.workflows.splat_video_frames import sample_frame_indices


def test_sampling_budget_covers_both_ends_and_preserves_source_indices():
    indices = sample_frame_indices(frame_count=30000, fps=30, sample_fps=2, max_frames=500)
    assert len(indices) == 500
    assert indices[0] == 0
    assert indices[-1] == 29999
    assert max(b - a for a, b in zip(indices, indices[1:])) <= 61


@pytest.mark.parametrize(
    "frames,end,count", [(9759, None, 652), (9763, None, 652), (6414, 183, 366)]
)
def test_uncapped_two_fps_sampling_preserves_the_reviewed_p_intervals(frames, end, count):
    indices = sample_frame_indices(
        frame_count=frames, fps=30000 / 1001, sample_fps=2, end_seconds=end
    )
    assert len(indices) == count
    assert indices[0] == 0
    assert indices[-1] == (frames - 1 if end is None else 5484)
    assert max(b - a for a, b in zip(indices, indices[1:])) <= 16


def test_sampling_can_isolate_a_variant_and_omit_return_footage():
    indices = sample_frame_indices(
        frame_count=6414,
        fps=30000 / 1001,
        sample_fps=2,
        max_frames=500,
        start_seconds=10,
        end_seconds=180,
    )
    assert 299 <= indices[0] <= 300
    assert indices[-1] < 180 * 30000 / 1001
    assert len(indices) == 340


@pytest.mark.parametrize(
    "override",
    [
        {"sample_fps": 0},
        {"max_frames": 0},
        {"fps": float("nan")},
        {"start_seconds": 20, "end_seconds": 10},
    ],
)
def test_invalid_sampling_fails_without_starting_media_processes(override):
    with pytest.raises(ValueError):
        sample_frame_indices(
            **{**dict(frame_count=30000, fps=30, sample_fps=2, max_frames=500), **override}
        )


@pytest.mark.parametrize("yaws", [None, (-45, 45)])
def test_cached_panorama_finalization_records_terminal_omission_without_restitching(
    tmp_path, monkeypatch, yaws
):
    import json
    import shutil
    from PIL import Image
    from ingestion.workflows import splat_video_frames as frames

    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is required")
    root = tmp_path / "prepared"
    panos = root / "panoramas"
    panos.mkdir(parents=True)
    for index in (0, 30):
        image = Image.new("RGB", (512, 256))
        image.putdata(
            [(x // 2, min(255, y + index), 80) for y in range(256) for x in range(512)]
        )
        image.save(panos / f"{index}.jpg", quality=100)
    identity = {
        "objects": [{"key": "source.insv", "size": 1, "etag": "a"}],
        "source_version": "original",
    }
    (root / "sampling.json").write_text(
        json.dumps(
            {
                "source_identity": identity,
                "source_files": [{"name": "source.insv", "size": 1, "sha256": "0" * 64}],
                "source_probe": {"streams": [{"nb_frames": "61"}]},
                "native_fps": 30,
                "frame_indices": [0, 30, 60],
            }
        )
    )
    monkeypatch.setattr(
        frames,
        "run_adapter",
        lambda *args: pytest.fail("Cached frames must not be stitched again"),
    )
    projection = {} if yaws is None else {"yaws": yaws, "fov_degrees": 140}
    result = frames.finalize_i360_source(
        root,
        perspective_size=64,
        source_identity={**identity, "source_version": "current"},
        **projection,
    )
    assert result["requested_frame_indices"] == [0, 30, 60]
    assert result["frame_indices"] == [0, 30]
    assert result["omitted_terminal_frame_indices"] == [60]
    expected_yaws = (0, 90, -180, -90) if yaws is None else yaws
    assert tuple(camera["yaw_degrees"] for camera in result["cameras"]) == expected_yaws
    assert len(result["frames"]) == 2 * len(expected_yaws)
    assert result["source_identity"]["source_version"] == "current"
    assert result["original_source_identity"]["source_version"] == "original"

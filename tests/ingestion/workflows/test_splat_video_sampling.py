"""Keep frame budgets distributed across the entire selected recording interval."""

import pytest

from ingestion.workflows.splat_video_frames import sample_frame_indices


def test_sampling_budget_covers_both_ends_and_preserves_source_indices():
    """Spread a capped budget from the first to the last source frame with no large gap."""
    indices = sample_frame_indices(frame_count=30000, fps=30, sample_fps=2, max_frames=500)
    assert len(indices) == 500
    assert indices[0] == 0
    assert indices[-1] == 29999
    assert max(b - a for a, b in zip(indices, indices[1:])) <= 61


@pytest.mark.parametrize(
    "frames,end,count", [(9759, None, 652), (9763, None, 652), (6414, 183, 366)]
)
def test_uncapped_two_fps_sampling_preserves_the_reviewed_p_intervals(frames, end, count):
    """Keep the reviewed uncapped two fps frame counts, ends, and gaps for each interval."""
    indices = sample_frame_indices(
        frame_count=frames, fps=30000 / 1001, sample_fps=2, end_seconds=end
    )
    assert len(indices) == count
    assert indices[0] == 0
    assert indices[-1] == (frames - 1 if end is None else 5484)
    assert max(b - a for a, b in zip(indices, indices[1:])) <= 16


def test_sampling_can_isolate_a_variant_and_omit_return_footage():
    """Sample only inside the start and end seconds so return footage stays out."""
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
    """Reject a zero rate or budget, a NaN fps, or an inverted time window."""
    with pytest.raises(ValueError):
        sample_frame_indices(
            **{**dict(frame_count=30000, fps=30, sample_fps=2, max_frames=500), **override}
        )


@pytest.mark.parametrize(
    "projection",
    [{}, {"yaws": (-45, 45), "fov_degrees": 140}, {"eval_captures": [30, 60]}],
)
def test_cached_panorama_finalization_records_terminal_omission_without_restitching(
    tmp_path, monkeypatch, projection
):
    """Reuse cached panoramas and mark a missing last frame omitted, with both identities.

    A held-out capture that the export omitted leaves the split of the retained captures.
    """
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
    result = frames.finalize_i360_source(
        root,
        perspective_size=64,
        source_identity={**identity, "source_version": "current"},
        **projection,
    )
    assert result["requested_frame_indices"] == [0, 30, 60]
    assert result["frame_indices"] == [0, 30]
    assert result["omitted_terminal_frame_indices"] == [60]
    expected_yaws = projection.get("yaws", (0, 45, 90, -180, -90, -45))
    assert tuple(camera["yaw_degrees"] for camera in result["cameras"]) == expected_yaws
    assert len(result["frames"]) == 2 * len(expected_yaws)
    if "eval_captures" in projection:
        assert result["evaluation_captures"] == [30]
        assert result["frames"][1]["image_path"].endswith("view-00/eval_capture_000030.jpg")
    else:
        assert "evaluation_captures" not in result
    assert result["source_identity"]["source_version"] == "current"
    assert result["original_source_identity"]["source_version"] == "original"


def _fake_finalize(frames, received):
    """Return a finalizer stub that writes one view folder for each requested face."""
    import json

    def finalize(path, **kwargs):
        received.append(kwargs)
        selection = json.loads((path / "sampling.json").read_text())
        cameras = [
            {"folder": f"perspective/images/view-{i:02d}"} for i in range(len(kwargs["yaws"]))
        ]
        rows = []
        for camera in cameras:
            folder = path / camera["folder"]
            folder.mkdir(parents=True)
            for index in selection["frame_indices"]:
                file = folder / f"{index}.jpg"
                file.write_bytes(b"frame")
                rows.append(
                    {
                        "image_path": str(file.relative_to(path)),
                        "source_frame_index": index,
                        "sha256": frames.sha256_file(file),
                    }
                )
        return {
            **selection,
            "status": "prepared_images",
            "requested_frame_indices": selection["frame_indices"],
            "omitted_terminal_frame_indices": [],
            "frames": rows,
            "cameras": cameras,
        }

    return finalize


def test_i360_batches_reuse_completed_native_samples_after_failure(tmp_path, monkeypatch):
    """Keep exact source coverage and resubmit only an unpublished batch."""
    import json

    from ingestion.workflows import splat_video_frames as frames

    source = tmp_path / "source.insv"
    source.write_bytes(b"native source")
    destination = tmp_path / "prepared"
    calls = []
    monkeypatch.setattr(
        frames.subprocess,
        "check_output",
        lambda *args, **kwargs: json.dumps(
            {"streams": [{"r_frame_rate": "30/1", "nb_frames": "90"}]}
        ),
    )

    def export(args):
        indices = args[args.index("--frame-indices") + 1]
        calls.append(indices)
        if len(calls) == 2:
            raise RuntimeError("interrupted native export")

    monkeypatch.setattr(frames, "run_adapter", export)
    monkeypatch.setattr(frames, "finalize_i360_source", _fake_finalize(frames, []))
    with pytest.raises(RuntimeError, match="interrupted native export"):
        frames.prepare_i360_source([source], destination, batch_size=3, scratch_dir=tmp_path)

    result = frames.prepare_i360_source(
        [source], destination, batch_size=3, scratch_dir=tmp_path
    )
    assert calls == ["0,18,36", "53,71,89", "53,71,89"]
    assert result["status"] == "prepared_image_batches"
    assert result["frame_indices"] == [0, 18, 36, 53, 71, 89]
    assert len(result["batches"]) == 2
    retained_view = destination / "batch-0000" / "perspective/images/view-00/0.jpg"
    assert retained_view.is_file()

    with pytest.raises(ValueError, match="differs"):
        frames.prepare_i360_source(
            [source], destination, batch_size=3, scratch_dir=tmp_path, perspective_size=640
        )
    assert len(calls) == 3
    retained_view.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="invalid view"):
        frames.prepare_i360_source([source], destination, batch_size=3, scratch_dir=tmp_path)
    assert len(calls) == 3


def test_i360_batches_bind_and_verify_custom_faces(tmp_path, monkeypatch):
    """Store custom faces in the batch plan and expect one view folder for each face.

    A new default plan records its six faces.
    """
    import json

    from ingestion.workflows import splat_video_frames as frames

    source = tmp_path / "source.insv"
    source.write_bytes(b"native source")
    monkeypatch.setattr(
        frames.subprocess,
        "check_output",
        lambda *args, **kwargs: json.dumps(
            {"streams": [{"r_frame_rate": "30/1", "nb_frames": "90"}]}
        ),
    )
    monkeypatch.setattr(frames, "run_adapter", lambda args: None)
    received = []
    monkeypatch.setattr(frames, "finalize_i360_source", _fake_finalize(frames, received))
    custom = frames.prepare_i360_source(
        [source],
        tmp_path / "custom",
        batch_size=3,
        scratch_dir=tmp_path,
        yaws=[0, 45, 180],
        pitches=[-20, 0, -20],
    )
    default = frames.prepare_i360_source(
        [source], tmp_path / "default", batch_size=3, scratch_dir=tmp_path
    )
    held = frames.prepare_i360_source(
        [source],
        tmp_path / "held",
        batch_size=3,
        scratch_dir=tmp_path,
        eval_every=2,
        eval_offset=1,
    )

    assert custom["projection"]["yaws"] == [0, 45, 180]
    assert custom["projection"]["pitches"] == [-20, 0, -20]
    assert {row["views"] for row in custom["batches"]} == {9}
    assert received[0]["yaws"] == [0, 45, 180] and received[0]["pitches"] == [-20, 0, -20]
    assert default["projection"] == {
        "perspective_size": 1280,
        "fov_degrees": 110,
        "pitch_degrees": -20,
        "yaws": [0, 45, 90, 180, -90, -45],
    }
    assert {row["views"] for row in default["batches"]} == {18}
    # The plan holds the global list, so a batch boundary does not move the held-out captures.
    captures = held["requested_frame_indices"]
    assert held["projection"]["eval_captures"] == captures[1::2]
    assert received[-1]["eval_captures"] == captures[1::2]


def test_i360_plan_without_faces_resumes_only_with_the_four_faces(tmp_path, monkeypatch):
    """Read a plan that records no faces as the four faces of plans before December 20.

    Such a plan keeps its binding and verifies four view folders in each resumed batch. A
    request with the six default faces does not match it.
    """
    import json

    from ingestion.workflows import splat_video_frames as frames

    source = tmp_path / "source.insv"
    source.write_bytes(b"native source")
    monkeypatch.setattr(
        frames.subprocess,
        "check_output",
        lambda *args, **kwargs: json.dumps(
            {"streams": [{"r_frame_rate": "30/1", "nb_frames": "90"}]}
        ),
    )
    exports = []
    monkeypatch.setattr(frames, "run_adapter", exports.append)
    received = []
    monkeypatch.setattr(frames, "finalize_i360_source", _fake_finalize(frames, received))
    destination = tmp_path / "four-faces"
    four = (0, 90, 180, -90)

    first = frames.prepare_i360_source(
        [source], destination, batch_size=3, scratch_dir=tmp_path, yaws=four
    )
    plan = json.loads((destination / "batch-plan.json").read_text())
    assert "yaws" not in plan["projection"]
    assert {tuple(row["yaws"]) for row in received} == {four}
    assert {row["views"] for row in first["batches"]} == {12}

    with pytest.raises(ValueError, match="differs"):
        frames.prepare_i360_source([source], destination, batch_size=3, scratch_dir=tmp_path)
    resumed = frames.prepare_i360_source(
        [source], destination, batch_size=3, scratch_dir=tmp_path, yaws=list(four)
    )
    assert resumed["batches"] == first["batches"]
    assert len(exports) == 2


def test_i360_cli_passes_comma_separated_faces(tmp_path, monkeypatch):
    """Read one yaw and one pitch for each face from the command line."""
    from ingestion.workflows import splat_video_frames as frames

    calls = []
    monkeypatch.setattr(frames, "finalize_i360_source", lambda path, **kw: calls.append(kw))
    frames.main(
        [
            "--input",
            "unused.insv",
            "--output",
            str(tmp_path),
            "--finalize-existing",
            "--yaws",
            "0,45,180,-90",
            "--pitches",
            "-20,0,-20,-20",
        ]
    )

    assert calls[0]["yaws"] == [0.0, 45.0, 180.0, -90.0]
    assert calls[0]["pitches"] == [-20.0, 0.0, -20.0, -20.0]


def test_i360_cli_holds_out_every_nth_cached_capture(tmp_path, monkeypatch):
    """Hold out every nth cached capture when the command line finalizes a sample."""
    import json

    from ingestion.workflows import splat_video_frames as frames

    (tmp_path / "sampling.json").write_text(json.dumps({"frame_indices": [0, 15, 30, 45, 60]}))
    calls = []
    monkeypatch.setattr(frames, "finalize_i360_source", lambda path, **kw: calls.append(kw))
    arguments = ["--input", "unused.insv", "--output", str(tmp_path), "--finalize-existing"]
    frames.main([*arguments, "--eval-every", "2", "--eval-offset", "1"])
    frames.main(arguments)

    assert calls[0]["eval_captures"] == [15, 45]
    assert calls[1]["eval_captures"] is None

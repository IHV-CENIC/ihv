"""Exercise semantic video probing and sample extraction with real FFmpeg."""

import subprocess


from yolo.semantic_launcher.media import _extract_samples, _probe, _segment_frame_count


def test_two_video_streams_and_sample_frames(tmp_path):
    """Probe real video streams and extract complete normal and short-tail samples."""
    source = tmp_path / "dual.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=64x64:rate=12:duration=3",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=64x64:rate=12:duration=3",
            "-map",
            "0:v:0",
            "-map",
            "1:v:0",
            "-c:v",
            "libx264",
            "-y",
            str(source),
        ],
        check=True,
    )
    probe = _probe(source)
    assert len([stream for stream in probe["streams"] if stream["codec_type"] == "video"]) == 2
    segment = tmp_path / "segment-000.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(source),
            "-map",
            "0:v:1",
            "-an",
            "-vf",
            "scale=1536:1536:flags=lanczos,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-y",
            str(segment),
        ],
        check=True,
    )
    count = _segment_frame_count(segment)
    assert count == 36
    samples = _extract_samples(segment, tmp_path, count)
    assert [index for index, _ in samples] == [9, 18, 27]
    assert all(path.stat().st_size > 0 for _, path in samples)
    for tail_frames in (1, 2):
        short = tmp_path / f"short-{tail_frames}.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                str(segment),
                "-frames:v",
                str(tail_frames),
                "-c:v",
                "libx264",
                "-y",
                str(short),
            ],
            check=True,
        )
        assert _segment_frame_count(short) == tail_frames
        assert [index for index, _ in _extract_samples(short, tmp_path, tail_frames)] == list(
            range(tail_frames)
        )

"""Exercise semantic video probing and sample extraction with real FFmpeg."""

import subprocess

from vision.cvat.semantic_launcher.media import (
    _encode_command,
    _extract_samples,
    _probe,
    _segment_frame_count,
)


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
    directory = tmp_path / "stream1"
    directory.mkdir()
    subprocess.run(_encode_command(source, 1, directory), check=True)
    segment = directory / "segment-000.mp4"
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


def test_encode_writes_limited_range_from_a_full_range_source(tmp_path):
    """Keep the limited range of earlier runs for a full-range camera source.

    ffmpeg 5.1 converted a full-range source to the limited range without an explicit option.
    ffmpeg 7.1 keeps the source range unless the scale filter names an output range.
    """
    source = tmp_path / "full-range.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=64x64:rate=12:duration=1",
            "-vf",
            "format=yuvj420p",
            "-c:v",
            "libx264",
            # Tag the source like the i360 camera stream: full range and BT.709.
            "-color_range",
            "pc",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-y",
            str(source),
        ],
        check=True,
    )
    assert _probe(source)["streams"][0]["color_range"] == "pc"
    directory = tmp_path / "stream0"
    directory.mkdir()

    subprocess.run(_encode_command(source, 0, directory), check=True)

    stream = _probe(directory / "segment-000.mp4")["streams"][0]
    assert (stream["pix_fmt"], stream["color_range"]) == ("yuv420p", "tv")

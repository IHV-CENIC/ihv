"""The pull path probe: challenge, manifest choice, download meter, MTUs, and the verdict."""

from __future__ import annotations

from pathlib import Path

import pytest

from k8s.nodes import pull_path_probe as probe
from k8s.nodes.pull_path_probe import Download, Result


def test_a_bearer_challenge_gives_its_realm_and_service() -> None:
    """Docker Hub and GitLab both send a Bearer challenge with a realm and a service."""

    realm, parameters = probe.parse_challenge(
        'Bearer realm="https://auth.docker.io/token",service="registry.docker.io"'
    )

    assert realm == "https://auth.docker.io/token"
    assert parameters == {"service": "registry.docker.io"}
    with pytest.raises(LookupError):
        probe.parse_challenge('Basic realm="x"')


def test_the_probe_downloads_the_largest_layer_of_the_amd64_manifest() -> None:
    """An index names the linux/amd64 manifest, and its largest layer is the blob."""

    index = {
        "manifests": [
            {"digest": "sha256:arm", "platform": {"os": "linux", "architecture": "arm64"}},
            {"digest": "sha256:amd", "platform": {"os": "linux", "architecture": "amd64"}},
        ]
    }
    manifest = {
        "layers": [{"digest": "sha256:a", "size": 5}, {"digest": "sha256:b", "size": 9}]
    }

    assert probe.amd64_manifest(index) == "sha256:amd"
    assert probe.pick_blob(manifest) == ("sha256:b", 9)
    with pytest.raises(LookupError):
        probe.pick_blob({"layers": []})


def test_the_meter_counts_bytes_by_second_and_ends_at_the_size() -> None:
    """Three reads of 4 bytes in 2 s complete a 12-byte blob."""

    times = iter([0.0, 0.2, 1.1, 1.9])
    download = probe.measure(iter([4, 4, 4]), lambda: next(times), size=12)

    assert download.per_second == [4, 8]
    assert (download.bytes, download.complete, download.stalled) == (12, True, False)
    assert download.first_byte_seconds == 0.2


def test_the_meter_ends_a_download_without_bytes_for_the_stall_time() -> None:
    """Read timeouts for 15 s after the first bytes are a stall, like containerd's cancel."""

    times = iter([0.0, 0.5, *[1.0 + second for second in range(16)]])
    chunks = iter([1000, *[None] * 20])

    download = probe.measure(chunks, lambda: next(times), size=10_000, stall_seconds=15)

    assert download.stalled and not download.complete
    assert download.bytes == 1000 and download.longest_gap_seconds >= 15


def test_the_meter_stops_at_the_time_limit_of_a_slow_download() -> None:
    """A download that moves, but slowly, ends at the time limit and is not a stall."""

    times = iter([0.0, *[float(second) for second in range(1, 100)]])
    download = probe.measure(
        iter([10] * 200), lambda: next(times), size=1_000_000, max_seconds=30
    )

    assert not download.stalled and not download.complete
    assert download.seconds == 30 and download.bytes == 300


def test_the_mtus_of_each_interface(tmp_path: Path) -> None:
    """Each folder of ``/sys/class/net`` gives its MTU; a broken file is left out."""

    for name, text in (("eth0", "1450\n"), ("lo", "65536\n"), ("bad", "x")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "mtu").write_text(text)

    assert probe.read_mtus(tmp_path) == {"eth0": 1450, "lo": 65536}


def test_a_failed_step_or_a_stall_fails_the_probe() -> None:
    """The Job fails, so the failed-Job sweeper keeps the result."""

    good = Result("gitlab", download=Download(bytes=9, complete=True))

    assert not probe.failed([good])
    assert probe.failed([good, Result("dockerhub", error="TimeoutError: timed out")])
    assert probe.failed([Result("gitlab", download=Download(stalled=True))])
    assert probe.failed([Result("gitlab")])

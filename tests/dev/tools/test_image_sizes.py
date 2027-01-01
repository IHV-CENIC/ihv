"""The size file: reads from fake registries, and the committed file against our pins."""

from __future__ import annotations

from collections.abc import Mapping
import json

from dev.tools import image_sizes
from dev.tools.dependency_audit import Response
from dev.tools.image_pins import REPOSITORY_ROOT, parse, references
from k8s.images.pull_budget import SIZES_PATH, repository

OURS = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime"
INDEX = {
    "manifests": [
        {"digest": "sha256:arm", "platform": {"os": "linux", "architecture": "arm64"}},
        {"digest": "sha256:amd", "platform": {"os": "linux", "architecture": "amd64"}},
    ]
}
IMAGE = {"config": {"size": 1000}, "layers": [{"size": 2000}, {"size": 3000}]}
A, B, C, GONE = (f"sha256:{letter * 64}" for letter in "abcd")


def _json(body: object) -> Response:
    return Response(200, {}, json.dumps(body).encode())


def test_an_index_gives_the_size_of_its_linux_amd64_image_with_an_anonymous_token() -> None:
    """A 401 leads to a token, the index to its amd64 manifest, and the size adds layers."""

    challenge = 'Bearer realm="https://auth.docker.io/token",service="registry.docker.io"'
    calls: list[tuple[str, dict[str, str]]] = []

    def fetch(url: str, headers: Mapping[str, str], data: bytes | None) -> Response:
        calls.append((url, dict(headers)))
        if url.startswith("https://auth.docker.io/token"):
            return _json({"token": "t"})
        if "Authorization" not in headers:
            return Response(401, {"www-authenticate": challenge}, b"")
        return _json(INDEX if url.endswith("16.9") else IMAGE)

    assert image_sizes.image_size(parse("postgres:16.9"), fetch) == 6000
    assert [url.rsplit("/", 1)[-1] for url, _ in calls if "/v2/" in url] == [
        "16.9",
        "16.9",
        "sha256:amd",
    ]
    assert calls[-1][1]["Authorization"] == "Bearer t"


def test_a_removed_digest_falls_back_to_its_tag_and_is_reported() -> None:
    """A 404 for the digest still gives a size from the tag, and one refused line."""

    def fetch(url: str, headers: Mapping[str, str], data: bytes | None) -> Response:
        if url.endswith(GONE):
            return Response(404, {}, b"")
        return _json(IMAGE)

    ref = parse(f"quay.io/skopeo/stable:v1.25.1@{GONE}", "job.yaml", 3)
    sizes, errors = image_sizes.update([ref], {}, fetch)

    assert sizes == {"quay.io/skopeo/stable": 6000}
    assert len(errors) == 1 and "job.yaml:3" in errors[0] and "404" in errors[0]


def test_update_keeps_the_largest_size_and_an_old_size_that_no_registry_answers() -> None:
    """Two digests of a repository give the larger size; a refused repository keeps its old."""

    sizes_by_digest = {A: 5, B: 9}

    def fetch(url: str, headers: Mapping[str, str], data: bytes | None) -> Response:
        digest = url.rsplit("/", 1)[-1]
        if digest in sizes_by_digest:
            return _json(
                {"config": {"size": 0}, "layers": [{"size": sizes_by_digest[digest]}]}
            )
        return Response(500, {}, b"")

    refs = [parse(f"{OURS}@{A}"), parse(f"{OURS}@{B}"), parse(f"nginx:1@{C}")]
    sizes, errors = image_sizes.update(refs, {"nginx": 7, "gone": 1}, fetch)

    assert sizes == {OURS: 9, "nginx": 7}
    assert len(errors) == 1


def test_compose_files_are_left_out_and_check_names_missing_and_unused_sizes() -> None:
    """A Compose image needs no size; check names a missing and an unused repository."""

    refs = [
        parse("ihv/mosquitto-archive:1", "sensors/docker-compose.local-archive.yml", 1),
        parse(f"{OURS}@{A}", "k8s/job.yaml", 1),
    ]

    assert list(image_sizes.pinned(refs)) == [OURS]
    assert image_sizes.check(refs, {"postgres": 1}) == [
        f"no size: {OURS}",
        "unused size: postgres",
    ]


def test_the_committed_size_file_has_each_pinned_repository_and_no_other() -> None:
    """``k8s/config/image-sizes.json`` stays in step with our pins.

    Run ``python3 -m dev.tools.image_sizes update`` after a new repository.
    """

    refs = references(REPOSITORY_ROOT)

    problems = image_sizes.check(refs, image_sizes.read_sizes(SIZES_PATH))

    assert problems == [], "Run python3 -m dev.tools.image_sizes update. " + "; ".join(
        problems
    )


def test_the_runtime_reader_names_each_repository_as_the_pin_scan_does() -> None:
    """``pull_budget.repository`` runs in the image without ``dev``, so both must agree."""

    assert {
        ref.text for ref in references(REPOSITORY_ROOT) if repository(ref.text) != ref.name
    } == (set())

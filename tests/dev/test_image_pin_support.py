"""Behavior of the image rule helpers that other tests use in place of digest values."""

from __future__ import annotations

import pytest

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned, from_images

DIGEST = "sha256:" + "a" * 64


def test_assert_pinned_accepts_a_version_family_with_a_digest() -> None:
    """A Docker Hub spelling and a newer patch release still match the rule."""
    image = assert_pinned(
        f"docker.io/library/python:3.14.10-slim-trixie@{DIGEST}",
        "python",
        r"3\.14\.\d+-slim-trixie",
    )

    assert (image.name, image.tag, image.digest) == ("python", "3.14.10-slim-trixie", DIGEST)
    assert_pinned(f"{OUR_REGISTRY}ihv-operations@{DIGEST}", f"{OUR_REGISTRY}ihv-operations")


@pytest.mark.parametrize(
    ("text", "name", "tag"),
    [
        ("python:3.14.10-slim-trixie", "python", r"3\.14\.\d+-slim-trixie"),
        (f"python:3.15.2-slim-trixie@{DIGEST}", "python", r"3\.14\.\d+-slim-trixie"),
        (f"pypy:3.14.10-slim-trixie@{DIGEST}", "python", r"3\.14\.\d+-slim-trixie"),
        (f"{OUR_REGISTRY}ihv-operations:latest@{DIGEST}", f"{OUR_REGISTRY}ihv-operations", ""),
    ],
    ids=["no-digest", "other-family", "other-image", "unexpected-tag"],
)
def test_assert_pinned_fails_outside_the_rule(text: str, name: str, tag: str) -> None:
    """A missing digest, another version family, another image, or a stray tag fails."""
    with pytest.raises(AssertionError):
        assert_pinned(text, name, tag)


def test_from_images_lists_each_stage_in_order() -> None:
    """Each ``FROM`` gives its image and stage name, also after a platform option."""
    dockerfile = (
        "ARG BASE=node:26\n"
        f"FROM --platform=linux/amd64 node:26.7.0-alpine3.24@{DIGEST} AS build\n"
        "RUN npm ci\n"
        "FROM nginxinc/nginx-unprivileged:1.30.4-alpine3.24\n"
    )

    assert from_images(dockerfile) == [
        (f"node:26.7.0-alpine3.24@{DIGEST}", "build"),
        ("nginxinc/nginx-unprivileged:1.30.4-alpine3.24", ""),
    ]

"""Check image references by rule, so a digest update needs no test edit.

A test names the image and its version family, such as ``python`` and
``3\\.14\\.\\d+-slim-trixie``, and requires a full digest. ``python3 -m dev.tools.image_pins
update`` then moves a pin in our deploy files, and the tests keep their meaning. Equality
between two files, such as a check Pod and the profile that it checks, stays a direct
comparison of the two values.
"""

from __future__ import annotations

import re

from dev.tools.image_pins import OUR_REGISTRY, Reference, normal_name, parse

__all__ = ["OUR_REGISTRY", "assert_pinned", "from_images"]

_FROM = re.compile(
    r"^FROM[ \t]+(?:--platform=\S+[ \t]+)?(\S+)(?:[ \t]+AS[ \t]+(\S+))?[ \t]*$", re.M
)


def assert_pinned(text: str, name: str, tag: str = "") -> Reference:
    """Assert that ``text`` names one image with a matching tag and a full digest.

    Args:
        text: The reference as a file writes it.
        name: The image name, such as ``python`` or ``OUR_REGISTRY + "ihv-cvat-postgres"``.
        tag: A pattern that the whole tag must match. The empty default requires no tag.

    Returns:
        The parsed reference.
    """
    image = parse(text)
    assert image.name == normal_name(name), text
    assert re.fullmatch(tag, image.tag), text
    assert image.digest, text
    return image


def from_images(dockerfile: str) -> list[tuple[str, str]]:
    """Return the image and the stage name of each ``FROM`` line, in file order."""
    return [(match[1], match[2] or "") for match in _FROM.finditer(dockerfile)]

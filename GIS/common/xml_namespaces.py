"""Normalize ElementTree namespace-qualified tags across GIS XML formats."""

from __future__ import annotations


def local_name(tag: str) -> str:
    """Return an ElementTree tag without its optional namespace prefix.

    Args:
        tag: ElementTree tag in ``{namespace}name`` or unqualified form.

    Returns:
        Namespace-independent local tag name.
    """
    return tag.rsplit("}", 1)[-1]


__all__ = ["local_name"]

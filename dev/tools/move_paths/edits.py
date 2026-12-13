"""Collect the replacements for one text, so no rule rewrites the output of another rule.

Every rule finds its matches in the original text. A replacement that overlaps an earlier one
is dropped, so an old name that becomes the start of a new name is never rewritten twice.
"""

from __future__ import annotations

import re
from collections.abc import Callable


class Edits:
    """Non-overlapping replacements on one original text."""

    def __init__(self, text: str) -> None:
        self.text = text
        self._spans: list[tuple[int, int, str]] = []

    def add(self, start: int, end: int, replacement: str) -> bool:
        """Replace ``text[start:end]`` unless the span overlaps an earlier replacement.

        Returns:
            Whether the replacement was kept. A replacement equal to the original text is not
            kept, so it does not block a later rule.
        """
        if replacement == self.text[start:end]:
            return False
        if any(
            start < used_end and used_start < end for used_start, used_end, _ in self._spans
        ):
            return False
        self._spans.append((start, end, replacement))
        return True

    def sub(
        self, pattern: re.Pattern[str], replace: Callable[[re.Match[str]], str | None]
    ) -> None:
        """Add ``replace(match)`` for each match of ``pattern``; ``None`` keeps the match."""
        for match in pattern.finditer(self.text):
            replacement = replace(match)
            if replacement is not None:
                self.add(match.start(), match.end(), replacement)

    def result(self) -> str:
        """Return the text with every kept replacement."""
        parts, last = [], 0
        for start, end, replacement in sorted(self._spans):
            parts += [self.text[last:start], replacement]
            last = end
        parts.append(self.text[last:])
        return "".join(parts)

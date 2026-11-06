"""Bind each ingestion command's parser, handler and generic catalog requirement."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

ParserBuilder = Callable[[argparse._SubParsersAction], None]


@dataclass(frozen=True)
class CatalogCommand:
    """A command whose handler consumes the configured generic catalog store."""

    name: str
    add_parser: ParserBuilder
    run: Callable[[argparse.Namespace, Any], dict[str, Any]]


@dataclass(frozen=True)
class DirectCommand:
    """A command whose handler selects its own inputs.

    Most direct handlers still require generic catalog initialization for startup validation.
    Live-reference loaders and I360 execution bypass it, as their owners select their stores.
    """

    name: str
    add_parser: ParserBuilder
    run: Callable[[argparse.Namespace], dict[str, Any]]
    requires_catalog: bool = True


CommandSpec = CatalogCommand | DirectCommand

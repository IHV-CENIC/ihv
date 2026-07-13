"""Helper modules for the unsorted-media sorter."""

from __future__ import annotations

from .direct_script_bootstrap import bootstrap_sorter_paths as _bootstrap_sorter_paths

_bootstrap_sorter_paths()

# Importing a submodule attaches it to this package; remove that implementation detail from the
# package namespace so callers use the defining bootstrap module explicitly when needed.
globals().pop("direct_script_bootstrap", None)

__all__: list[str] = []

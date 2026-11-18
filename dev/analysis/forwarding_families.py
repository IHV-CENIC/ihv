"""Group production forwarding functions by the call target they expose."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dev.tools.python_source_facts import Forwarder, direct_forwarders  # noqa: E402
from dev.tools.python_sources import tracked_python_paths  # noqa: E402


def forwarders() -> list[Forwarder]:
    """Return production forwarders with their lexical owner and call target."""
    records: list[Forwarder] = []
    for path in tracked_python_paths(ROOT, existing_only=False):
        if "tests" in path.relative_to(ROOT).parts:
            continue
        records.extend(direct_forwarders(ROOT, path))
    return records


def _display(group: list[Forwarder]) -> None:
    """Print one forwarder group in stable location order."""

    for item in sorted(group, key=lambda value: (str(value.path), value.line)):
        print(f"  {item.path}:{item.line}:{item.owner}.{item.name} -> {item.target}")


def main() -> None:
    """Print same-owner and cross-module forwarding families."""

    records = forwarders()
    owner_groups: dict[tuple[Path, str, str], list[Forwarder]] = defaultdict(list)
    target_groups: dict[str, list[Forwarder]] = defaultdict(list)
    for item in records:
        owner_groups[(item.path, item.owner, item.target)].append(item)
        target_groups[item.target].append(item)

    same_owner = [group for group in owner_groups.values() if len(group) >= 2]
    same_owner.sort(key=lambda group: (-len(group), str(group[0].path), group[0].line))
    print(f"same_owner_forwarding_families={len(same_owner)}")
    for group in same_owner:
        print(f"OWNER target={group[0].target} members={len(group)}")
        _display(group)

    cross_module = [
        group for group in target_groups.values() if len({item.path for item in group}) >= 2
    ]
    cross_module.sort(
        key=lambda group: (-len(group), group[0].target, str(group[0].path), group[0].line)
    )
    print(f"cross_module_forwarding_families={len(cross_module)}")
    for group in cross_module:
        print(f"TARGET target={group[0].target} members={len(group)}")
        _display(group)


if __name__ == "__main__":
    main()

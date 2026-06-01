"""Shared block-grouping helpers for ThingsBoard soil dashboard generators."""

from __future__ import annotations


BLOCK_WIDGET_GROUPS = {
    "Ca-Cc": ("Cc", "Ca"),
}


def widget_group_for_block(block: str) -> str:
    """Return the rendered widget group for one vineyard block."""
    for group_name, blocks in BLOCK_WIDGET_GROUPS.items():
        if block in blocks:
            return group_name
    return block


def member_blocks_for_widget_group(group_name: str) -> tuple[str, ...]:
    """Return the concrete blocks represented by one widget group."""
    return BLOCK_WIDGET_GROUPS.get(group_name, (group_name,))


def label_without_block(
    base: str,
    block: str,
    *,
    preserve_unassigned: bool = False,
) -> str:
    """Remove the first block marker from a sensor label."""
    if preserve_unassigned and block == "UNASSIGNED":
        return base
    return base.replace(f" - {block}", "", 1)

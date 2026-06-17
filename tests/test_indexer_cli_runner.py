"""Regression tests for shared MCP indexer CLI dispatch helpers."""

from __future__ import annotations

import argparse
import sys

from ihv.indexer_cli_runner import IndexerCliRunSpec, run_indexer_cli


def test_indexer_cli_run_spec_dispatches_and_prints_summary(
    monkeypatch,
    capsys,
) -> None:
    """Run the shared CLI flow from one typed run spec object."""
    parser = argparse.ArgumentParser(description="Index docs")
    parser.add_argument("--value", default="demo")
    seen: list[str] = []

    def run_indexer(args) -> dict[str, object]:
        seen.append(args.value)
        return {
            "processed": 2,
            "skipped": 1,
            "failed": 0,
            "collection": "docs",
            "state_path": "state.json",
        }

    monkeypatch.setattr(sys, "argv", ["index-docs", "--value", "custom"])

    exit_code = run_indexer_cli(
        IndexerCliRunSpec(
            parser=parser,
            run_indexer=run_indexer,
            summary_style="multiline",
            summary_label="Done",
        )
    )

    assert exit_code == 0
    assert seen == ["custom"]
    assert capsys.readouterr().out == (
        "\n"
        "Done:\n"
        "  Processed: 2\n"
        "  Skipped: 1\n"
        "  Failed: 0\n"
        "  State: state.json\n"
        "  Collection: docs\n"
    )

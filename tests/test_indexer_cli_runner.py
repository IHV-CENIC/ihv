"""Regression tests for shared MCP indexer CLI dispatch helpers."""

from __future__ import annotations

import argparse
from pathlib import Path

from ihv.indexer_cli_runner import IndexerCliRunSpec, run_indexer_cli


def test_indexer_cli_run_spec_dispatches_and_prints_summary(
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

    exit_code = run_indexer_cli(
        IndexerCliRunSpec(
            parser=parser,
            run_indexer=run_indexer,
            summary_style="multiline",
            summary_label="Done",
        ),
        argv=["--value", "custom"],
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


def test_indexer_cli_run_spec_uses_standard_completion_defaults(capsys) -> None:
    """Use the shared multiline completion label when an indexer has no special summary."""

    parser = argparse.ArgumentParser(description="Index docs")

    def run_indexer(_args) -> dict[str, object]:
        return {
            "processed": 1,
            "skipped": 0,
            "failed": 0,
            "collection": "docs",
            "state_path": "state.json",
        }

    assert (
        run_indexer_cli(
            IndexerCliRunSpec(parser=parser, run_indexer=run_indexer),
            argv=[],
        )
        == 0
    )
    assert capsys.readouterr().out == (
        "\n"
        "Indexing complete:\n"
        "  Processed: 1\n"
        "  Skipped: 0\n"
        "  Failed: 0\n"
        "  State: state.json\n"
        "  Collection: docs\n"
    )


def test_standard_indexers_use_shared_summary_defaults() -> None:
    """Keep standard commands free of copied summary settings while PDFs retain theirs."""

    for source_path in (
        "mcp/src/ihv/index_code.py",
        "mcp/src/ihv/index_images.py",
        "mcp/src/ihv/index_videos.py",
    ):
        source = Path(source_path).read_text(encoding="utf-8")
        assert "summary_style=" not in source
        assert "summary_label=" not in source

    paper_source = Path("mcp/src/ihv/index_papers.py").read_text(encoding="utf-8")
    assert 'summary_style="single-line"' in paper_source
    assert 'summary_label="Indexed PDFs"' in paper_source
    assert "include_failed=False" not in paper_source

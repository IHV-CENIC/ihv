"""Regression tests for shared MCP indexer CLI dispatch helpers."""

from __future__ import annotations

import argparse
from pathlib import Path

from ihv.indexer_cli_parser import IndexerCommandParserSpec
from ihv.indexer_cli_runner import (
    IndexerCliRunSpec,
    build_indexer_run_settings,
    run_indexer_cli,
)


def test_indexer_run_settings_map_standard_parser_destinations(tmp_path: Path) -> None:
    """Map the common CLI namespace once, including extensions and positive limits."""

    args = argparse.Namespace(
        docs_dir=tmp_path / "docs",
        state_path=tmp_path / "state.json",
        qdrant_url="http://qdrant",
        collection="docs",
        embedding_model="bge",
        extensions=[".md", ".txt"],
        max_files=5,
        force_reindex=True,
        recreate_collection=True,
    )
    spec = IndexerCommandParserSpec(
        description="Index docs",
        path_flag="--docs-dir",
        path_help="Directory containing docs",
        path_required=True,
        collection_default="docs",
        embedding_model_default="bge",
        state_flag="--state-path",
        state_default=tmp_path / "default-state.json",
        state_help="Path to index state",
        extensions_default=(".md",),
        extensions_help="Document extensions",
    )

    settings = build_indexer_run_settings(args, spec)

    assert settings.root_dir == tmp_path / "docs"
    assert settings.state_path == tmp_path / "state.json"
    assert settings.qdrant_url == "http://qdrant"
    assert settings.collection == "docs"
    assert settings.embedding_model == "bge"
    assert settings.extensions == [".md", ".txt"]
    assert settings.max_files == 5
    assert settings.force_reindex is True
    assert settings.recreate_collection is True


def test_indexer_run_settings_support_custom_state_and_force_destinations(
    tmp_path: Path,
) -> None:
    """Preserve the paper CLI's custom destinations and indexer-owned extensions."""

    args = argparse.Namespace(
        papers_dir=tmp_path / "papers",
        state=tmp_path / "paper-state.json",
        qdrant_url="http://qdrant",
        collection="papers",
        embedding_model="bge",
        max_files=0,
        force=True,
        recreate_collection=False,
    )
    spec = IndexerCommandParserSpec(
        description="Index papers",
        path_flag="--papers-dir",
        path_help="Directory containing papers",
        path_default=tmp_path / "papers",
        collection_default="papers",
        embedding_model_default="bge",
        state_flag="--state",
        state_default=tmp_path / "paper-state.json",
        state_help="Path to paper index state",
        force_flag="--force",
        force_dest="force",
    )

    settings = build_indexer_run_settings(args, spec)

    assert settings.root_dir == tmp_path / "papers"
    assert settings.state_path == tmp_path / "paper-state.json"
    assert settings.extensions is None
    assert settings.max_files is None
    assert settings.force_reindex is True
    assert settings.recreate_collection is False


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

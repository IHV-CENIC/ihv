"""Regression coverage for explicit MCP script package paths."""

from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
MCP_SCRIPT_ENTRYPOINTS = (
    "chunk_pages.py",
    "embed_chunks.py",
    "extract_papers.py",
    "index_code.py",
    "index_images.py",
    "index_papers.py",
    "index_videos.py",
    "upsert_points.py",
)
CONTAINER_RUNTIME_SOURCES = (
    "mcp/Dockerfile",
    "mcp/Dockerfile.combined",
    "mcp/Dockerfile.gpu",
    "mcp/k8s/ingest-gpu-job.yaml",
    "mcp/k8s/mcp-gpu.yaml",
    "mcp/k8s/mcp.yaml",
)
MCP_SERVER_RUNTIME_COMMANDS = {
    "mcp/Dockerfile": 'CMD ["python", "-m", "ihv.mcp_server"]',
    "mcp/Dockerfile.gpu": 'CMD ["python", "-m", "ihv.mcp_server"]',
    "mcp/supervisord.conf": "command=python -m ihv.mcp_server",
    "mcp/k8s/mcp-gpu.yaml": "exec python -m ihv.mcp_server",
    "mcp/k8s/mcp.yaml": "exec python -m ihv.mcp_server",
    "mcp/scripts/macos_bootstrap.sh": '"$PY" -m ihv.mcp_server',
}


def test_mcp_scripts_do_not_restore_path_mutating_bootstrap() -> None:
    """Keep every direct MCP script dependent on configured package paths."""

    bootstrap_path = REPO_ROOT / "mcp" / "scripts" / "mcp_script_bootstrap.py"
    assert not bootstrap_path.exists()

    for entrypoint in MCP_SCRIPT_ENTRYPOINTS:
        source = (REPO_ROOT / "mcp" / "scripts" / entrypoint).read_text(encoding="utf-8")
        assert "mcp_script_bootstrap" not in source
        assert "ensure_mcp_src_on_path" not in source
        assert "sys.path" not in source


def test_mcp_runtime_entrypoints_configure_the_package_path() -> None:
    """Keep local and container entrypoints explicit about the ``ihv`` package path."""

    readme = (REPO_ROOT / "mcp" / "README.md").read_text(encoding="utf-8")
    assert "PYTHONPATH=mcp/src python -m ihv.mcp_server" in readme
    assert "PYTHONPATH=mcp/src python mcp/scripts/<entrypoint>.py" in readme

    macos_bootstrap = (REPO_ROOT / "mcp" / "scripts" / "macos_bootstrap.sh").read_text(
        encoding="utf-8"
    )
    assert 'PYTHONPATH="$REPO_ROOT/mcp/src${PYTHONPATH:+:$PYTHONPATH}"' in macos_bootstrap

    for relative_path in CONTAINER_RUNTIME_SOURCES:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "PYTHONPATH" in source
        assert "/app/mcp/src" in source


def test_mcp_server_uses_the_package_entrypoint_without_a_script_facade() -> None:
    """Keep every MCP server runtime on the canonical package module."""

    assert not (REPO_ROOT / "mcp" / "scripts" / "run_mcp_server.py").exists()
    assert (REPO_ROOT / "mcp" / "src" / "ihv" / "mcp_server.py").exists()

    for relative_path, command in MCP_SERVER_RUNTIME_COMMANDS.items():
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert command in source
        assert "run_mcp_server.py" not in source

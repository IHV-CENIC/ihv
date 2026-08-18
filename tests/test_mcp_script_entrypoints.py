"""Regression coverage for explicit MCP script package paths."""

from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
import subprocess


REPO_ROOT = Path(__file__).resolve().parents[1]
MCP_CLI_MODULES = (
    ("ihv.index_papers", "index_papers.py"),
    ("ihv.index_code", "index_code.py"),
    ("ihv.index_images", "index_images.py"),
    ("ihv.index_videos", "index_videos.py"),
    ("ihv.extract_papers", "extract_papers.py"),
    ("ihv.chunk_pages", "chunk_pages.py"),
    ("ihv.embed_chunks", "embed_chunks.py"),
    ("ihv.upsert_points", "upsert_points.py"),
    ("ihv.qdrant_counts", "qdrant_counts.py"),
    ("ihv.smoke_mcp_sse", "smoke_mcp_sse.py"),
)
CONTAINER_RUNTIME_SOURCES = (
    "mcp/Dockerfile",
    "mcp/Dockerfile.combined",
    "mcp/Dockerfile.gpu",
    "mcp/k8s/reference-ingest-cronjob.yaml",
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
    """Keep the retired direct-script bootstrap absent."""

    bootstrap_path = REPO_ROOT / "mcp" / "scripts" / "mcp_script_bootstrap.py"
    assert not bootstrap_path.exists()


def test_mcp_image_builder_allows_large_bounded_publishes_to_finish() -> None:
    """Keep the caller wait aligned with large CUDA image publication time."""

    source = (REPO_ROOT / "mcp/scripts/build_mcp_image_in_k8s.sh").read_text(encoding="utf-8")

    assert (
        'WAIT_TIMEOUT=2h "${root}/scripts/wait_job.sh" '
        '"${job_name}" "${K8S_NAMESPACE}"' in source
    )


def test_mcp_runtime_entrypoints_configure_the_package_path() -> None:
    """Keep local and container entrypoints explicit about the ``ihv`` package path."""

    readme = (REPO_ROOT / "mcp" / "README.md").read_text(encoding="utf-8")
    assert "PYTHONPATH=mcp/src ./.venv/bin/python -m ihv.mcp_server" in readme
    assert "PYTHONPATH=mcp/src python -m ihv.<entrypoint>" in readme

    macos_bootstrap = (REPO_ROOT / "mcp" / "scripts" / "macos_bootstrap.sh").read_text(
        encoding="utf-8"
    )
    assert 'PYTHONPATH="$REPO_ROOT/mcp/src${PYTHONPATH:+:$PYTHONPATH}"' in macos_bootstrap

    for relative_path in CONTAINER_RUNTIME_SOURCES:
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "PYTHONPATH" in source
        assert "/app/mcp/src" in source


def test_mcp_cli_modules_replace_script_facades() -> None:
    """Keep retrieval and operational commands on package-owned CLI modules."""

    for module_name, script_name in MCP_CLI_MODULES:
        module_spec = find_spec(module_name)
        assert module_spec is not None
        assert module_spec.origin is not None

        source = Path(module_spec.origin).read_text(encoding="utf-8")
        assert 'if __name__ == "__main__":' in source
        assert not (REPO_ROOT / "mcp" / "scripts" / script_name).exists()

    ingestion_manifest = (
        REPO_ROOT / "mcp" / "k8s" / "reference-ingest-cronjob.yaml"
    ).read_text(encoding="utf-8")
    assert "python -m ihv.index_papers" in ingestion_manifest
    assert "mcp/scripts/index_papers.py" not in ingestion_manifest

    readme = (REPO_ROOT / "mcp" / "README.md").read_text(encoding="utf-8")
    for module_name in (
        "ihv.extract_papers",
        "ihv.chunk_pages",
        "ihv.embed_chunks",
        "ihv.upsert_points",
        "ihv.qdrant_counts",
        "ihv.smoke_mcp_sse",
    ):
        assert f"PYTHONPATH=mcp/src python -m {module_name}" in readme
    assert "mcp/scripts/chunk_pages.py" not in readme
    assert "mcp/scripts/embed_chunks.py" not in readme
    assert "mcp/scripts/extract_papers.py" not in readme
    assert "mcp/scripts/upsert_points.py" not in readme
    assert "mcp/scripts/qdrant_counts.py" not in readme
    assert "mcp/scripts/smoke_mcp_sse.py" not in readme


def test_mcp_server_uses_the_package_entrypoint_without_a_script_facade() -> None:
    """Keep every MCP server runtime on the canonical package module."""

    assert not (REPO_ROOT / "mcp" / "scripts" / "run_mcp_server.py").exists()
    assert (REPO_ROOT / "mcp" / "src" / "ihv" / "mcp_server.py").exists()

    for relative_path, command in MCP_SERVER_RUNTIME_COMMANDS.items():
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert command in source
        assert "run_mcp_server.py" not in source


def test_macos_launchagent_scripts_require_the_repository_virtualenv(tmp_path: Path) -> None:
    """Reject missing managed environments before launchd or a global interpreter is used."""

    staged_root = tmp_path / "repo"
    staged_scripts = staged_root / "mcp" / "scripts"
    staged_scripts.mkdir(parents=True)
    home = tmp_path / "home"
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin"}

    for script_name in ("macos_bootstrap.sh", "install_launchagent.sh"):
        source_path = REPO_ROOT / "mcp" / "scripts" / script_name
        staged_path = staged_scripts / script_name
        staged_path.write_text(source_path.read_text(encoding="utf-8"), encoding="utf-8")

        proc = subprocess.run(
            ["sh", str(staged_path)],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

        assert proc.returncode == 1
        expected_error = f"Missing MCP virtualenv interpreter: {staged_root}/.venv/bin/python"
        assert expected_error in proc.stderr

    bootstrap_source = (staged_scripts / "macos_bootstrap.sh").read_text(encoding="utf-8")
    assert "command -v python3" not in bootstrap_source
    assert not (home / "Library" / "LaunchAgents").exists()

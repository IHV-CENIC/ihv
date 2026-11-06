"""Keep Sage publication with its standalone repository after staging retirement."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CANONICAL_URL = "https://gitlab.nrp-nautilus.io/ihv-cenic1/sage-lorawan"


def test_sage_staging_has_no_executable_or_publication_artifacts() -> None:
    """The retired application must not become an alternative source or release path."""
    retired = ROOT / "sage/ihv_chirpstack_forwarder"
    for relative in (
        "Dockerfile",
        "requirements.txt",
        "sage.yaml",
        "job.yaml",
        "app/main.py",
        "app/payloads.py",
        "app/runtime.py",
    ):
        assert not (retired / relative).exists()
    assert not (ROOT / "sage/__init__.py").exists()


def test_sage_guide_and_project_links_use_the_canonical_owner() -> None:
    """Integration guidance stays available without restoring the staged package."""
    guide = (ROOT / "sage/README.md").read_text()
    assert CANONICAL_URL in guide
    assert "../sensors/CHIRPSTACK.md" in guide
    assert "sage/README.md" in (ROOT / "README.md").read_text()
    assert "sage/README.md" in (ROOT / "ARCHITECTURE.md").read_text()

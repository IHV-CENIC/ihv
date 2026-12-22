"""Keep the public Splat viewer in the West region and serve only named experiment files."""

from pathlib import Path
import re

from tests.support.image_pin_support import OUR_REGISTRY, assert_pinned
from tests.support.k8s_manifest_support import manifest_resource

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "splat/review/deployment.yaml"
NGINX = ROOT / "splat/review/nginx.conf"


def test_viewer_prefers_the_west_region_and_names_no_host() -> None:
    """A region preference keeps the viewer in West; a host pin kept it on a faulty node."""
    pod = manifest_resource(MANIFEST, "Deployment")["spec"]["template"]["spec"]
    preferred = pod["affinity"]["nodeAffinity"][
        "preferredDuringSchedulingIgnoredDuringExecution"
    ]
    assert preferred == [
        {
            "weight": 100,
            "preference": {
                "matchExpressions": [
                    {
                        "key": "topology.kubernetes.io/region",
                        "operator": "In",
                        "values": ["us-west"],
                    }
                ]
            },
        }
    ]
    assert "kubernetes.io/hostname" not in MANIFEST.read_text()
    assert "nodeName" not in pod


def test_viewer_serves_experiment_files_as_ply_or_spz() -> None:
    """Experiments can ship as PLY or as SPZ, which is 11 times smaller for dense tiles."""
    lines = NGINX.read_text().splitlines()
    rule = next(line for line in lines if "EXPERIMENTS/SPLATS" in line)
    pattern, target = re.fullmatch(r'\s*rewrite "([^"]+)" (\S+) break;', rule).groups()
    assert target == "/ihv-cenic/IHV/EXPERIMENTS/SPLATS/PUBLIC/$1"
    sha = "a" * 64
    for name in (f"p-detail-{sha}.ply", f"p-detail-{sha}.spz"):
        match = re.fullmatch(pattern, f"/splats/data/experiments/{name}")
        assert match and match.group(1) == name
    for name in (f"p-detail-{sha}.ksplat", f"p-detail-{sha}.spz.gz", f"P-{sha}.spz", "p.spz"):
        assert not re.fullmatch(pattern, f"/splats/data/experiments/{name}")


def test_viewer_runs_our_image_by_digest() -> None:
    """The manifest names the viewer image by digest, so an apply needs no rendering step."""
    pod = manifest_resource(MANIFEST, "Deployment")["spec"]["template"]["spec"]
    (container,) = pod["containers"]
    assert_pinned(
        container["image"], OUR_REGISTRY + "ihv-splat-review", r"[0-9]{8}-[a-z0-9.-]+"
    )

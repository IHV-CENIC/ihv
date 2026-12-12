"""Keep the public Splat viewer in the West region without pinning it to a host."""

from pathlib import Path

from tests.support.k8s_manifest_support import manifest_resource

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "splat/review/deployment.yaml"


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

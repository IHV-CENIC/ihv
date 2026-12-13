"""Keep publication readback requests, bounded responses and visible-pixel proof unchanged."""

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json
from urllib.parse import parse_qs, urlsplit

from PIL import Image
import pytest

from ingestion.odm.direct import publication_readback as readback


class Reply(BytesIO):
    """Retain response read limits while providing real catalog and PNG bytes."""

    def __init__(self, body):
        super().__init__(body)
        self.limits = []

    def read(self, size=-1):
        self.limits.append(size)
        return super().read(size)


@pytest.fixture
def probe(monkeypatch):
    """Substitute only HTTP transport and inspect both complete requests."""
    product = {
        "dataset_id": "survey-area",
        "public_asset_uri": "https://objects.invalid/area.tif?version=x y&copy=2",
        "modality": "multispectral_orthomosaic",
    }
    feature = {
        "id": product["dataset_id"],
        "bbox": [-1, -1, 1, 1],
        "assets": {"image": {"href": product["public_asset_uri"]}},
    }
    calls, replies, bodies = [], [], []
    monkeypatch.setenv("MAP_STAC_API_URL", "https://catalog.invalid///")

    def run(*, features=None, alpha=255, item=None):
        png = BytesIO()
        Image.new("RGBA", (2, 2), (20, 40, 60, alpha)).save(png, format="PNG")
        bodies[:] = [
            json.dumps(
                {"features": [deepcopy(feature)] if features is None else features}
            ).encode(),
            png.getvalue(),
        ]
        replies[:] = [Reply(body) for body in bodies]
        pending = iter(replies)

        def fetch(request, *, timeout):
            calls.append((request, timeout))
            return next(pending)

        monkeypatch.setattr(readback, "urlopen", fetch)
        return readback.published_map_readback(
            product if item is None else item, "https://tiles.invalid///"
        )

    return product, feature, calls, replies, bodies, run


@pytest.mark.parametrize("modality", ["multispectral_orthomosaic", "rgb_orthomosaic"])
def test_complete_http_and_png_proof_contract(probe, modality):
    """Require exact catalog identity, bounded reads and the matching rendered tile proof."""
    product, _, calls, replies, bodies, run = probe
    product["modality"] = modality
    result = run()
    request, timeout = calls[0]
    assert request.full_url == "https://catalog.invalid/search"
    assert request.get_method() == "POST"
    assert request.data == b'{"ids": ["survey-area"], "limit": 2}'
    assert request.get_header("Content-type") == "application/json"
    assert timeout == 30
    tile, timeout = calls[1]
    parsed = urlsplit(tile)
    assert (parsed.scheme, parsed.netloc, parsed.path) == (
        "https",
        "tiles.invalid",
        "/cog/tiles/WebMercatorQuad/17/65536/65536.png",
    )
    expected = {"url": [product["public_asset_uri"]]}
    if modality == "multispectral_orthomosaic":
        expected.update(
            expression=["(b3-b1)/(b3+b1)"], rescale=["-1,1"], colormap_name=["rdylgn"]
        )
    assert parse_qs(parsed.query) == expected
    assert timeout == 60
    assert [reply.limits for reply in replies] == [[4 * 1024 * 1024], [4 * 1024 * 1024]]
    assert result == {
        "status": "passed",
        "dataset_id": "survey-area",
        "tile_url": tile,
        "png_sha256": sha256(bodies[1]).hexdigest(),
    }


@pytest.mark.parametrize("bad", ["absent", "duplicate", "wrong-id", "wrong-asset"])
def test_unmatched_catalog_stops_before_tile_request(probe, bad):
    """A successful catalog response cannot qualify another item or asset."""
    _, feature, calls, _, _, run = probe
    features = [deepcopy(feature)]
    if bad == "absent":
        features.clear()
    elif bad == "duplicate":
        features.append(deepcopy(feature))
    elif bad == "wrong-id":
        features[0]["id"] = "different"
    else:
        features[0]["assets"]["image"]["href"] += "-different"
    with pytest.raises(RuntimeError, match="not visible in STAC"):
        run(features=features)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "sample",
    [(0, 0), [], [0], [0, 0, 0], ["0", 0], [float("nan"), 0], [float("inf"), 0], [2, 0]],
)
def test_invalid_map_sample_stops_before_tile_request(probe, sample):
    """Keep list shape, numeric, finite and bounding-box sample checks before tile access."""
    product, _, calls, _, _, run = probe
    product["map_sample_point"] = sample
    with pytest.raises(ValueError, match="map sample point is invalid"):
        run()
    assert len(calls) == 1


def test_sample_on_bbox_edge_controls_tile_location(probe):
    """An explicit in-bounds sample replaces the catalog midpoint, including its edge."""
    product, feature, calls, _, _, run = probe
    feature["bbox"] = [-2, -2, 0, 0]
    product["map_sample_point"] = [0, 0]
    run()
    assert urlsplit(calls[1][0]).path.endswith("/17/65536/65536.png")


@pytest.mark.parametrize("alpha", [0, 1])
def test_visible_alpha_required_after_both_http_reads(probe, alpha):
    """Any visible pixel qualifies; a wholly transparent PNG remains pending."""
    _, _, calls, _, _, run = probe
    if alpha == 0:
        with pytest.raises(RuntimeError, match="no visible pixels"):
            run(alpha=alpha)
    else:
        assert run(alpha=alpha)["status"] == "passed"
    assert len(calls) == 2

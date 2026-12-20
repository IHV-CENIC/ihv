"""Exercise the SAM3 shim's Label Studio ML backend routes without a model."""

from __future__ import annotations

import base64
from pathlib import Path
from xml.etree import ElementTree

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from vision.sam3_shim.app import create_app
from vision.sam3_shim.cvat import shape_from_mask
from vision.sam3_shim.label_studio import label_studio_router, parse_label_config

CONFIG = """
<View>
  <Image name="image" value="$image"/>
  <PolygonLabels name="polygon" toName="image">
    <Label value="Leaf"/><Label value="Grape cluster"/>
  </PolygonLabels>
  <KeyPointLabels name="click" toName="image" smart="true">
    <Label value="Leaf"/><Label value="Grape cluster"/>
  </KeyPointLabels>
  <RectangleLabels name="box" toName="image" smart="true">
    <Label value="Leaf"/><Label value="Grape cluster"/>
  </RectangleLabels>
  <TextArea name="prompt" toName="image"/>
</View>
"""
WIDTH, HEIGHT = 40, 20
URI = "s3://sorted/BLOCKS/G/2026-03-03/m3m/flight/DJI_0001.JPG"


class Backend:
    """Record each SAM3 request and answer with one fixed CVAT mask."""

    def __init__(self, mask: np.ndarray, confidence: float = 0.9) -> None:
        """Keep the mask returned for every request."""
        self.mask = mask
        self.confidence = confidence
        self.calls: list[dict] = []

    def invoke(self, payload):
        """Record the payload and return the mask as a CVAT shape."""
        self.calls.append(dict(payload))
        shape = shape_from_mask(
            self.mask.reshape(-1).tolist(), WIDTH, HEIGHT, confidence=self.confidence
        )
        return {"shapes": [shape]}


def square_mask() -> np.ndarray:
    """Return a 10 by 6 pixel block at x 8-17 and y 4-9."""
    mask = np.zeros((HEIGHT, WIDTH), np.uint8)
    mask[4:10, 8:18] = 1
    return mask


@pytest.fixture
def roots(tmp_path):
    """Write one RGB task image under a temporary ``sorted`` bucket root."""
    path = tmp_path / "sorted" / "BLOCKS/G/2026-03-03/m3m/flight/DJI_0001.JPG"
    path.parent.mkdir(parents=True)
    Image.new("RGB", (WIDTH, HEIGHT), (10, 120, 30)).save(path, format="JPEG")
    return {"sorted": tmp_path / "sorted"}


def client(backend, roots) -> TestClient:
    """Serve only the Label Studio routes around a fake backend."""
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(label_studio_router(backend, roots=roots, model_version="test-1"))
    return TestClient(app)


def request(results, uri: str = URI) -> dict:
    """Build a Label Studio interactive predict request for one task."""
    return {
        "tasks": [{"id": 1, "data": {"image": uri}}],
        "label_config": CONFIG,
        "project": "1.1766000000",
        "params": {"context": {"result": results}},
    }


def click(x: float, y: float, label: str = "Leaf", positive: bool = True) -> dict:
    """Return a smart keypoint region in percent of the image."""
    return {
        "type": "keypointlabels",
        "original_width": WIDTH,
        "original_height": HEIGHT,
        "is_positive": positive,
        "value": {"x": x, "y": y, "width": 0.5, "keypointlabels": [label]},
    }


def test_status_routes_answer_without_a_model(roots):
    """Health, setup, and versions report the backend without calling SAM3."""
    backend = Backend(square_mask())
    http = client(backend, roots)
    assert http.get("/health").json() == {"status": "UP", "model_class": "SAM3"}
    assert http.post("/setup", json={"project": "1.1"}).json() == {"model_version": "test-1"}
    assert http.get("/versions").json() == {"versions": ["test-1"]}
    assert backend.calls == []


def test_clicks_become_pixel_points_and_the_mask_a_percent_polygon(roots):
    """Clicks convert to pixels, and the mask returns as one labelled polygon."""
    backend = Backend(square_mask())
    body = client(backend, roots).post(
        "/predict", json=request([click(25, 50), click(75, 25, positive=False)])
    )
    assert body.status_code == 200
    call = backend.calls[0]
    assert call["pos_points"] == [[10.0, 10.0]]
    assert call["neg_points"] == [[30.0, 5.0]]
    assert base64.b64decode(call["image"])[:2] == b"\xff\xd8"
    prediction = body.json()["results"][0]
    assert prediction["model_version"] == "test-1"
    assert prediction["score"] == pytest.approx(0.9)
    (region,) = prediction["result"]
    assert region["from_name"] == "polygon" and region["to_name"] == "image"
    assert region["value"]["polygonlabels"] == ["Leaf"]
    xs = [point[0] for point in region["value"]["points"]]
    ys = [point[1] for point in region["value"]["points"]]
    assert (min(xs), max(xs)) == (20.0, 42.5)
    assert (min(ys), max(ys)) == (20.0, 45.0)


def test_each_prediction_gets_new_region_ids(roots):
    """Two prompts on one task return regions with different IDs.

    The editor treats results that share an ID as one region, so a fixed ID would merge the
    second smart click into the first instance instead of adding a new one.
    """
    http = client(Backend(square_mask()), roots)
    ids = [
        http.post("/predict", json=request([click(25, 50)])).json()["results"][0]["result"][0][
            "id"
        ]
        for _ in range(2)
    ]
    assert ids[0] != ids[1]
    assert all(region_id.startswith("sam3-") for region_id in ids)


def test_box_and_text_prompt_reach_sam3_and_text_names_the_label(roots):
    """A rectangle becomes CVAT corners, and a text prompt that names a label sets it."""
    backend = Backend(square_mask())
    box = {
        "type": "rectanglelabels",
        "original_width": WIDTH,
        "original_height": HEIGHT,
        "value": {"x": 10, "y": 10, "width": 50, "height": 50, "rectanglelabels": []},
    }
    text = {"type": "textarea", "value": {"text": ["grape cluster"]}}
    body = client(backend, roots).post("/predict", json=request([box, text]))
    assert body.status_code == 200
    call = backend.calls[0]
    assert call["obj_bbox"] == [[4.0, 2.0], [24.0, 12.0]]
    assert call["text_prompts"] == ["grape cluster"]
    region = body.json()["results"][0]["result"][0]
    assert region["value"]["polygonlabels"] == ["Grape cluster"]


def test_polygon_keeps_the_largest_part_and_fills_holes(roots):
    """A mask with a hole and a second small part returns one outline of the large part."""
    mask = square_mask()
    mask[6:8, 11:14] = 0
    mask[14:19, 30:35] = 1
    backend = Backend(mask)
    body = client(backend, roots).post("/predict", json=request([click(25, 50)]))
    (region,) = body.json()["results"][0]["result"]
    xs = [point[0] for point in region["value"]["points"]]
    assert max(xs) == 42.5


def test_proxy_urls_resolve_and_unsafe_keys_fail(roots):
    """A Label Studio proxy URL maps to the mount, and escapes or other buckets fail."""
    backend = Backend(square_mask())
    http = client(backend, roots)
    encoded = base64.b64encode(URI.encode()).decode().rstrip("=")
    proxy = f"/tasks/1/resolve/?fileuri={encoded}"
    assert http.post("/predict", json=request([click(25, 50)], proxy)).status_code == 200
    escape = http.post("/predict", json=request([click(25, 50)], "s3://sorted/../x.JPG"))
    other = http.post("/predict", json=request([click(25, 50)], "s3://seed/x.JPG"))
    assert escape.status_code == 400 and other.status_code == 400
    assert len(backend.calls) == 1


def test_bad_prompts_fail_and_missing_context_returns_nothing(roots):
    """An unknown label or a size mismatch fails, and a request without context is empty."""
    backend = Backend(square_mask())
    http = client(backend, roots)
    unknown = http.post("/predict", json=request([click(25, 50, label="Trunk")]))
    resized = dict(click(25, 50), original_width=WIDTH * 2)
    mismatch = http.post("/predict", json=request([resized]))
    empty = http.post("/predict", json={"tasks": [{"data": {"image": URI}}]})
    assert unknown.status_code == 400 and "Trunk" in unknown.json()["detail"]
    assert mismatch.status_code == 400
    assert empty.json() == {"results": []}
    assert backend.calls == []


def test_shim_app_serves_cvat_and_label_studio_routes(roots, monkeypatch):
    """The SAM3 shim app keeps its CVAT routes and adds the Label Studio routes."""
    monkeypatch.setenv("LABEL_STUDIO_BUCKET_ROOTS", f"sorted={roots['sorted']}")
    http = TestClient(create_app(backend=Backend(square_mask())))
    assert http.get("/health").json()["status"] == "UP"
    assert http.get("/healthz").status_code == 200
    assert http.post("/predict", json=request([click(25, 50)])).status_code == 200


def test_shipped_instance_config_matches_the_backend():
    """The repo's Label Studio config parses, and its prompt tools share the polygon labels."""
    path = Path(__file__).parents[3] / "vision/config/label-studio/leaf-cluster-instances.xml"
    xml = path.read_text(encoding="utf-8")
    config = parse_label_config(xml)
    root = ElementTree.fromstring(xml)

    assert config.image_key == "image"
    assert config.polygon_labels == ("leaf", "grape_cluster")
    for tag in ("KeyPointLabels", "RectangleLabels"):
        tool = next(root.iter(tag))
        assert tool.get("smart") == "true"
        assert tool.get("toName") == config.image_name
        assert tuple(label.get("value") for label in tool.iter("Label")) == (
            config.polygon_labels
        )
    assert next(root.iter("TextArea")).get("toName") == config.image_name

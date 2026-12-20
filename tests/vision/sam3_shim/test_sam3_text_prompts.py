"""Exercise SAM3 text and example inference through the CVAT HTTP contract."""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace

from fastapi.testclient import TestClient
import numpy as np
import pytest

from vision.sam3_shim.app import create_app
from vision.sam3_shim import backends


class Inputs(dict):
    """Keep processor payloads inspectable without a GPU runtime."""

    def to(self, device):
        """Return the payload on the fake model device."""
        return self


class Model:
    """Record model placement and distinguish tracker and concept calls."""

    def __init__(self, name, events):
        """Bind the model identity to a shared ordered call record."""
        self.name = name
        self.events = events
        self.device = "cuda"

    def to(self, device):
        """Record the device move before inference."""
        self.events.append((self.name, "to", device))
        self.device = device
        return self

    def __call__(self, **kwargs):
        """Return outputs after recording the complete inference payload.

        Concept outputs hold two queries, and their logits carry the query numbers so the fake
        processor can return the masks of a slice of queries.
        """
        self.events.append((self.name, "call", kwargs))
        if self.name == "concept":
            return SimpleNamespace(
                pred_logits=np.array([[0, 1]]),
                pred_boxes=np.zeros((1, 2, 4)),
                pred_masks=np.zeros((1, 2, 1, 1)),
                presence_logits=None,
            )
        return SimpleNamespace(pred_masks=SimpleNamespace(cpu=lambda: "tracker-mask"))


class Processor:
    """Provide separate full-resolution masks and instance confidence scores."""

    def __init__(self, events):
        """Bind processor calls to the shared record."""
        self.events = events

    def __call__(self, **kwargs):
        """Record prompt geometry and retain original output dimensions."""
        self.events.append(("processor", kwargs))
        return Inputs(original_sizes=np.array([[3, 4]]))

    def post_process_masks(self, masks, sizes):
        """Return a clicked example occupying a proper subregion of the image."""
        return [np.array([[[0, 0, 0, 0], [0, 1, 1, 0], [0, 0, 0, 0]]])]

    def post_process_instance_segmentation(self, outputs, **kwargs):
        """Return the instances of the given queries at the original frame dimensions."""
        self.events.append(("post-process", kwargs))
        masks = np.array(
            [
                [[1, 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
                [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 1, 1]],
            ]
        )
        queries = [int(query) for query in outputs.pred_logits[0]]
        return [{"masks": masks[queries], "scores": np.array([0.9, 0.7])[queries]}]


@pytest.fixture
def runtime(monkeypatch):
    """Inject loaded models while exercising real routing and mask encoding."""
    events = []
    backend = backends.Sam3TrackerBackend()
    backend._loaded = True
    backend.device_name = "cuda"
    backend._model = Model("tracker", events)
    backend._concept_model = Model("concept", events)
    backend._processor = Processor(events)
    backend._concept_processor = Processor(events)
    backend._torch = SimpleNamespace(no_grad=nullcontext)
    monkeypatch.setattr(backends, "_decode_image", lambda _: "image")
    return backend, events


def test_text_prompt_with_click_returns_separate_full_image_instances(runtime):
    """Preserve instances, confidence, example geometry, and original mask bounds."""
    backend, events = runtime
    with TestClient(create_app(backend)) as client:
        response = client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "pth-facebookresearch-sam3"},
            json={"image": "base64", "text_prompts": [" leaf "], "pos_points": [[1, 1]]},
        )
    assert response.status_code == 200
    shapes = response.json()["shapes"]
    assert len(shapes) == 2
    assert shapes[0]["points"] != shapes[1]["points"]
    assert all(shape["points"][-4:] == [0, 0, 3, 2] for shape in shapes)
    assert [shape["attributes"][0]["value"] for shape in shapes] == ["0.900000", "0.700000"]
    prompts = [event[1] for event in events if event[0] == "processor"]
    assert prompts[0]["input_points"] == [[[[1.0, 1.0]]]]
    assert prompts[1]["text"] == "leaf"
    assert prompts[1]["input_boxes"] == [[[1.0, 1.0, 3.0, 2.0]]]
    assert prompts[1]["input_boxes_labels"] == [[1]]
    assert ("tracker", "to", "cpu") in events
    assert events.index(("tracker", "to", "cpu")) < events.index(("concept", "to", "cuda"), 2)
    assert (
        "post-process",
        {
            "threshold": 0.05,
            "mask_threshold": 0.5,
            "target_sizes": [[3, 4]],
        },
    ) in events


def test_concept_queries_post_process_in_chunks(runtime, monkeypatch):
    """Each chunk of concept queries is upsampled to full size on its own.

    Post-processing all kept masks of a 5280 by 3956 photo at once needed 7 GiB on the GPU,
    so the backend post-processes CONCEPT_CHUNK queries at a time.
    """
    backend, events = runtime
    monkeypatch.setattr(backends, "CONCEPT_CHUNK", 1)
    response = backend.invoke({"image": "base64", "text_prompts": ["leaf"]})
    calls = [event[1] for event in events if event[0] == "post-process"]
    assert calls == [{"threshold": 0.05, "mask_threshold": 0.5, "target_sizes": [[3, 4]]}] * 2
    shapes = response["shapes"]
    assert [shape["attributes"][0]["value"] for shape in shapes] == ["0.900000", "0.700000"]
    assert shapes[0]["points"] != shapes[1]["points"]


class FakeTensor:
    """Expose the tensor methods that the score reader uses on a NumPy array."""

    def __init__(self, values):
        """Hold the score values."""
        self.values = np.asarray(values)

    def detach(self):
        """Return the same values, as a tensor without a graph does."""
        return self

    def cpu(self):
        """Return the same values, as a tensor on the CPU does."""
        return self

    def reshape(self, *shape):
        """Return the values as a NumPy array of the requested shape."""
        return self.values.reshape(*shape)


class ScoredTracker(Model):
    """Return tracker outputs with the score field of transformers 5.26.0."""

    def __call__(self, **kwargs):
        """Add one mask score to the recorded tracker output."""
        outputs = super().__call__(**kwargs)
        outputs.iou_scores = FakeTensor([[[0.8125]]])
        return outputs


def test_click_only_reports_tracker_scores_as_confidence(runtime):
    """Report the tracker's mask score as the confidence of the click-only mask."""
    backend, events = runtime
    backend._model = ScoredTracker("tracker", events)
    shapes = backend.invoke({"pos_points": [[1, 1]]})["shapes"]
    assert [shape["attributes"][0]["value"] for shape in shapes] == ["0.812500"]


def test_click_only_keeps_the_tracker_path_after_text_inference(runtime):
    """Restore the tracker device and keep text mode out of later click-only calls."""
    backend, events = runtime
    backend.invoke({"text_prompts": ["leaf"]})
    events.clear()
    result = backend.invoke({"pos_points": [[1, 1]], "neg_points": [[0, 0]]})
    assert len(result["shapes"]) == 1
    assert events[:2] == [("concept", "to", "cpu"), ("tracker", "to", "cuda")]
    assert not any(event[:2] == ("concept", "call") for event in events)
    prompt = next(event[1] for event in events if event[0] == "processor")
    assert prompt["input_labels"] == [[[1, 0]]]
    assert "text" not in prompt


@pytest.mark.parametrize("value", ["leaf", [""], ["a", "b"], [3], ["a" * 257]])
def test_invalid_prompts_fail_before_model_load(monkeypatch, value):
    """Reject malformed labels as HTTP 400 without loading a model."""
    backend = backends.Sam3TrackerBackend()
    monkeypatch.setattr(backend, "_load", lambda: pytest.fail("unexpected model load"))
    with TestClient(create_app(backend)) as client:
        response = client.post(
            "/api/function_invocations",
            headers={"x-nuclio-function-name": "pth-facebookresearch-sam3"},
            json={"text_prompts": value},
        )
    assert response.status_code == 400


def test_text_only_and_box_prompts_reach_concepts_without_tracker_inference(runtime):
    """Support full-image discovery and explicit box exemplars without point inference."""
    backend, events = runtime
    backend.invoke({"text_prompts": ["leaf"], "obj_bbox": [[3, 2], [1, 0]]})
    prompt = next(event[1] for event in events if event[0] == "processor")
    assert prompt["input_boxes"] == [[[1.0, 0.0, 3.0, 2.0]]]
    assert not any(event[:2] == ("tracker", "call") for event in events)
    events.clear()
    backend.invoke({"text_prompts": ["leaf"]})
    prompt = next(event[1] for event in events if event[0] == "processor")
    assert "input_boxes" not in prompt


def test_empty_clicked_example_does_not_expand_to_whole_image(runtime, monkeypatch):
    """Keep a failed example from silently triggering text-only discovery."""
    backend, events = runtime
    monkeypatch.setattr(
        backend._processor, "post_process_masks", lambda *_: [np.zeros((1, 3, 4))]
    )
    assert backend.invoke({"text_prompts": ["leaf"], "pos_points": [[1, 1]]}) == {"shapes": []}
    assert not any(event[:2] == ("concept", "call") for event in events)


def test_lazy_concept_loader_retries_after_processor_failure(runtime, monkeypatch):
    """Publish both concept objects together and recover from failed initialization."""
    import sys

    backend, events = runtime
    backend._concept_model = None
    backend._concept_processor = None
    attempts = []

    def processor_factory(directory):
        """Fail one initialization before returning a ready processor."""
        attempts.append(directory)
        if len(attempts) == 1:
            raise ValueError("processor unavailable")
        return Processor(events)

    def model_factory(directory, *, use_kernels):
        """Return a CPU model and require the load to skip Hub kernel downloads."""
        assert use_kernels is False
        model = Model("concept", events)
        model.device = "cpu"
        model.eval = lambda: model
        return model

    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(
            Sam3Model=SimpleNamespace(from_pretrained=model_factory),
            Sam3Processor=SimpleNamespace(from_pretrained=processor_factory),
        ),
    )
    with pytest.raises(ValueError, match="processor unavailable"):
        backend.invoke({"text_prompts": ["leaf"]})
    assert backend._concept_model is None
    assert backend._concept_processor is None
    assert len(backend.invoke({"text_prompts": ["leaf"]})["shapes"]) == 2
    assert attempts == [backend.model_dir, backend.model_dir]


def test_tracker_load_skips_hub_kernel_downloads(monkeypatch):
    """Load the mirrored tracker without fetching kernel code from the Hub."""
    import sys

    loads = []

    def from_pretrained(directory, **kwargs):
        """Record each model load and return a model with the placement API."""
        loads.append((directory, kwargs))
        return SimpleNamespace(to=lambda device: None, eval=lambda: None)

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(device=lambda name: name))
    monkeypatch.setitem(
        sys.modules,
        "transformers",
        SimpleNamespace(
            Sam3TrackerModel=SimpleNamespace(from_pretrained=from_pretrained),
            Sam3TrackerProcessor=SimpleNamespace(from_pretrained=lambda directory: object()),
        ),
    )
    backend = backends.Sam3TrackerBackend()
    backend.preload()
    assert loads == [(backend.model_dir, {"use_kernels": False})]


def test_concurrent_requests_keep_model_placement_serial(runtime, monkeypatch):
    """Hold the inference lock while a second annotator waits for the active model."""
    from concurrent.futures import ThreadPoolExecutor
    import threading

    backend, _ = runtime
    entered = threading.Event()
    second_decoded = threading.Event()
    release = threading.Event()
    calls = []

    def decode(payload):
        """Signal that the second request has reached the shared inference lock."""
        if payload["image"] == "second":
            second_decoded.set()
        return payload["image"]

    def concepts(image, prompt, box):
        """Keep the first inference active until the second request is waiting."""
        calls.append((image, "start"))
        if image == "first":
            entered.set()
            assert release.wait(5)
        calls.append((image, "end"))
        return {"shapes": []}

    monkeypatch.setattr(backends, "_decode_image", decode)
    monkeypatch.setattr(backend, "_predict_concepts", concepts)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(backend.invoke, {"image": "first", "text_prompts": ["leaf"]})
        assert entered.wait(5)
        second = executor.submit(backend.invoke, {"image": "second", "text_prompts": ["leaf"]})
        try:
            assert second_decoded.wait(5)
            assert calls == [("first", "start")]
        finally:
            release.set()
        first.result(timeout=5)
        second.result(timeout=5)
    assert calls == [
        ("first", "start"),
        ("first", "end"),
        ("second", "start"),
        ("second", "end"),
    ]

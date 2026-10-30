"""Resume approved recovery COGs through the normal publication and catalog owners."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
import math
import os
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from botocore.exceptions import BotoCoreError, ClientError

from common.json_helpers import load_json_object, write_json_object_atomically
from ingestion.direct_odm_batch_context import ExecutionContext
from ingestion.direct_odm_batch_registration import register_publication as _register
from ingestion.review_action_s3_transport import review_action_s3_client as _s3_client
from storage.s3_uri import parse_s3_uri
from storage.verified_s3_promotion import PromotionPending
from storage.verified_s3_promotion import promote_verified_object as _promote

_KIND = "verified_odm_recovery_publications"


@dataclass
class _Transition:
    entry: dict[str, Any]
    execution: dict[str, Any]
    plan: Mapping[str, Any]
    product: Mapping[str, Any]
    context: ExecutionContext

    @property
    def dataset_id(self) -> str:
        return str(self.entry["dataset_id"])

    def result(self) -> dict[str, str]:
        return {
            "dataset_id": str(self.product["dataset_id"]),
            "state": str(self.execution["state"]),
        }


def advance_recovery_publications(context: ExecutionContext) -> list[dict[str, str]]:
    """Advance explicitly approved recovery journals during the serialized batch tick.

    Args:
        context: Existing batch submission, report and catalog settings.

    Returns:
        Per-product durable states. Disabled submission reads and changes no journals.
    """
    if not context.submit:
        return []
    results = []
    for path in sorted((context.report_directory / "recovery-publications").glob("*.json")):
        try:
            manifest = load_json_object(path)
        except (OSError, ValueError) as error:
            results.append(
                {"manifest": path.name, "state": "failed", "reason": type(error).__name__}
            )
            continue
        if manifest.get("kind") != _KIND or not str(manifest.get("approved_by") or "").strip():
            continue
        if manifest.get("schema_version") != 1:
            results.append(
                {
                    "manifest": path.name,
                    "state": "failed",
                    "reason": "Unsupported recovery journal version",
                }
            )
            continue
        products = manifest.get("products")
        executions = manifest.get("executions", {})
        if not isinstance(products, list) or not isinstance(executions, dict):
            results.append(
                {
                    "manifest": path.name,
                    "state": "failed",
                    "reason": "Invalid recovery journal shape",
                }
            )
            continue
        seen = set()
        for item in products:
            dataset_id = item.get("dataset_id") if isinstance(item, dict) else None
            if not isinstance(dataset_id, str) or not dataset_id.strip() or dataset_id in seen:
                results.append(
                    {
                        "manifest": path.name,
                        "state": "failed",
                        "reason": "Invalid or duplicate recovery product ID",
                    }
                )
                continue
            seen.add(dataset_id)
            execution = manifest.setdefault("executions", {}).setdefault(
                dataset_id, {"state": "queued", "report_paths": {}}
            )

            if not isinstance(execution, dict) or not isinstance(execution.get("state"), str):
                results.append(
                    {
                        "dataset_id": dataset_id,
                        "state": "failed",
                        "reason": "Invalid recovery checkpoint",
                    }
                )
                continue

            retry_after = execution.get("retry_after", 0)
            attempts = execution.get("attempts", 0)
            if (
                type(retry_after) not in (int, float)
                or not math.isfinite(retry_after)
                or type(attempts) is not int
                or not 0 <= attempts <= 5
            ):
                results.append(
                    {
                        "dataset_id": dataset_id,
                        "state": "failed",
                        "reason": "Invalid recovery retry checkpoint",
                    }
                )
                continue

            def save():
                write_json_object_atomically(path, manifest)

            if (
                execution["state"] in {"completed", "failed"}
                or execution.get("retry_after", 0) > time.time()
            ):
                results.append({"dataset_id": dataset_id, "state": execution["state"]})
                continue
            try:
                plan = _plan(path, item, execution)
                product = plan["orthomosaic_products"][0]
                entry = {
                    "dataset_id": product["source_set_id"],
                    "asset_class": "drone_multispectral"
                    if product["modality"] == "multispectral_orthomosaic"
                    else "drone_rgb_image",
                    "set_prefix": str(product["ihv_storage_prefix"]).replace(
                        "IHV/PUBLISHED/", "IHV/SORTED/", 1
                    ),
                }
                transition = _Transition(entry, execution, plan, product, context)
                execution["report_paths"]["plan"] = str(path.parent / item["plan_path"])
                if execution.get("phase") not in {"promoted", "registered"}:
                    client = _s3_client(None)
                    bucket, cog_key = parse_s3_uri(str(product["storage_uri"]))
                    prefix = str(product["ihv_storage_prefix"]).rstrip("/")
                    for name, target in [
                        (
                            "stats",
                            f"s3://{bucket}/{prefix}/derivatives/odm/odm_report/stats.json",
                        ),
                        ("cog", f"s3://{bucket}/{cog_key}"),
                    ]:
                        _promote(
                            client,
                            item["sources"][name],
                            target,
                            execution.setdefault("promotions", {}).setdefault(name, {}),
                            save,
                        )
                    execution.update(phase="promoted", state="awaiting_public_cog")
                    save()
                if execution.get("phase") != "registered":
                    _register(transition)
                    if execution["state"] == "failed":
                        save()
                        results.append(transition.result())
                        continue
                    if execution["state"] != "completed":
                        raise TimeoutError("Public COG verification is pending")
                    execution.update(phase="registered", state="awaiting_map")
                    save()
                execution["map_readback"] = _map_readback(product, context.titiler_url)
                execution["state"] = "completed"
                execution.pop("reason", None)
                execution.pop("retry_after", None)
            except PromotionPending as error:
                execution["reason"] = str(error)[:300]
            except (ValueError, KeyError, TypeError, AttributeError, FileExistsError) as error:
                execution.update(state="failed", reason=str(error)[:300])
            except ClientError as error:
                code = str(error.response.get("Error", {}).get("Code"))
                if code in {
                    "429",
                    "500",
                    "502",
                    "503",
                    "504",
                    "SlowDown",
                    "RequestTimeout",
                    "InternalError",
                    "ServiceUnavailable",
                }:
                    _retry(execution, error)
                else:
                    execution.update(state="failed", reason=f"S3 publication failed: {code}")
            except (BotoCoreError, OSError, RuntimeError) as error:
                _retry(execution, error)
            save()
            results.append({"dataset_id": dataset_id, "state": execution["state"]})
    return results


def _plan(path: Path, item: Mapping[str, Any], execution: dict[str, Any]) -> dict[str, Any]:
    """Bind each checkpoint to its approved immutable plan and native qualification."""
    qualification = item["qualification"]
    if (
        any(
            qualification.get(key) is not True
            for key in ("native_bytes_bound", "geometry_passed", "coverage_passed")
        )
        or qualification.get("status") != "passed"
    ):
        raise ValueError("Recovery requires verified native bytes, geometry and coverage")
    plan_path = (path.parent / str(item["plan_path"])).resolve()
    if not plan_path.is_relative_to(path.parent.resolve()):
        raise ValueError("Recovery plan must remain inside its journal directory")
    raw = plan_path.read_bytes()
    if sha256(raw).hexdigest() != item["plan_sha256"]:
        raise ValueError("Recovery plan digest changed")
    plan = json.loads(raw)
    products = plan["orthomosaic_products"]
    if (
        len(products) != 1
        or products[0]["dataset_id"] != item["dataset_id"]
        or not products[0].get("derived_from")
    ):
        raise ValueError("Recovery plan must name one area product with source lineage")
    binding = sha256(json.dumps(dict(item), sort_keys=True).encode()).hexdigest()
    if execution.get("input_sha256", binding) != binding:
        raise ValueError("Recovery admission changed after execution started")
    execution["input_sha256"] = binding
    return plan


def _retry(execution: dict[str, Any], error: Exception) -> None:
    """Retain publication progress and bound retries without delaying the scheduler."""
    attempt = int(execution.get("attempts", 0)) + 1
    execution.update(attempts=attempt, reason=f"{type(error).__name__}: {str(error)[:250]}")
    if attempt >= 5:
        execution["state"] = "failed"
    else:
        execution["retry_after"] = time.time() + min(30 * 2**attempt, 300)


def published_map_readback(product: Mapping[str, Any], titiler_url: str) -> dict[str, Any]:
    """Require the registered STAC identity and an actual nonempty NDVI or RGB tile."""
    origin = os.environ.get(
        "MAP_STAC_API_URL", "http://map-stac-api.ihv-cenic.svc:8080"
    ).rstrip("/")
    request = Request(
        origin + "/search",
        data=json.dumps({"ids": [product["dataset_id"]], "limit": 2}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        catalog = json.loads(response.read(4 * 1024 * 1024))
    features = catalog.get("features", [])
    if (
        len(features) != 1
        or features[0]["id"] != product["dataset_id"]
        or not any(
            asset.get("href") == product["public_asset_uri"]
            for asset in features[0].get("assets", {}).values()
        )
    ):
        raise RuntimeError("Published area is not visible in STAC")
    west, south, east, north = features[0]["bbox"][:4]
    longitude, latitude = (west + east) / 2, (south + north) / 2
    sample = product.get("map_sample_point")
    if sample is not None:
        if (
            not isinstance(sample, list)
            or len(sample) != 2
            or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in sample)
            or not west <= sample[0] <= east
            or not south <= sample[1] <= north
        ):
            raise ValueError("Published map sample point is invalid")
        longitude, latitude = sample
    zoom = 17
    x = int((longitude + 180) / 360 * 2**zoom)
    y = int((1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) / 2 * 2**zoom)
    query = {"url": str(product["public_asset_uri"])}
    if product["modality"] == "multispectral_orthomosaic":
        query.update(expression="(b3-b1)/(b3+b1)", rescale="-1,1", colormap_name="rdylgn")
    tile_path = f"/cog/tiles/WebMercatorQuad/{zoom}/{x}/{y}.png"
    tile = titiler_url.rstrip("/") + tile_path + "?" + urlencode(query)
    with urlopen(tile, timeout=60) as response:
        body = response.read(4 * 1024 * 1024)
    from PIL import Image

    with Image.open(BytesIO(body)) as image:
        if image.convert("RGBA").getchannel("A").getextrema()[1] == 0:
            raise RuntimeError("Published map tile has no visible pixels")
    return {
        "status": "passed",
        "dataset_id": product["dataset_id"],
        "tile_url": tile,
        "png_sha256": sha256(body).hexdigest(),
    }


# Keep the existing internal patch seam used by the recovery journal owner.
_map_readback = published_map_readback

"""Read and qualify immutable native M3M sources in bounded resumable batches."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time
from typing import Any

from common.json_helpers import write_json_object_atomically
from ingestion.survey_source_qualification import native_objects, qualify_survey_source

_TAGS = (
    "ExifImageWidth",
    "ExifImageHeight",
    "Model",
    "ImageWidth",
    "ImageHeight",
    "GimbalPitchDegree",
    "GPSLatitude",
    "GPSLongitude",
    "GPSLatitudeRef",
    "GPSLongitudeRef",
    "CaptureUuid",
    "BandName",
    "DateTimeOriginal",
    "RelativeAltitude",
    "SerialNumber",
    "ImageSource",
)


def source_inventory(client: Any, prefix: str, *, bucket: str) -> dict[str, Any]:
    """List one physical capture without entering derivative directories."""
    prefix = prefix.rstrip("/") + "/"
    name = prefix.rstrip("/").split("/")[-1]
    if (
        not prefix.startswith(("IHV/SORTED/", "IHV_UPLOAD/_unsorted/M3M/"))
        or not re.fullmatch(r"DJI_\d{12}_\d{3,6}", name)
        or ".." in prefix.split("/")
    ):
        raise ValueError("A physical DJI capture prefix is required")
    objects: list[dict[str, Any]] = []
    token: str | None = None
    for _ in range(30):
        args = dict(Bucket=bucket, Prefix=prefix, Delimiter="/", MaxKeys=1000)
        if token:
            args["ContinuationToken"] = token
        page = client.list_objects_v2(**args)
        objects.extend(
            dict(key=o["Key"], size=o["Size"], etag=o["ETag"])
            for o in page.get("Contents", [])
            if o["Size"]
        )
        if not page.get("IsTruncated"):
            break
        token = page["NextContinuationToken"]
    else:
        raise ValueError("Physical source inventory exceeds the page bound")
    objects.sort(key=lambda o: o["key"])
    digest = sha256(
        json.dumps(objects, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return dict(
        capture=name, prefix=prefix, objects=objects, inventory_sha256=digest, bucket=bucket
    )


def _read_object(client: Any, bucket: str, obj: Mapping[str, Any], *, header: bool) -> bytes:
    """Require complete conditional S3 bytes and exact range framing."""
    count = min(int(obj["size"]), 65536) if header else int(obj["size"])
    if count <= 0 or not header and count > 8 * 1024**2:
        raise ValueError("Native object read exceeds its bound")
    args = dict(Bucket=bucket, Key=obj["key"], IfMatch=obj["etag"])
    if header:
        args["Range"] = f"bytes=0-{count - 1}"
    response = client.get_object(**args)
    with response["Body"] as stream:
        raw = stream.read(count + 1)
    status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
    if (
        len(raw) != count
        or response.get("ETag") != obj["etag"]
        or status != (206 if header else 200)
        or header
        and response.get("ContentRange") != f"bytes 0-{count - 1}/{obj['size']}"
    ):
        raise ValueError("Native object range or identity differs")
    return raw


def _bind_multipart_layouts(
    client: Any,
    report: dict[str, Any],
    bucket: str,
    *,
    budget_seconds: float = 120,
    max_parts: int = 1200,
    save: Any = None,
) -> None:
    """Resume per-object conditional part metadata and checkpoint completed requests."""
    if report.get("multipart_layout_version") != 2:
        for obj in report["source_objects"]:
            obj.pop("etag_part_size", None)
        report.update(multipart_layout_version=2, multipart_layout_evidence=[])
    evidence = report["multipart_layout_evidence"]
    pending = [
        obj
        for obj in report["source_objects"]
        if re.fullmatch(r'"[0-9a-f]{32}-([1-9][0-9]{0,4})"', str(obj["etag"]))
        and "etag_part_size" not in obj
    ]
    deadline = time.monotonic() + budget_seconds
    report["status"] = "pending_layout" if pending else "qualified"

    def fetch(obj: Mapping[str, Any]) -> tuple[int, Mapping[str, Any]]:
        parts = int(str(obj["etag"]).strip('"').split("-")[-1])
        if parts > 2:
            raise ValueError("Native multipart layouts above two parts require review")
        head = client.head_object(
            Bucket=bucket, Key=obj["key"], IfMatch=obj["etag"], PartNumber=1
        )
        size = head.get("ContentLength")
        if (
            head.get("ResponseMetadata", {}).get("HTTPStatusCode") != 200
            or head.get("PartsCount") != parts
            or type(size) is not int
            or not 0 < size <= 5 * 1024**3
            or (parts > 1 and size < 5 * 1024**2)
            or (obj["size"] + size - 1) // size != parts
            or not re.fullmatch(r'"[0-9a-f]{32}"', str(head.get("ETag") or ""))
        ):
            raise ValueError("Native multipart layout cannot be verified")
        return size, head

    for start in range(0, min(len(pending), max_parts), 12):
        if time.monotonic() >= deadline:
            break
        batch = pending[start : min(start + 12, max_parts)]
        with ThreadPoolExecutor(max_workers=12) as pool:
            values = list(pool.map(fetch, batch))
        for obj, (size, head) in zip(batch, values):
            obj["etag_part_size"] = size
            evidence.append(
                dict(
                    key=obj["key"],
                    etag=obj["etag"],
                    first_part_etag=head["ETag"],
                    part_size=size,
                    parts=int(str(obj["etag"]).strip('"').split("-")[-1]),
                    object_size=obj["size"],
                    proof="conditional_object_part_metadata_then_full_byte_digest",
                )
            )
        if save:
            save()
    if all("etag_part_size" in obj for obj in pending):
        report["status"] = "qualified"


def _checkpoint_path(root: Path, inventory: Mapping[str, Any]) -> Path:
    """Isolate source checkpoints by bucket, prefix and inventory identity."""
    binding = [inventory["bucket"], inventory["prefix"], inventory["inventory_sha256"]]
    digest = sha256(json.dumps(binding, separators=(",", ":")).encode()).hexdigest()
    return root / (digest + ".json")


def persist_qualified_survey_source(
    inventory: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], mrk: bytes, root: Path
) -> dict[str, Any]:
    """Revalidate retained native evidence before importing a historical checkpoint."""
    report = qualify_survey_source(inventory, rows, mrk)
    root.mkdir(parents=True, exist_ok=True)
    write_json_object_atomically(_checkpoint_path(root, inventory), report)
    return report


def advance_survey_source_review(
    client: Any,
    inventory: Mapping[str, Any],
    root: Path,
    *,
    budget_seconds: float = 120,
    max_headers: int = 1200,
) -> dict[str, Any]:
    """Resume native header batches and retain a qualified or held immutable report."""
    if (
        not math.isfinite(budget_seconds)
        or not 0 < budget_seconds <= 120
        or type(max_headers) is not int
        or not 0 < max_headers <= 1200
    ):
        raise ValueError("Native source review budgets are invalid")
    digest = str(inventory["inventory_sha256"])
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Native source digest is required")
    root.mkdir(parents=True, exist_ok=True)
    path = _checkpoint_path(root, inventory)
    state: dict[str, Any] = (
        json.loads(path.read_text())
        if path.exists()
        else dict(status="pending", rows=[], inventory_sha256=digest)
    )
    if state["inventory_sha256"] != digest:
        raise ValueError("Native source checkpoint differs")
    if state["status"] in {"qualified", "pending_layout"}:
        _bind_multipart_layouts(
            client,
            state,
            str(inventory["bucket"]),
            budget_seconds=budget_seconds,
            max_parts=max_headers,
            save=lambda: write_json_object_atomically(path, state),
        )
        write_json_object_atomically(path, state)
        return state
    if state["status"] == "held":
        return state
    native = native_objects(inventory)
    done = {r["key"] for r in state["rows"]}
    remaining = [o for o in native if o["key"] not in done][:max_headers]
    deadline = time.monotonic() + budget_seconds
    for start in range(0, len(remaining), 12):
        if time.monotonic() >= deadline:
            break
        group = remaining[start : start + 12]
        with TemporaryDirectory(dir=root) as directory:

            def fetch(obj: Mapping[str, Any]) -> tuple[Path, str, int]:
                raw = _read_object(client, str(inventory["bucket"]), obj, header=True)
                file = Path(directory) / Path(obj["key"]).name
                file.write_bytes(raw)
                return file, sha256(raw).hexdigest(), len(raw)

            with ThreadPoolExecutor(max_workers=12) as pool:
                files = list(pool.map(fetch, group))
            command = [
                "exiftool",
                "-q",
                "-j",
                "-n",
                "-G1",
                *("-" + t for t in _TAGS),
                *(str(f[0]) for f in files),
            ]
            parsed = subprocess.run(
                command, capture_output=True, text=True, timeout=30, check=True
            )
            if parsed.stderr:
                raise ValueError("Native header parser reported a warning")
            values = json.loads(parsed.stdout)
            if len(values) != len(group):
                raise ValueError("Native header parser count differs")
            for obj, (file, header_sha, size), tags in zip(group, files, values):
                if tags.get("SourceFile") != str(file) or any(
                    k.split(":")[-1].lower() in {"error", "warning"} for k in tags
                ):
                    raise ValueError("Native header parser identity or quality differs")
                values_by_name = {
                    t: next(
                        (v for k, v in tags.items() if k.split(":")[-1].lower() == t.lower()),
                        None,
                    )
                    for t in _TAGS
                }
                for dimension in ("Width", "Height"):
                    values_by_name["Image" + dimension] = (
                        values_by_name["Image" + dimension]
                        or values_by_name["ExifImage" + dimension]
                    )
                state["rows"].append(
                    {
                        **obj,
                        "header_sha256": header_sha,
                        "header_bytes": size,
                        "tags": values_by_name,
                    }
                )
        write_json_object_atomically(path, state)
    if len(state["rows"]) == len(native):
        try:
            sidecars = [
                o for o in inventory["objects"] if str(o["key"]).lower().endswith(".mrk")
            ]
            if len(sidecars) != 1:
                raise ValueError("One native MRK is required")
            mrk = _read_object(client, str(inventory["bucket"]), sidecars[0], header=False)
            state = qualify_survey_source(inventory, state["rows"], mrk)
            _bind_multipart_layouts(
                client,
                state,
                str(inventory["bucket"]),
                budget_seconds=max(0.01, deadline - time.monotonic()),
                max_parts=max_headers,
                save=lambda: write_json_object_atomically(path, state),
            )
        except ValueError as exc:
            state.update(status="held", reason=str(exc))
        write_json_object_atomically(path, state)
    return state


__all__ = [
    "source_inventory",
    "advance_survey_source_review",
    "persist_qualified_survey_source",
]

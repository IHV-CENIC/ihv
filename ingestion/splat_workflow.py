"""Build worker requests without treating plans as completed 3DGS products."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ingestion.splat_capture_planning import content_id
from ingestion.splat_i360_continuity import build_i360_continuity

BACKENDS = {
    "splatfacto": {
        "source": "https://docs.nerf.studio/nerfology/methods/splat.html",
        "reconstruction": "colmap",
        "execution": "unqualified",
    },
    "odm_opensplat": {
        "source": "https://github.com/WebODM/OpenSplat",
        "reconstruction": "odm_opensfm_perspective",
        "execution": "unqualified",
    },
    "infinisplat_v3": {
        "source": "https://github.com/zju3dv/InfiniSplat/tree/main/InfiniSplat_v3",
        "reconstruction": "feed_forward_rgb_or_calibrated_pose",
        "execution": "unqualified",
    },
}


def build_splat_reconstruction_requests(
    plan: Mapping[str, Any], *, backend: str = "splatfacto"
) -> dict[str, Any]:
    """Plan per-source baselines and joint same-day experiments.

    Worker activation, image digests and backend-specific resource qualification remain open.
    Every request retains source object identities, camera groups and expected artifacts.
    """
    if backend not in BACKENDS:
        raise ValueError("Unknown splat backend: " + backend)
    paired = {v for c in plan["candidates"] for v in c["source_versions"]}
    sources = {s["source_version"]: s for s in plan["sources"]}
    groups = [
        ("baseline", [s], None)
        for s in sorted(
            sources.values(),
            key=lambda s: (s["source_version"] not in paired, s["source_version"]),
        )
    ]
    groups += [
        ("joint", [sources[v] for v in c["source_versions"]], c["candidate_id"])
        for c in plan["candidates"]
    ]
    requests = []
    for mode, members, candidate_id in groups:
        nominated_versions = sorted(s["source_version"] for s in members)
        eligible = [s for s in members if not s["holds"]]
        if mode == "joint" and {s["kind"] for s in eligible} == {"drone", "i360"}:
            members = eligible
        versions = sorted(s["source_version"] for s in members)
        request_id = "splat-" + content_id([1, backend, mode, candidate_id, versions])[:24]
        holds = sorted({h for s in members for h in s["holds"]})
        if backend == "odm_opensplat" and any(s["kind"] == "i360" for s in members):
            holds.append("perspective_opensfm_conversion_unqualified")
        requests.append(
            {
                "request_id": request_id,
                "mode": mode,
                "candidate_id": candidate_id,
                "source_versions": versions,
                "excluded_source_versions": sorted(set(nominated_versions) - set(versions)),
                "backend": backend,
                "status": "blocked" if holds else "awaiting_worker_qualification",
                "holds": holds,
                "priority": "same_day_pair"
                if any(v in paired for v in versions)
                else "unpaired_baseline",
                "inputs": members,
                "steps": [
                    "verify_source_objects",
                    "reuse_verified_i360_panorama_or_stitch"
                    if any(s["kind"] == "i360" for s in members)
                    else "stage_drone_videos",
                    "sample_frames_and_mask_dynamic_regions",
                    "preserve_clip_breaks_and_propose_gps_continuations",
                    "reproject_equirectangular_to_perspective",
                    BACKENDS[backend]["reconstruction"],
                    "verify_camera_registration_by_source",
                    "infer_gaussians" if backend == "infinisplat_v3" else "train_gaussians",
                    "export_and_verify_artifacts",
                ],
                "frame_policy": {
                    "sample_fps": 2,
                    "max_frames_per_video": 500,
                    "evaluation_split": "physical_capture_position_before_reprojection",
                },
                "camera_policy": "distinct_intrinsics_per_physical_camera_and_projection",
                "expected_artifacts": [
                    "gaussians.ply",
                    "cameras.json",
                    "metrics.json",
                    "provenance.json",
                ],
                "output_relative_prefix": f"splat/{request_id}/",
                "publication_status": "withheld",
            }
        )
    return {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "backend": backend,
        "backend_contract": dict(BACKENDS[backend]),
        "requests": requests,
        "summary": {"request_count": len(requests), "submitted_count": 0},
    }


def build_splat_combination_requests(
    plan: Mapping[str, Any], reconstruction: Mapping[str, Any]
) -> dict[str, Any]:
    """Plan alignment and composition while preserving independent source splats.

    No alignment adapter is qualified yet. Never label a proposed combination ready or merged.
    """
    if reconstruction["plan_id"] != plan["plan_id"]:
        raise ValueError("Splat reconstruction plan identity differs")
    baselines = {
        r["source_versions"][0]: r["request_id"]
        for r in reconstruction["requests"]
        if r["mode"] == "baseline"
    }
    joints = {r["candidate_id"]: r for r in reconstruction["requests"] if r["mode"] == "joint"}
    sources = {s["source_version"]: s for s in plan["sources"]}
    requests = []
    for candidate in plan["candidates"]:
        joint = joints[candidate["candidate_id"]]
        members = joint["source_versions"]
        requests.append(
            {
                **candidate,
                "nominated_source_versions": candidate["source_versions"],
                "source_versions": members,
                "excluded_source_versions": joint["excluded_source_versions"],
                "i360_continuity": build_i360_continuity(
                    [clip for version in members for clip in sources[version]["i360_clips"]]
                ),
                "request_id": "splat-combine-"
                + content_id([reconstruction["backend"], candidate["candidate_id"]])[:24],
                "baseline_request_ids": [baselines[v] for v in members],
                "status": "awaiting_verified_source_splats_and_alignment",
                "steps": [
                    "verify_source_splat_hashes",
                    "estimate_similarity_transform",
                    "validate_shared_static_geometry",
                    "review_overlap_and_color",
                    "transform_gaussians_and_spherical_harmonics",
                    "trim_duplicate_overlap",
                    "export_and_verify_combined_splat",
                ],
                "required_evidence": [
                    "source_splat_sha256_and_request_ids",
                    "alignment_transform",
                    "independent_alignment_residuals",
                    "aerial_transition_ground_renders",
                    "scale_and_overlap_review",
                    "combined_artifact_readback",
                ],
                "preserve_source_splats": True,
                "publication_status": "withheld",
            }
        )
    return {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "requests": requests,
        "summary": {"combination_count": len(requests), "merged_count": 0},
    }


__all__ = ["build_splat_reconstruction_requests", "build_splat_combination_requests"]

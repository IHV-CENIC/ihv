"""Build worker requests without treating plans as completed 3DGS products."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from ingestion.workflows.splat_capture_planning import content_id
from ingestion.workflows.splat_i360_continuity import build_i360_continuity
from ingestion.workflows.splat_drone_grouping import (
    drone_trial_groups,
    resolve_drone_grouping_policy,
)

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


def _execution_qualification() -> dict[str, Any]:
    """Require evidence for each process before activating or accepting a worker.

    This planning contract does not claim that an execution adapter enforces the gate yet.
    Reuse prior measured evidence only while its build, command, resources and data scale fit.
    """
    return {
        "status": "required_before_worker_activation",
        "scope": "every_actual_worker_phase_including_nested_tools",
        "before_allocation": [
            "exact_image_binary_build_and_supported_backends",
            "effective_command_and_all_thread_pools",
            "measured_scaling_profile_applicable_to_input_size",
            "cpu_gpu_memory_and_local_scratch_requests",
            "phase_deadlines_and_durable_checkpoint_handoff",
        ],
        "before_completion": [
            "cpu_gpu_memory_io_and_throughput_by_phase",
            "loaded_backend_and_effective_parallelism",
            "unchanged_source_and_quality_acceptance",
        ],
        "requalify_on": ["build", "command", "resources", "data_scale"],
    }


def build_splat_reconstruction_requests(
    plan: Mapping[str, Any],
    *,
    backend: str = "splatfacto",
    max_frames_per_video: int | None = None,
    drone_groupings: Sequence[Mapping[str, Any]] = (),
    drone_grouping_policy: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Plan flight and ground-capture baselines plus joint same-day experiments.

    Worker activation, image digests and backend-specific resource qualification remain open.
    Every request retains source object identities, camera groups and expected artifacts.
    """
    if backend not in BACKENDS:
        raise ValueError("Unknown splat backend: " + backend)
    if max_frames_per_video is not None and (
        type(max_frames_per_video) is not int or max_frames_per_video <= 0
    ):
        raise ValueError("max_frames_per_video must be a positive integer or None")
    frame_policy = {
        "sample_fps": 2,
        "max_frames_per_video": max_frames_per_video,
        "evaluation_split": "physical_capture_position_before_reprojection",
    }
    paired = {v for c in plan["candidates"] for v in c["source_versions"]}
    sources = {s["source_version"]: s for s in plan["sources"]}
    review_holds: dict[str, set[str]] = {}
    for review in drone_groupings:
        for version in review.get("source_versions", []):
            review_holds.setdefault(version, set()).update(review.get("holds", []))
    policy = resolve_drone_grouping_policy(drone_grouping_policy)
    groups: list[
        tuple[str, list[dict[str, Any]], str | None, list[str], list[dict[str, Any]]]
    ] = []
    grouping_reviews: list[dict[str, Any]] = []
    for candidate in plan["candidates"]:
        nominated = candidate["source_versions"]
        eligible = [
            sources[v]
            for v in nominated
            if not sources[v]["holds"] and not review_holds.get(v)
        ]
        # Retain the blocked nomination if neither modality has an eligible source.
        members = (
            eligible
            if {s["kind"] for s in eligible} == {"drone", "i360"}
            else [sources[v] for v in nominated]
        )
        drones = [s for s in members if s["kind"] == "drone"]
        ground = [s for s in members if s["kind"] == "i360"]
        relevant = [
            e for e in drone_groupings if set(e.get("source_versions", [])) & set(nominated)
        ]
        trials, reviews = drone_trial_groups(drones, relevant, policy)
        grouping_reviews.extend(
            {"candidate_id": candidate["candidate_id"], **r} for r in reviews
        )
        for trial in trials:
            evidence = [
                r
                for r in reviews
                if r["status"].startswith("combine_") and r["source_versions"] == trial
            ]
            order = (
                evidence[0]["evidence"]["source_versions"]
                if evidence and evidence[0]["evidence"].get("mode") == "recording_continuation"
                else trial
            )
            groups.append(
                (
                    "joint",
                    [sources[v] for v in order] + ground,
                    candidate["candidate_id"],
                    nominated,
                    evidence,
                )
            )
    # A baseline represents a flight or assembled ground capture, rather than a file split.
    baseline_groups = {}
    for _, members, _, _, evidence in groups:
        for kind in ("drone", "i360"):
            cohort = [source for source in members if source["kind"] == kind]
            cohort_versions = tuple(sorted(source["source_version"] for source in cohort))
            baseline_groups[cohort_versions] = (
                "baseline",
                cohort,
                None,
                list(cohort_versions),
                evidence if kind == "drone" else [],
            )
    covered = {v for versions in baseline_groups for v in versions}
    for version in sorted(set(sources) - covered):
        baseline_groups[(version,)] = ("baseline", [sources[version]], None, [version], [])
    groups = (
        sorted(
            baseline_groups.values(),
            key=lambda group: (
                not any(s["source_version"] in paired for s in group[1]),
                sorted(s["source_version"] for s in group[1]),
            ),
        )
        + groups
    )
    requests = []
    for mode, members, candidate_id, nominated_versions, grouping_evidence in groups:
        versions = sorted(s["source_version"] for s in members)
        holds = sorted(
            {
                h
                for source in members
                for h in [*source["holds"], *review_holds.get(source["source_version"], set())]
            }
        )
        request_id = (
            "splat-"
            + content_id(
                [
                    4,
                    backend,
                    mode,
                    candidate_id,
                    versions,
                    grouping_evidence,
                    policy,
                    holds,
                    frame_policy,
                ]
            )[:24]
        )
        if any(s["kind"] == "drone" and len(s["objects"]) > 1 for s in members):
            holds.append("drone_video_variant_review_required")
        if backend == "odm_opensplat" and any(s["kind"] == "i360" for s in members):
            holds.append("perspective_opensfm_conversion_unqualified")
        requests.append(
            {
                "request_id": request_id,
                "mode": mode,
                "candidate_id": candidate_id,
                "source_versions": versions,
                "excluded_source_versions": sorted(set(nominated_versions) - set(versions)),
                "drone_grouping_evidence": grouping_evidence,
                "source_frame_selections": {
                    v: selection
                    for evidence in grouping_evidence
                    for v, selection in evidence["evidence"]
                    .get("frame_selections", {})
                    .items()
                },
                "drone_recording_order": [
                    s["source_version"] for s in members if s["kind"] == "drone"
                ],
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
                "frame_policy": dict(frame_policy),
                "camera_policy": "distinct_intrinsics_per_physical_camera_and_projection",
                "expected_artifacts": [
                    "gaussians.ply",
                    "cameras.json",
                    "metrics.json",
                    "provenance.json",
                ],
                "output_relative_prefix": f"splat/{request_id}/",
                "execution_qualification": _execution_qualification(),
                "publication_status": "withheld",
            }
        )
    return {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "backend": backend,
        "backend_contract": dict(BACKENDS[backend]),
        "requests": requests,
        "drone_grouping_policy": policy,
        "drone_grouping_reviews": grouping_reviews,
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
        tuple(r["source_versions"]): r["request_id"]
        for r in reconstruction["requests"]
        if r["mode"] == "baseline"
    }
    candidates = {c["candidate_id"]: c for c in plan["candidates"]}
    joints = [r for r in reconstruction["requests"] if r["mode"] == "joint"]
    sources = {s["source_version"]: s for s in plan["sources"]}
    requests = []
    for joint in joints:
        candidate = candidates[joint["candidate_id"]]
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
                + content_id([reconstruction["backend"], joint["request_id"]])[:24],
                "reconstruction_request_id": joint["request_id"],
                "drone_grouping_evidence": joint["drone_grouping_evidence"],
                "baseline_request_ids": [
                    baselines[tuple(sorted(v for v in members if sources[v]["kind"] == kind))]
                    for kind in ("drone", "i360")
                ],
                "holds": joint["holds"],
                "status": "blocked"
                if joint["holds"]
                else "awaiting_verified_source_splats_and_alignment",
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
                "execution_qualification": _execution_qualification(),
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

# Splat image-build configuration

This slice passes validation on the feature branch at `486716fa`. The broader Splat refactor
remains open. Main's image pipeline remains separate.

The public Splat image builder now reads an optional `SPLAT_IMAGE_BUILD_CONFIG_PATH` profile.
Exported environment values take precedence. The profile loads before the checked-in defaults
and shared runtime-image defaults. It can supply the required namespace and registry repo.
Without a profile, missing required inputs retain their existing failures.

Sixteen existing defaults move from the script into `splat/configs/image_build.yaml`. A
baseline comparison confirms that each default value stays the same. Git/S3 context selection,
stage order, derived flags, runtime-image ownership, and Job lifecycle remain in their current
owners. This slice adds no configuration loader or cluster-lifecycle module.

Two tenant profiles cover Git and S3 contexts through the public builder. Both also pass with
exported overrides. The controls inspect captured manifests and require exactly one selected
Job, scoped namespace, image, registry Secret, context destination, and Git settings. A fake
Kubernetes command prevents cluster writes and rejects unexpected calls. An absent profile
fails before submission. The original-source control fails on the unsupported profile input.

The isolated focused suite has 90 passes. The combined feature-branch suite has 124 passes.
Ruff and ShellCheck pass. Both independent review axes accept the frozen patch. Transfer hashes
match. The full gate passes with 5,454 tests and 148 Dagster tests. Eight tests retain their
existing skip conditions. The unchanged gate needs normal access for the existing Nginx check.
The first sandbox failure is retained. Formatting, lint, types, and builds pass. Native builds,
resource parameterization, and the remaining Splat callers remain outside this slice's
completion claim.

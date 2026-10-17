# Splat executor image parameterization

This slice is complete. The broader Splat refactor remains open. Main's running image pipeline
stays at `fc1379fe`.

The pipeline included `KANIKO_IMAGE` in its input hash, but both Splat build templates used a
fixed image. The shared renderer also left an executor placeholder unresolved. The retained
controls reproduce that mismatch before this change.

The canonical Kubernetes runtime-image owner now supplies the existing executor default. Both
Splat build templates receive `KANIKO_IMAGE` through the shared renderer. MCP reads the same
default from its existing shared owner. Its duplicate fallback is removed. The default image
reference, resource guards, context selection, and Job lifecycle remain unchanged.

## Verification

All 119 expanded focused tests pass. Tests cover the default and a custom image in both real
Splat build templates. Six controls run the public Splat, runtime, and MCP builder entrypoints.
They capture each actual rendered Job and stop before cluster apply. Fake AWS commands prevent
archive uploads. Unexpected Kubernetes calls fail. Ruff and ShellCheck also pass.

The source was prepared in an isolated clean checkout at `fc1379fe`. Both frozen review axes
accept the source and the added entrypoint controls. The exact reviewed source transfers onto
the validated upload commit. The fresh aggregate passes formatting, lint, type checks, the
build, 5,449 main tests, and 148 Dagster tests. Eight documented main-suite skips remain. No
native image build or application deployment is part of this slice's evidence.

Earlier aggregate attempts expose two long fixture strings and dependency-pin checks at old
locations. Both issues are corrected. The dependency guard still requires the same executor
version at the canonical owner. The failure logs remain in `evidence/`.

## Standards

The shared runtime-image owner holds the executor default. The existing renderer and public
builder owners retain their responsibilities. Both frozen Standards reviews have no blockers.

## Intent

Both frozen Intent reviews have no blockers. The public entrypoint controls resolve the
caller-propagation follow-up. The transfer and fresh aggregate pass. Keep the broader
parameterization task open.

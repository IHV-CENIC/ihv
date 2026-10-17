# Splat image and Job names

This slice passes review and validation on the feature branch. It follows the tenant-profile
slice at `9f115e1f`. The broader Splat refactor remains open.

The public image builder now reads three image names and three Job prefixes from the existing
profile and default configuration. Exported values still take precedence. Each checked-in name
matches its former script literal. The other sixteen configuration defaults are unchanged.

The builder retains stage order, the run ID, name normalization, and the existing tag. The
final trainer build uses the selected base image. Printed exports, image publication targets,
and archive paths use the selected names. Context, authentication, resources, templates, and
lifecycle stay in their existing owners. No new configuration or rendering module is added.

Enabled stages must have distinct Job names after normalization. A collision returns exit 2
before submission. Disabled stages do not participate in the check. This prevents a profile
from submitting two stages to the same Job.

The original script passes the default control and fails all five configured-name controls.
Before the collision guard, all three collision controls fail while seven naming and disabled
stage controls pass. Strict fake Kubernetes commands capture submissions and reject other
calls. These controls perform no cluster or registry writes.

All 98 isolated checks pass. The final 16 profile and naming controls include long prefixes and
normalized collisions. The combined feature-branch suite has 99 passes. Both independent review
axes accept the final frozen patch. The full gate passes with 5,465 tests and 148 Dagster
tests. Eight tests retain their existing skip conditions. Formatting, lint, types, and builds
pass. Native builds remain outside this slice's completion claim.

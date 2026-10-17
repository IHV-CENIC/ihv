# Native image-build resource configuration

The shared renderer owns resource selection for the COLMAP and trainer templates. The canonical
shell policy supplies sixteen CPU and memory values for eight roles. Existing exported values
and Splat profile values take precedence. Each role keeps equal requests and limits. All
current resource defaults remain unchanged.

This module keeps the existing four-argument render interface. Its implementation replaces 52
resource literals across thirteen containers. Removing the shared policy would restore
duplicated defaults across templates and callers. The policy loads only for templates that
advertise resource variables. A subshell keeps defaults local to each render. The renderer
resolves its own path when sourced, so later directory changes remain safe. The CI path adds no
YAML dependency.

The image pipeline hashes the policy and consumed exported overrides for resource templates. An
override reaches the native builder unchanged. Unused override names do not change tags. Legacy
templates remain usable without the new policy file. Their resource settings and
resource-specific digest inputs stay unchanged.

The original resource values and full rendered manifests were frozen before editing. Two
default controls pass on the original source. Four tenant controls, render isolation, and the
missing-policy control fail on that source. The original hash owner also fails the policy
change control while its legacy-template control passes.

The corrected resource controls pass. Both default manifests match every parsed field in the
frozen originals. Existing publisher CPU and trainer memory guards now inspect rendered
defaults. The existing ratio checker also checks the rendered default and tenant manifests. The
public builder controls check both tenant profiles, environment precedence, and the shared
generic builder. No control applies a native Job.

The full repository gate passes: 5,484 tests pass, eight are skipped, and all 148 Dagster
checks pass. Formatting, lint, type checks, and builds also pass. Both reviews remain required.
Native image-build qualification remains part of the broader Splat task. The current
default-branch publication matrix does not include these feature-branch resource changes. No
application capacity changes.

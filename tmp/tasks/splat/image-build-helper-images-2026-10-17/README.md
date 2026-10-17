# Native build helper-image configuration

The existing runtime-image owner now supplies AWS CLI and build-tools image defaults. The
shared renderer accepts those exported values through its existing four-argument interface. All
maintained public template callers already load that owner. Splat profiles load before its
defaults, so exported values and tenant profiles retain their existing precedence.

Both build templates replace their AWS CLI and Alpine image literals with configured images. No
new adapter or owner is added. Removing these values would restore duplicate image selections
in both templates. Existing versions, digest pins, stage commands, resource values, placement,
and cleanup stay unchanged.

The publication pipeline hashes the two new helper-image overrides when their template consumes
them. An override reaches the builder unchanged. Legacy templates do not consume these
overrides. Shared recipe files still participate in every input tag, so changes to those files
can change legacy tags.

The baseline captures all thirteen container images and both fully parsed default manifests.
Two default controls pass on the original source. All four tenant controls fail there. The
original digest owner also fails the consumed-helper control while its legacy control passes.
The first red run stops at the repository's configured first-failure limit. The second run
retains all four tenant failures with that limit disabled.

All 72 focused checks pass. Public builder captures retain their deliberate apply failure and
cleanup behavior. Two tenant profiles and exported overrides reach the real manifests. Both new
image values affect consumed tags and reach builder environments. The default manifests match
every frozen parsed field. The full repository gate and both reviews remain required. Native
qualification remains open under the broader Splat task. The current main pipeline excludes
these feature-branch recipe changes. No application image or capacity changes.

# Artifact-upload resource configuration

The prepared slice moves three artifact-upload quantities into the existing scene resource
configuration. The existing renderer passes them into the separate upload template. CPU
requests default to `1`, CPU limits default to `1.2`, and both memory quantities default to
`1229Mi`. No new runtime wrapper or loader is added.

The selected scene profile and exports retain their existing precedence rule. The upload image,
paths, commands, retry policy, volumes, Secrets, and Job identity stay unchanged. Local
submission still stages this manifest without applying it. The server runner keeps its existing
upload behavior. Native scene qualification and the broader Splat refactor stay open.

Controls invoke the public local submitter with the existing strict Kubernetes fake. The fake
copies the already staged upload manifest when the PVC applies. It does not submit that Job.
The existing assertion still permits only COLMAP and trainer Jobs to apply. Controls select two
profiles and both export precedence modes. The default fixture captures the original public
submitter before production edits. Full parsed-manifest comparison preserves all other fields.
The resource-ratio owner checks the explicit captured file and a stricter negative limit.

Initial validation exposes an incorrect explicit-file argument in the new ratio assertion. The
stricter assertion catches that empty scan. The corrected call passes the file through the
owner's fourth argument. The initial shared check also exceeds the existing 20-second public
submitter bound. The original isolated controls record two timeouts during high host load.
Three cases reach the expected resource mismatch. Host load alone does not prove the timeout
cause. The deadline stays unchanged.

Focused and aggregate validation remain pending. Both independent reviews remain pending. No
application or image is deployed by this slice.

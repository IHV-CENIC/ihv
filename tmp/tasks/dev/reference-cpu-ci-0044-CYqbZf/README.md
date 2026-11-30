# CPU-only reference verification access

The CPU image context for MCP commit `a29edfa` matches the planned SHA-256 when the exporter
uses the IHV commit pinned in MCP CI. The running GPU schedule completed at 12:13 UTC on
November 27.

The protected MCP branch has two online runners. Their tags are `docker` and `kata-default`.
The image job requires the `ihv-review-images` tag. The project account also cannot create the
admission policy binding for the restricted launcher. Keep the GPU schedule active until the
CPU image and launcher pass native verification.

- [Image context receipt](pinned-ihv-plan.json)
- [GitLab runner access check](mcp-runner-capability.json)

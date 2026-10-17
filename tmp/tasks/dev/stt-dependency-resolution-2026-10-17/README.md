# STT dependency resolution

The Dockerfile resolves NeMo, Hugging Face Hub, and PEFT in one install transaction. All
existing direct pins stay unchanged. The final dependency check remains required. Native image
publication remains open.

Pipeline 89473 fails STT job 187050 on both native Pods. NeMo first selects datasets 5.1.0,
which requires Hub 1.31 or newer. The separate adapter layer then installs the pinned Hub
1.28.0. The final dependency check rejects that graph. Both original Pod logs and the terminal
Job identity remain in evidence. The original Job has no active owned Pods.

The regression runs the Dockerfile's install arguments through real pip in an isolated
environment. Its offline wheels contain the published dependency edges needed for this
conflict. The original source fails with the same datasets and Hub conflict. The corrected
source selects the compatible datasets 5.0.0 fixture and passes the dependency check. This
control covers resolution order and preserves the direct pins. It does not qualify the full
NeMo runtime.

All 60 focused checks pass. A separate full Linux and Python 3.12 metadata resolution completes
with Torch 2.13.0 and the unchanged direct pins. It selects datasets 5.0.1. The resolver also
reports invalid version syntax in upstream candidate metadata. Retain those warnings. This
diagnostic is not a clean validation gate. It does not build an image or run transcription. The
full repository gate passes with 5,423 tests and 148 Dagster tests. Eight tests retain their
existing skip conditions. Formatting, lint, types, and builds pass. Native publication remains
required.

Retain the original failure, offline regression, full resolution, and final validation results
under `evidence/`. No application image is deployed.

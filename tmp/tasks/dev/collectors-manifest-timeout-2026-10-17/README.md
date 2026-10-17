# Collectors manifest read timeout

Pipeline 89473 job 187054 fails after the native image publication succeeds. The authenticated
manifest read reaches its thirty-second timeout. The original native Job remains Complete with
its original UID and no active owned Pods. Retain the CI trace and native completion proof
under `evidence/`.

A later control runs the same digest owner in an active CI Pod. It succeeds in 2.775 seconds
with digest `sha256:64fbf21d72560e575c2a504acb290092a62bf9f30358ff5218724b4a992e5d0e`. The
control confirms current access and the published image. It does not explain the earlier
timeout or establish a repair. No timeout, retry, or resource setting changes.

Require a successful replacement pipeline receipt for this content tag. Keep the intermittent
read failure open until a repeatable failure or direct evidence identifies its cause.

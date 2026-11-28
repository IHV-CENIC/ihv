# Native indexed mirror readers

The published worker ran two rounds across two East CephFS scratch claims. The first attempt
used one claim for both roles. The worker rejected that invalid identity. The retry used a
separate scratch claim for each role.

Two indexed Jobs each ran two readers in round one. All four Pods terminated by 01:49:27 UTC.
Round two started at 01:49:38 UTC and used four fresh Pod UIDs. The first group released two
CPU cores and 2 GiB of memory before the second group started. The writer copied the changed
path, preserved the unrelated file, and published its receipt.

A separate Job mounted only the destination and verified all eight paths. The fixture Jobs and
both scratch claims were removed with UID preconditions. Native activation still needs the
maintained launcher and a full scheduled run with independent readback.

- [Native qualification receipt](state.json)

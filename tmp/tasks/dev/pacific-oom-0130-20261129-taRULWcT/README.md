# Pacific mirror retry

The November 27 writer was OOM-killed at 07:34:36 UTC on November 28. Before the kill, the last
memory usage sample was just below the 4 GiB limit. It included 3.06 GiB of file cache and 0.86
GiB of RSS.

A read-only check on Tide-02 confirmed both original mounts and the available writer lock.
Pacific had 8.06 TB available. The prior transfer estimate was 6.73 TB, and the worker checks
the 256 GiB reserve during the copy. The first probe exited on a command assembly error. The
corrected probe checked the mounts, lock, and installed rclone flags with zero production
writes.

Kubernetes accepted one retry, `ihv-pacific-seed-copy-20261129-b31405d2`. The writer requests 1
CPU and 2 GiB. It retains the 2 CPU and 4 GiB limits and uses the same image and claims. It
uses 4 MiB rclone buffers, a 64 MiB buffer cap, one stream per file, and a 48 MiB/s transfer
cap.

The West claim reported a mount timeout before the same Pod became Ready at 01:46:02 UTC. The
writer reached 370,000 inventory paths by 01:47:03 UTC. It recorded 225 MiB of cgroup memory
use and zero limit events during inventory. Both local observers track the new writer UID. Both
schedules remain suspended. The copy, checksums, and independent readback are pending.

- [Launch checks](launch-prerequisites.json)
- [Frozen retry diff](retry-review.txt)
- [Writer Job](writer/writer-created.json) and [initial Pod state](writer/pod-start.json)
- [Ready Pod](writer/pod-ready.json)

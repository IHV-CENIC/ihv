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

The retry Pod is pending. Both claims attached, and the West claim then reported a mount
timeout. Both local observers are tracking the new writer UID. The East and Pacific schedules
are still suspended. The copy, checksum reports, and independent destination readback are
pending.

- [Launch checks](launch-prerequisites.json)
- [Frozen retry diff](retry-review.txt)
- [Writer Job](writer/writer-created.json) and [Pod](writer/pod-start.json)

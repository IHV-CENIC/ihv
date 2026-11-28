# CASPAR verification on the retained PINHOLE model

The CPU conversion retained the five model files on a disposable West CephFS claim.
A separate read-only Job verified every file hash and all 739,241,635 bytes. See the
[input readback](input-readback.json).

The published CASPAR image completed the full model on an RTX 2080 Ti at 02:48:49 UTC
on November 28. The model retained 1,348 images, 807,447 points, and 3,533,237
observations. All image bindings matched, and the camera file matched byte for byte.
COLMAP reported mean reprojection error of 0.825623 pixels before the solve and
0.813154 pixels after.

The GPU Job mounted the candidate read-only. It wrote outputs in temporary storage
and made zero production writes. The four production Job specifications still match
their frozen records. Both retained production paths still need their approved model
and image-list bindings. See the [native verification](qualified.json).

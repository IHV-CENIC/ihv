# IHV Makefile: S3 mount/unmount helpers

S3_MOUNT_SCRIPT = ./storage/scripts/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3

# Use the same default as the scripts: /Volumes/<bucket> on macOS, ~/mnt/<bucket> on Linux
ifeq ($(shell uname),Darwin)
S3_MOUNT_POINT = /Volumes/$(S3_BUCKET)
else
S3_MOUNT_POINT = $(HOME)/mnt/$(S3_BUCKET)
endif


.PHONY: s3 s3-mount s3-unmount s3\ mount s3\ unmount


# Simple aliases for user convenience
s3: s3-mount
s3-mount: s3\ mount
s3-unmount: s3\ unmount

s3\ mount:
	$(S3_MOUNT_SCRIPT) --bucket $(S3_BUCKET) --mount-point $(S3_MOUNT_POINT)

s3\ unmount:
	$(S3_UNMOUNT_SCRIPT) $(S3_MOUNT_POINT)

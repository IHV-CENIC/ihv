# IHV Makefile: operational helper targets

S3_MOUNT_SCRIPT = ./storage/scripts/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3
.DEFAULT_GOAL := help

# Use the same default as the scripts: /Volumes/<bucket> on macOS, ~/mnt/<bucket> on Linux
ifeq ($(shell uname),Darwin)
S3_MOUNT_POINT = /Volumes/$(S3_BUCKET)
else
S3_MOUNT_POINT = $(HOME)/mnt/$(S3_BUCKET)
endif


.PHONY: help s3 s3-mount s3-unmount s3\ mount s3\ unmount


help:
	@printf '%s\n' \
		"Available make targets:" \
		"  help        Show this target list." \
		"  s3          Mount the configured S3 bucket locally." \
		"  s3-mount    Mount the configured S3 bucket locally." \
		"  s3-unmount  Unmount the configured S3 bucket." \
		"  s3 mount    Mount the configured S3 bucket locally." \
		"  s3 unmount  Unmount the configured S3 bucket." \
		"" \
		"Variables:" \
		"  S3_BUCKET=$(S3_BUCKET)" \
		"  S3_MOUNT_POINT=$(S3_MOUNT_POINT)"


# Simple aliases for user convenience
s3: s3-mount
s3-mount: s3\ mount
s3-unmount: s3\ unmount

s3\ mount:
	$(S3_MOUNT_SCRIPT) --bucket $(S3_BUCKET) --mount-point $(S3_MOUNT_POINT)

s3\ unmount:
	$(S3_UNMOUNT_SCRIPT) $(S3_MOUNT_POINT)

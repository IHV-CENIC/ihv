# IHV Makefile: operational helper targets

S3_MOUNT_SCRIPT = ./storage/scripts/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3
S3_MOUNT_POINT ?= $(shell S3_BUCKET='$(S3_BUCKET)' ./storage/scripts/s3_mount_paths.sh)
PYTHON ?= $(if $(wildcard .venv/bin/python),./.venv/bin/python,python3)
K8S_RESOURCE_RATIO_CHECK = $(PYTHON) scripts/dev/check_k8s_resource_ratio.py
.DEFAULT_GOAL := help

.PHONY: help s3 s3-mount s3-unmount s3\ mount s3\ unmount k8s-resource-ratio \
	k8s-resource-ratio-advisory install-git-hooks


help:
	@printf '%s\n' \
		"Available make targets:" \
		"  help        Show this target list." \
		"  s3          Mount the configured S3 bucket locally." \
		"  s3-mount    Mount the configured S3 bucket locally." \
		"  s3-unmount  Unmount the configured S3 bucket." \
		"  k8s-resource-ratio  Fail on request/limit ratio violations in maintained manifests." \
		"  k8s-resource-ratio-advisory  Report all current ratio violations without failing." \
		"  install-git-hooks  Enable the staged-manifest resource-ratio guard for this clone." \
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

k8s-resource-ratio:
	$(K8S_RESOURCE_RATIO_CHECK)

k8s-resource-ratio-advisory:
	$(K8S_RESOURCE_RATIO_CHECK) --advisory

install-git-hooks:
	git config core.hooksPath .githooks

# IHV Makefile: operational helper targets

S3_MOUNT_SCRIPT = ./storage/scripts/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3
S3_MOUNT_POINT ?= $(shell S3_BUCKET='$(S3_BUCKET)' ./storage/scripts/s3_mount_paths.sh)
PYTHON ?= $(if $(wildcard .venv/bin/python),./.venv/bin/python,python3)
K8S_RESOURCE_RATIO_CHECK = $(PYTHON) -m scripts.dev.check_k8s_resource_ratio
THINGSBOARD_TARGET_VERSION ?= 4.3.1.3
.DEFAULT_GOAL := help

.PHONY: help s3-mount s3-unmount coder-deploy coder-deploy-wildcard coder-status \
	coder-verify k8s-resource-ratio k8s-resource-ratio-advisory install-git-hooks \
	thingsboard-upgrade-backup


help:
	@printf '%s\n' \
		"Available make targets:" \
		"  help        Show this target list." \
		"  s3-mount    Mount the configured S3 bucket locally." \
		"  s3-unmount  Unmount the configured S3 bucket." \
		"  coder-deploy  Reconcile the path-based NRP Coder deployment." \
		"  coder-deploy-wildcard  Enable wildcard apps after NRP grants the exception." \
		"  coder-status  Show the live Coder and PostgreSQL resources." \
		"  coder-verify  Verify public health, owner login, and role." \
		"  k8s-resource-ratio  Fail on request/limit ratio violations in maintained manifests." \
		"  k8s-resource-ratio-advisory  Report all current ratio violations without failing." \
		"  thingsboard-upgrade-backup  Back up ThingsBoard and migrate a restored clone." \
		"  install-git-hooks  Enable the staged-manifest resource-ratio guard for this clone." \
		"" \
		"Variables:" \
		"  S3_BUCKET=$(S3_BUCKET)" \
		"  S3_MOUNT_POINT=$(S3_MOUNT_POINT)"


s3-mount:
	$(S3_MOUNT_SCRIPT) --bucket $(S3_BUCKET) --mount-point $(S3_MOUNT_POINT)

s3-unmount:
	$(S3_UNMOUNT_SCRIPT) $(S3_MOUNT_POINT)

coder-deploy:
	./coder/scripts/deploy.sh

coder-deploy-wildcard:
	./coder/scripts/deploy.sh --wildcard

coder-status:
	kubectl get postgresql,deploy,statefulset,pods,service,ingress,pvc,job \
		-n ihv-cenic-coder -o wide

coder-verify:
	./coder/scripts/verify.sh

k8s-resource-ratio:
	$(K8S_RESOURCE_RATIO_CHECK)

k8s-resource-ratio-advisory:
	$(K8S_RESOURCE_RATIO_CHECK) --advisory

install-git-hooks:
	git config core.hooksPath .githooks

thingsboard-upgrade-backup:
	PYTHONPATH=. $(PYTHON) -m dashboard.thingsboard.backup_thingsboard_upgrade \
		--upgrade-drill --target-version $(THINGSBOARD_TARGET_VERSION)

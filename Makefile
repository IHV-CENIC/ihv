# IHV Makefile: operational helper targets

S3_MOUNT_SCRIPT = ./storage/scripts/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3
S3_MOUNT_POINT ?= $(shell S3_BUCKET='$(S3_BUCKET)' ./storage/scripts/s3_mount_paths.sh)
PYTHON ?= $(if $(wildcard .venv/bin/python),./.venv/bin/python,python3)
RUFF = $(PYTHON) -m ruff
PYTEST = $(PYTHON) -m pytest
DAGSTER_PYTHON ?= ./.venv/dagster-k8s/bin/python
DAGSTER_PYTEST = $(DAGSTER_PYTHON) -m pytest
DAGSTER_TEST_PATHS = $(wildcard tests/test_map_ingestion_dagster_*.py)
SHELLCHECK_PATHS = '*.sh' \
	':(exclude)reference/**' \
	':(exclude)splat/_vendor/**' \
	':(exclude)metadata/iOS_v1.9.2/**' \
	':(exclude)metadata/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1/**' \
	':(exclude)metadata/sdk_demo_1.9.11/**'
SHELL_TESTS = tests/test_macos_install_summary.sh \
	tests/test_macos_s3_mount_health.sh \
	tests/test_macos_s3_mount_recovery.sh
K8S_RESOURCE_RATIO_CHECK = $(PYTHON) -m scripts.dev.check_k8s_resource_ratio
THINGSBOARD_TARGET_VERSION ?= 4.3.1.3
.DEFAULT_GOAL := help

.PHONY: help all format lint build test test-dagster map-typecheck map-build s3-mount s3-unmount \
	coder-deploy coder-deploy-wildcard coder-status \
	coder-verify k8s-resource-ratio k8s-resource-ratio-advisory install-git-hooks \
	thingsboard-upgrade-backup


help:
	@printf '%s\n' \
		"Available make targets:" \
		"  all         Run format, lint, build, and test in that order." \
		"  format      Format repository-owned files with Prettier, Markdownlint, and Ruff." \
		"  lint        Run all configured format and lint checks." \
		"  build       Type-check and build the map frontend." \
		"  test        Run all first-party JavaScript, shell, and warning-strict Python tests." \
		"  test-dagster  Run Dagster tests in their isolated dependency environment." \
		"  map-typecheck  Type-check the map frontend." \
		"  map-build   Build the map frontend." \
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


all:
	$(MAKE) --no-print-directory format
	$(MAKE) --no-print-directory lint
	$(MAKE) --no-print-directory build
	$(MAKE) --no-print-directory test

format:
	npm run format
	npm run lint:markdown:fix
	$(RUFF) format .

lint:
	npm run format:check
	$(RUFF) format --check .
	$(RUFF) check .
	npm run lint:markdown
	npm --prefix map/better_auth run check
	git ls-files -z -- $(SHELLCHECK_PATHS) | \
		xargs -0 shellcheck -x -P SCRIPTDIR --severity=warning
	git diff --check

build:
	$(MAKE) --no-print-directory map-typecheck
	$(MAKE) --no-print-directory map-build

test:
	npm --prefix map/better_auth test
	@for test_script in $(SHELL_TESTS); do \
		bash "$$test_script"; \
	done
	$(PYTEST) -W error --ignore-glob='tests/test_map_ingestion_dagster_*.py'
	$(MAKE) --no-print-directory test-dagster

test-dagster:
	@test -x "$(DAGSTER_PYTHON)" || { \
		printf '%s\n' \
			"Missing $(DAGSTER_PYTHON). Install the isolated test environment with:" \
			"python3 -m venv .venv/dagster-k8s" \
			"$(DAGSTER_PYTHON) -m pip install -r requirements-dagster.txt -r requirements-dev.txt"; \
		exit 1; \
	}
	$(DAGSTER_PYTEST) -W error $(DAGSTER_TEST_PATHS)

map-typecheck:
	npm run map:typecheck

map-build:
	npm run map:build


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

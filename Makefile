# IHV Makefile: operational helper targets

CODER_DIR ?= ../coder
S3_MOUNT_SCRIPT = ./storage/scripts/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3
S3_MOUNT_POINT ?= $(shell S3_BUCKET='$(S3_BUCKET)' ./storage/scripts/s3_mount_paths.sh)
PYTHON ?= $(if $(wildcard .venv/bin/python),./.venv/bin/python,python3)
RUFF = $(PYTHON) -m ruff
PYTEST = $(PYTHON) -m pytest
TEST_WORKERS ?= 2
DAGSTER_PYTHON ?= ./map/.venv/bin/python
DAGSTER_PYTEST = $(DAGSTER_PYTHON) -m pytest
DAGSTER_TEST_PATHS = $(wildcard tests/ingestion/dagster/test_map_ingestion_dagster_*.py)
MARKDOWNLINT = ./node_modules/.bin/markdownlint-cli2
PRETTIER = ./node_modules/.bin/prettier
MARKDOWN_PATHS = '*.md' '*.md.bak'
# Prose scoring compares changed files with this revision. CI should pass its merge base.
PROSE_BASE ?= HEAD
PROSE_MAX_SCORE ?= 2.5
PROSE_ARGS ?=
MARKDOWN_ARCHIVE_PATHS = '*.md.bak'
JAVASCRIPT_PATHS = '*.js'
DOCKERFILE_PATHS = ':(glob)**/Dockerfile*' \
	':(exclude,glob)**/*.dockerignore' \
	':(exclude,glob)**/Dockerfile*.patch'
POWERSHELL_PATHS = '*.ps1'
XML_PATHS = '*.qgs' '*.qlr' '*.qmd'
PLIST_TEMPLATE_PATHS = '*.plist.tpl'
SHELLCHECK_PATHS = '*.sh' \
	':(glob)**/.envrc' \
	':(exclude)reference/**' \
	':(exclude)splat/_vendor/**' \
	':(exclude)metadata/iOS_v1.9.2/**' \
	':(exclude)metadata/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1/**' \
	':(exclude)metadata/sdk_demo_1.9.11/**'
SHELL_TESTS = tests/storage/macos/test_macos_install_summary.sh \
	tests/storage/macos/test_macos_s3_mount_health.sh \
	tests/storage/macos/test_macos_s3_mount_recovery.sh
K8S_RESOURCE_RATIO_CHECK = $(PYTHON) -m k8s.dev.check_k8s_resource_ratio
THINGSBOARD_TARGET_VERSION ?= 4.3.1.3
THINGSBOARD_BACKUP_DIR ?=
KAFKA_TOPIC_DURABILITY_ARGS ?=
.DEFAULT_GOAL := help

.PHONY: help all format lint mypy prose build test test-dagster map-typecheck map-build s3-mount s3-unmount \
	coder-deploy coder-deploy-wildcard coder-stop coder-status \
	coder-verify k8s-resource-ratio k8s-resource-ratio-advisory install-git-hooks \
	thingsboard-upgrade-backup thingsboard-native-stage thingsboard-native-validate \
	thingsboard-kafka-topic-durability \
	thingsboard-influxdb-monitoring-reconcile thingsboard-influxdb-monitoring-email-test \
	ihv-external-cluster-monitor-deploy


help:
	@printf '%s\n' \
		"Available make targets:" \
		"  all         Run format, lint, build, and test in that order." \
		"  format      Format repository-owned files with Prettier, Markdownlint, and Ruff." \
		"  lint        Run all configured format and lint checks." \
		"  mypy        Type-check all tracked first-party Python sources." \
		"  prose       Score changed prose against PROSE_BASE (default HEAD)." \
		"  build       Type-check and build the map frontend." \
		"  test        Run all first-party JavaScript, shell, and warning-strict Python tests." \
		"  test-dagster  Run Dagster tests in their isolated dependency environment." \
		"  map-typecheck  Type-check the map frontend." \
		"  map-build   Build the map frontend." \
		"  cluster-nodes-sync  Regenerate workload node exclusions from the registry." \
		"  cluster-nodes-review  Report overdue node reviews (fails when due)." \
		"  cluster-nodes-deploy  Deploy the weekly node review CronJob." \
		"  help        Show this target list." \
		"  s3-mount    Mount the configured S3 bucket locally." \
		"  s3-unmount  Unmount the configured S3 bucket." \
		"  coder-deploy  Reconcile the path-based NRP Coder deployment." \
		"  coder-deploy-wildcard  Enable wildcard apps after NRP grants the exception." \
		"  coder-stop  Remove the warning-triggering Deployment while retaining PostgreSQL." \
		"  coder-status  Show the live Coder and PostgreSQL resources." \
		"  coder-verify  Verify public health, owner login, and role." \
		"  k8s-resource-ratio  Fail on request/limit ratio violations in maintained manifests." \
		"  k8s-resource-ratio-advisory  Report all current ratio violations without failing." \
		"  thingsboard-upgrade-backup  Back up ThingsBoard and migrate a restored clone." \
		"  thingsboard-native-stage  Restore THINGSBOARD_BACKUP_DIR into isolated native staging." \
		"  thingsboard-native-validate  Validate native PostgreSQL, Kafka, and ThingsBoard." \
		"  thingsboard-kafka-topic-durability  Plan, apply, verify, or roll back Kafka topic min ISR." \
		"  thingsboard-influxdb-monitoring-reconcile  Reconcile shared reliability alerts." \
		"  thingsboard-influxdb-monitoring-email-test  Send an intentional alert/recovery pair." \
		"  ihv-external-cluster-monitor-deploy  Deploy independent cluster monitoring to the Mac Studio." \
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
	git ls-files -z -- $(MARKDOWN_ARCHIVE_PATHS) | \
		xargs -0 $(PRETTIER) --write --parser markdown
	git ls-files -z -- $(MARKDOWN_PATHS) | xargs -0 $(MARKDOWNLINT) --fix
	git ls-files -z -- $(POWERSHELL_PATHS) | \
		xargs -0 pwsh -NoProfile -NonInteractive -File dev/checks/check_powershell.ps1 -Write
	$(RUFF) format .

lint:
	$(PYTHON) -m k8s.nodes.cluster_node_exclusions check
	npm run format:check
	@set --; \
		for workflow_file in $$(git ls-files -- '.github/workflows/*.yml' '.github/workflows/*.yaml'); do \
			[ ! -e "$$workflow_file" ] || set -- "$$@" "$$workflow_file"; \
		done; \
		if [ "$$#" -gt 0 ]; then \
			actionlint "$$@"; \
		else \
			echo "actionlint: no tracked GitHub Actions workflows"; \
		fi
	git ls-files -z -- $(MARKDOWN_ARCHIVE_PATHS) | \
		xargs -0 $(PRETTIER) --check --parser markdown
	$(RUFF) format --check .
	$(RUFF) check .
	git ls-files -z -- $(MARKDOWN_PATHS) | xargs -0 $(MARKDOWNLINT)
	git ls-files -z -- $(JAVASCRIPT_PATHS) | xargs -0 -n1 node --check
	git ls-files -z -- $(DOCKERFILE_PATHS) | xargs -0 hadolint
	git ls-files -z -- $(POWERSHELL_PATHS) | \
		xargs -0 pwsh -NoProfile -NonInteractive -File dev/checks/check_powershell.ps1
	git ls-files -z -- $(XML_PATHS) | xargs -0 xmllint --noout
	git ls-files -z -- $(PLIST_TEMPLATE_PATHS) | \
		xargs -0 sh -c 'for path; do [ ! -e "$$path" ] || plutil -lint "$$path" || exit; done' sh
	$(PYTHON) -m dev.checks.check_ini_files mypy.ini setup.cfg
	$(PYTHON) -m dev.checks.check_nginx_config map/frontend/nginx.conf
	git ls-files -z -- $(SHELLCHECK_PATHS) | \
		xargs -0 sh -c 'for path; do [ ! -e "$$path" ] || shellcheck -x -P SCRIPTDIR --severity=warning "$$path" || exit; done' sh
	git diff --check
	$(MAKE) --no-print-directory mypy
	$(MAKE) --no-print-directory prose

mypy:
	$(PYTHON) -m dev.checks.check_mypy

prose:
	$(PYTHON) dev/_vendor/asd_ste100/check-prose.py \
		--base $(PROSE_BASE) --fail-over $(PROSE_MAX_SCORE) --forbid-em-dash $(PROSE_ARGS)

build:
	$(MAKE) --no-print-directory map-typecheck
	$(MAKE) --no-print-directory map-build

test:
	npm --prefix map/better_auth test
	@for test_script in $(SHELL_TESTS); do \
		bash "$$test_script"; \
	done
	$(PYTEST) -W error -n $(TEST_WORKERS) --durations=25 --ignore-glob='tests/ingestion/dagster/test_map_ingestion_dagster_*.py'
	$(MAKE) --no-print-directory test-dagster

test-dagster:
	@test -x "$(DAGSTER_PYTHON)" || { \
		printf '%s\n' \
			"Missing $(DAGSTER_PYTHON). Install the isolated test environment with:" \
			"python3.14 -m venv map/.venv" \
			"$(DAGSTER_PYTHON) -m pip install -r requirements-dagster.txt -r requirements-dev.txt"; \
		exit 1; \
	}
	$(DAGSTER_PYTEST) -W error -n $(TEST_WORKERS) --durations=25 $(DAGSTER_TEST_PATHS)

map-typecheck:
	npm run map:typecheck

map-build:
	npm run map:build


s3-mount:
	$(S3_MOUNT_SCRIPT) --bucket $(S3_BUCKET) --mount-point $(S3_MOUNT_POINT)

s3-unmount:
	$(S3_UNMOUNT_SCRIPT) $(S3_MOUNT_POINT)

coder-deploy:
	$(MAKE) -C $(CODER_DIR) deploy

coder-deploy-wildcard:
	$(MAKE) -C $(CODER_DIR) deploy-wildcard

coder-stop:
	$(MAKE) -C $(CODER_DIR) stop

coder-status:
	$(MAKE) -C $(CODER_DIR) status

coder-verify:
	$(MAKE) -C $(CODER_DIR) verify

k8s-resource-ratio:
	$(K8S_RESOURCE_RATIO_CHECK)

k8s-resource-ratio-advisory:
	$(K8S_RESOURCE_RATIO_CHECK) --advisory

install-git-hooks:
	git config core.hooksPath .githooks

thingsboard-upgrade-backup:
	PYTHONPATH=. $(PYTHON) -m sensors.thingsboard.backup_thingsboard_upgrade \
		--upgrade-drill --target-version $(THINGSBOARD_TARGET_VERSION)

thingsboard-native-stage:
	@test -n "$(THINGSBOARD_BACKUP_DIR)" || \
		(echo "THINGSBOARD_BACKUP_DIR is required" >&2; exit 2)
	./sensors/thingsboard/k8s/native/stage_from_backup.sh "$(THINGSBOARD_BACKUP_DIR)"

thingsboard-native-validate:
	./sensors/thingsboard/k8s/native/validate_native_stack.sh

thingsboard-kafka-topic-durability:
	PYTHONPATH=. $(PYTHON) -m sensors.thingsboard.kafka_topic_durability \
		$(KAFKA_TOPIC_DURABILITY_ARGS)

thingsboard-influxdb-monitoring-reconcile:
	./k8s/monitoring/reconcile_thingsboard_influxdb_alerts.sh

thingsboard-influxdb-monitoring-email-test:
	./k8s/monitoring/validate_prometheus_email_delivery.sh

ihv-external-cluster-monitor-deploy:
	./k8s/monitoring/deploy_external_cluster_monitor.sh

.PHONY: cluster-nodes-sync cluster-nodes-review cluster-nodes-deploy

cluster-nodes-sync:
	$(PYTHON) -m k8s.nodes.cluster_node_exclusions sync

cluster-nodes-review:
	$(PYTHON) -m k8s.nodes.cluster_node_exclusions review

cluster-nodes-deploy:
	./k8s/nodes/deploy_cluster_node_review.sh

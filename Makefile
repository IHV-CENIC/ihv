# IHV Makefile: operational helper targets

CODER_DIR ?= ../coder
MCP_DIR ?= ../mcp
S3_MOUNT_SCRIPT = ./storage/scripts/s3_mount/mount_s3_local.sh
S3_UNMOUNT_SCRIPT = ./storage/scripts/s3_mount/unmount_s3_local.sh
S3_BUCKET ?= ihv-s3
S3_MOUNT_POINT ?= $(shell S3_BUCKET='$(S3_BUCKET)' ./storage/scripts/s3_mount/s3_mount_paths.sh)
PYTHON ?= $(if $(wildcard .venv/bin/python),./.venv/bin/python,python3)
RUFF = $(PYTHON) -m ruff
PYTEST = $(PYTHON) -m pytest
# 8 workers ran the main suite 2.5 times as fast as 2 on our 12-core Mac. CI sets its own.
TEST_WORKERS ?= 8
# Parallel jobs of Prettier, ShellCheck, and node --check. A CI Pod sees the host CPUs, not
# its quota, so the default stays fixed.
LINT_JOBS ?= 4
DAGSTER_PYTHON ?= ./map/.venv/bin/python
DAGSTER_PYTEST = $(DAGSTER_PYTHON) -m pytest
DAGSTER_TEST_PATHS = tests/ingestion/dagster
MARKDOWNLINT = ./node_modules/.bin/markdownlint-cli2
PRETTIER = ./node_modules/.bin/prettier
# The parallel CLI of Prettier 3.6 and later. Without its cache, concurrent check worktrees
# that share node_modules do not share a cache file.
PRETTIER_PARALLEL = --experimental-cli --no-cache --parallel-workers $(LINT_JOBS)
LINT_PATH_EXCLUSIONS = ':(exclude,attr:ihv-lint-exclude)**'
TRACKED_LINT_FILES = git ls-files -z -- $(LINT_PATH_EXCLUSIONS)
MARKDOWN_PATHS = '*.md' '*.md.bak'
MARKDOWN_ARCHIVE_PATHS = '*.md.bak'
PYTHON_PATHS = '*.py' '*.pyi' '*.ipynb'
JAVASCRIPT_PATHS = '*.js' '*.mjs' '*.cjs'
DOCKERFILE_PATHS = ':(glob)**/Dockerfile*' \
	':(exclude,glob)**/*.dockerignore' \
	':(exclude,glob)**/Dockerfile*.patch'
POWERSHELL_PATHS = '*.ps1'
XML_PATHS = '*.qgs' '*.qlr' '*.qmd'
PLIST_TEMPLATE_PATHS = '*.plist.tpl'
SHELLCHECK_PATHS = '*.sh' \
	':(glob)**/.envrc' \
	'.githooks/pre-commit'
SHELL_TEST_PATHS = ':(glob)tests/**/test_*.sh'
K8S_RESOURCE_RATIO_CHECK = $(PYTHON) -m k8s.dev.check_k8s_resource_ratio
THINGSBOARD_TARGET_VERSION ?= 4.3.1.3
THINGSBOARD_BACKUP_DIR ?=
KAFKA_TOPIC_DURABILITY_ARGS ?=
.DEFAULT_GOAL := help

.PHONY: help all format lint lint-repos mypy build test test-main test-dagster test-titiler map-typecheck map-build map-test s3-mount s3-unmount \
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
		"  lint-repos  Check the generated lint lists of ihv, MCP_DIR, and CODER_DIR." \
		"  mypy        Type-check all tracked first-party Python sources." \
		"  build       Type-check and build the map frontend." \
		"  test        Run all first-party JavaScript, shell, and warning-strict Python tests." \
		"  test-main   Run the shell tests and the warning-strict main Python suite." \
		"  test-dagster  Run Dagster tests in their isolated dependency environment." \
		"  test-titiler  Run the TiTiler reader cases in the pinned TiTiler image with Docker." \
		"  map-typecheck  Type-check the map frontend." \
		"  map-build   Build the map frontend." \
		"  map-test    Run the map frontend Vitest suite." \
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
	$(PYTHON) -m dev.tools.lint_scope write
	$(TRACKED_LINT_FILES) | \
		xargs -0 $(PRETTIER) $(PRETTIER_PARALLEL) --write --ignore-unknown --ignore-path .prettierignore
	$(TRACKED_LINT_FILES) $(MARKDOWN_ARCHIVE_PATHS) | \
		xargs -0 $(PRETTIER) --write --parser markdown
	$(TRACKED_LINT_FILES) $(MARKDOWN_PATHS) | xargs -0 $(MARKDOWNLINT) --fix
	$(TRACKED_LINT_FILES) $(POWERSHELL_PATHS) | \
		xargs -0 pwsh -NoProfile -NonInteractive -File dev/checks/check_powershell.ps1 -Write
	$(TRACKED_LINT_FILES) $(PYTHON_PATHS) | xargs -0 $(RUFF) format

lint:
	$(PYTHON) -m k8s.nodes.cluster_node_exclusions check
	$(PYTHON) -m dev.tools.lint_scope check
	$(K8S_RESOURCE_RATIO_CHECK)
	$(TRACKED_LINT_FILES) | \
		xargs -0 $(PRETTIER) $(PRETTIER_PARALLEL) --check --ignore-unknown --ignore-path .prettierignore
	@set --; \
		for workflow_file in $$(git ls-files -- $(LINT_PATH_EXCLUSIONS) '.github/workflows/*.yml' '.github/workflows/*.yaml'); do \
			[ ! -e "$$workflow_file" ] || set -- "$$@" "$$workflow_file"; \
		done; \
		if [ "$$#" -gt 0 ]; then \
			actionlint "$$@"; \
		else \
			echo "actionlint: no tracked GitHub Actions workflows"; \
		fi
	$(TRACKED_LINT_FILES) $(MARKDOWN_ARCHIVE_PATHS) | \
		xargs -0 $(PRETTIER) --check --parser markdown
	$(TRACKED_LINT_FILES) $(PYTHON_PATHS) | xargs -0 $(RUFF) format --check
	$(TRACKED_LINT_FILES) $(PYTHON_PATHS) | xargs -0 $(RUFF) check
	$(TRACKED_LINT_FILES) $(MARKDOWN_PATHS) | xargs -0 $(MARKDOWNLINT)
	$(TRACKED_LINT_FILES) $(JAVASCRIPT_PATHS) | xargs -0 -n1 -P $(LINT_JOBS) node --check
	$(TRACKED_LINT_FILES) $(DOCKERFILE_PATHS) | xargs -0 hadolint
	$(TRACKED_LINT_FILES) $(POWERSHELL_PATHS) | \
		xargs -0 pwsh -NoProfile -NonInteractive -File dev/checks/check_powershell.ps1
	$(TRACKED_LINT_FILES) $(XML_PATHS) | xargs -0 xmllint --noout
	$(TRACKED_LINT_FILES) $(PLIST_TEMPLATE_PATHS) | xargs -0 $(PYTHON) -m dev.checks.check_plist_files
	$(PYTHON) -m dev.checks.check_ini_files mypy.ini setup.cfg
	$(PYTHON) -m dev.checks.check_nginx_config map/frontend/nginx.conf
	$(TRACKED_LINT_FILES) $(SHELLCHECK_PATHS) | \
		xargs -0 sh -c 'for path; do [ ! -e "$$path" ] || printf "%s\0" "$$path"; done' sh | \
		xargs -0 -n 8 -P $(LINT_JOBS) shellcheck -x -P SCRIPTDIR --severity=warning
	git diff --check
	$(MAKE) --no-print-directory mypy

lint-repos:
	$(PYTHON) -m dev.tools.lint_scope check --repo . --repo $(MCP_DIR) --repo $(CODER_DIR)

mypy:
	$(PYTHON) -m dev.checks.check_mypy

build:
	$(MAKE) --no-print-directory map-typecheck
	$(MAKE) --no-print-directory map-build

test:
	$(MAKE) --no-print-directory test-main
	$(MAKE) --no-print-directory test-dagster
	$(MAKE) --no-print-directory test-titiler

test-main:
	$(TRACKED_LINT_FILES) $(SHELL_TEST_PATHS) | xargs -0 -n1 bash
	$(PYTEST) -W error -n $(TEST_WORKERS) --durations=25 --ignore=tests/ingestion/dagster

test-dagster:
	@test -x "$(DAGSTER_PYTHON)" || { \
		printf '%s\n' \
			"Missing $(DAGSTER_PYTHON). Install the isolated test environment with:" \
			"python3.14 -m venv map/.venv" \
			"$(DAGSTER_PYTHON) -m pip install -r requirements-dagster.txt -r requirements-dev.txt"; \
		exit 1; \
	}
	$(DAGSTER_PYTEST) -W error -n $(TEST_WORKERS) --durations=25 $(DAGSTER_TEST_PATHS)

test-titiler:
	$(PYTHON) -m tests.map.tiler.run_titiler_cases

map-typecheck:
	npm run map:typecheck

map-build:
	npm run map:build

map-test:
	npm run map:test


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
	PYTHONPATH=. $(PYTHON) -m sensors.thingsboard.upgrade_backup.backup \
		--upgrade-drill --target-version $(THINGSBOARD_TARGET_VERSION)

thingsboard-native-stage:
	@test -n "$(THINGSBOARD_BACKUP_DIR)" || \
		(echo "THINGSBOARD_BACKUP_DIR is required" >&2; exit 2)
	./sensors/thingsboard/k8s/native/stage_from_backup.sh "$(THINGSBOARD_BACKUP_DIR)"

thingsboard-native-validate:
	./sensors/thingsboard/k8s/native/validate_native_stack.sh

thingsboard-kafka-topic-durability:
	PYTHONPATH=. $(PYTHON) -m sensors.thingsboard.kafka.topic_durability \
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
	# Sync writes the class lists to the registry as plain JSON. Prettier gives its layout.
	$(PRETTIER) --write --log-level warn k8s/config/cluster-node-exclusions.json
	$(PYTHON) -m k8s.nodes.live_drift roles
	$(PYTHON) -m k8s.nodes.placement_rule
	$(PYTHON) -m k8s.nodes.coverage_rule
	$(PYTHON) -m k8s.monitoring.admin_change_watch workloads

cluster-nodes-review:
	$(PYTHON) -m k8s.nodes.cluster_node_exclusions review

cluster-nodes-deploy:
	./k8s/nodes/deploy_cluster_node_review.sh

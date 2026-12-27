# Project lifecycle for the siffran plugin marketplace.
#
# This Makefile is the ONE entry point for every lifecycle operation. Agents and humans both
# drive the project through it: `make help` lists everything available. If an operation is worth
# doing twice, it belongs here as a target rather than in a chat message or a README snippet —
# a command that lives only in prose drifts from the command that actually works.
#
# Conventions
#   * Every public target carries a `## description` comment; `help` is GENERATED from those, so
#     help can never drift from the targets. A target with no `##` is internal and stays hidden.
#   * Targets are .PHONY (nothing here builds a file of the same name).
#   * Each check is independently runnable and exits nonzero on failure, so CI and a human get
#     the same verdict from the same command.
#   * No target commits, pushes, or mutates git history. Release plumbing stops at "verify and
#     tell me what to do next" — publishing is a human decision.

SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

# HOST_PATH is the PATH the outermost make started with, before the dev venv is put in front of it below. It is exported,
# so a nested make (every `make check` suite is one) and a host launched by claude-dev/pi-dev see the user's PATH, not
# the venv's.
ifeq ($(origin HOST_PATH),undefined)
export HOST_PATH := $(PATH)
endif
# BASE_PYTHON is the interpreter users' hosts run: the python3 on HOST_PATH, with the standard library only (ADR-0074).
# PYTHON runs the checks and tests: the locked dev interpreter once `make dev-install` has built .venv, else
# `python3` (the tests use jsonschema as the reference validator, and Hypothesis). That the runtime needs nothing but the
# standard library, down to the floor, is proven by empirica-runtime-check on BASE_PYTHON and FLOOR_PYTHON, not by
# which Python the tests run on.
ifeq ($(origin BASE_PYTHON),undefined)
BASE_PYTHON := $(shell PATH='$(HOST_PATH)'; export PATH; command -v python3)
endif
# FLOOR_PYTHON is an interpreter at the floor, the version PYTHON_FLOOR in plugins/empirica/core/__init__.py names:
# stock macOS /usr/bin/python3 when it is that version, else a uv-managed one (`uv python install $(FLOOR_VERSION)`).
# Empty when neither exists.
FLOOR_VERSION := $(shell sed -n 's/^PYTHON_FLOOR = (\([0-9]*\), \([0-9]*\)).*/\1.\2/p' $(CURDIR)/plugins/empirica/core/__init__.py)
ifeq ($(origin FLOOR_PYTHON),undefined)
FLOOR_PYTHON := $(shell for p in /usr/bin/python3 "$$(uv python find --no-project --managed-python $(FLOOR_VERSION) 2>/dev/null)"; do \
	[ -x "$$p" ] && [ "$$("$$p" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)" = "$(FLOOR_VERSION)" ] && { echo "$$p"; break; }; done)
endif
BACKEND ?= docker
PLUGINS_DIR := plugins
SCRIPTS := scripts
ADR_DIR := doc/adr
EMPIRICA_ACTIVATION_TESTS := $(PLUGINS_DIR)/empirica/adapters/claude/tests/test_activation_lifecycle.py
EMPIRICA_FRESHNESS_TESTS := $(PLUGINS_DIR)/empirica/tests/test_freshness.py
EMPIRICA_SPIKE_PLAN_TESTS := $(PLUGINS_DIR)/empirica/tests/test_spike_plan.py
EMPIRICA_SPIKE_PLAN_DRAFT_TESTS := $(PLUGINS_DIR)/empirica/tests/test_spike_plan_draft.py
EMPIRICA_GENERIC_SPIKE_APPLICATION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_spike_application.py
EMPIRICA_DOCKER_PLANNER_TESTS := $(PLUGINS_DIR)/empirica/tests/test_docker_planner.py
EMPIRICA_GENERIC_EXECUTION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_execution.py
EMPIRICA_GENERIC_EFFECTS_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_effects.py
EMPIRICA_GENERIC_STAGING_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_staging.py
EMPIRICA_GENERIC_HARNESS_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_harness.py
EMPIRICA_GENERIC_AUTHORITY_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_authority.py
EMPIRICA_GENERIC_QUALIFICATION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_generic_qualification.py
EMPIRICA_OBSERVATION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_observation.py
EMPIRICA_SANDBOX_TESTS := $(PLUGINS_DIR)/empirica/tests/test_sandbox_common.py
EMPIRICA_WORKSPACE_ADAPTER_TESTS := $(PLUGINS_DIR)/empirica/tests/test_execution_adapter.py
EMPIRICA_PROTOCOL_ISOLATION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_protocol_isolation.py
EMPIRICA_CLAUDE_MCP_LOG_TESTS := $(SCRIPTS)/tests/test_check_claude_mcp_log.py
EMPIRICA_RUN_CENSUS_TESTS := $(SCRIPTS)/tests/test_empirica_run_census.py
EMPIRICA_CONTEXT_ECONOMY_TESTS := $(SCRIPTS)/tests/test_empirica_context_economy.py
CLAUDE_SUBAGENT_MODEL_TESTS := $(SCRIPTS)/tests/test_claude_subagent_models.py
PI_CANARY_TESTS := $(SCRIPTS)/tests/test_pi_canary.py
EMPIRICA_RUN4_TESTS := $(PLUGINS_DIR)/empirica/tests/test_run4_binding.py
EMPIRICA_D6_STRICT_TESTS := $(PLUGINS_DIR)/empirica/tests/test_d6_strict_v2.py
EMPIRICA_LOCATION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_d7_location.py
EMPIRICA_TRANSACTION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_d7_transactions.py
EMPIRICA_BRIDGE_V2_TESTS := $(PLUGINS_DIR)/empirica/tests/test_bridge_v2.py
# Read-only production-composition tests must never observe a developer's installed authority.
EMPIRICA_TEST_SANDBOX_HOME := $(CURDIR)/.empirica-test-sandbox-authority-must-remain-absent
EMPIRICA_PUBLIC_TOOLS_TESTS := $(PLUGINS_DIR)/empirica/tests/test_public_tools.py
EMPIRICA_AUDIT_PROTOCOL_TESTS := $(PLUGINS_DIR)/empirica/tests/test_audit_protocol.py
EMPIRICA_STATE_TESTS := $(PLUGINS_DIR)/empirica/tests/test_state_adapter.py
EMPIRICA_HITL_SIDECAR_TESTS := $(PLUGINS_DIR)/empirica/tests/test_hitl_sidecar.py
EMPIRICA_PI_PRIVATE_BRIDGE_TESTS := $(PLUGINS_DIR)/empirica/tests/test_pi_private_bridge.py
EMPIRICA_CITATION_TESTS := $(PLUGINS_DIR)/empirica/tests/test_citations.py
EMPIRICA_OBSERVER_TESTS := $(PLUGINS_DIR)/empirica/tests/test_observer.py
EMPIRICA_OBSERVER_DISCOVERY_TESTS := $(PLUGINS_DIR)/empirica/tests/test_observer_discovery.py
EMPIRICA_OBSERVER_SERVER_TESTS := $(PLUGINS_DIR)/empirica/tests/test_observer_server.py
EMPIRICA_UI := $(PLUGINS_DIR)/empirica/ui
# The dev environment uv owns: pyproject.toml (dependency group `dev`: Hypothesis, jsonschema, mutmut with whatthepatch,
# ruff), uv.lock (exact hashed pins) and .python-version (a uv-managed interpreter), synced by `make dev-install`.
VENV := $(CURDIR)/.venv
DEV_PYTHON := $(VENV)/bin/python
# Once `make dev-install` has made it, the dev environment comes first on every recipe's PATH, so `python3` (and a
# child process that runs `python3`, such as a host bridge under test) is the locked interpreter, never whatever the
# system has. Real hosts launched by claude-dev/pi-dev get HOST_PATH instead. This is decided when make reads the
# Makefile, so on a fresh clone run `make dev-install` on its own before the checks, not in the same invocation.
# PYTHON is the absolute path, not `python3`: GNU Make 3.81 runs a recipe line without shell metacharacters by exec,
# and that lookup uses make's own PATH, not the exported one, so a bare `python3` there would miss .venv.
# The pinned command-line tools (`make tools-install`: adrs and actionlint, from scripts/tools.json, digest-checked) come next on the
# recipes' PATH once installed, so a check runs the pinned version rather than whatever the system has.
TOOLS_BIN := $(CURDIR)/.cache/tools/bin
ifneq ($(wildcard $(TOOLS_BIN)),)
export PATH := $(TOOLS_BIN):$(PATH)
endif
ifneq ($(wildcard $(DEV_PYTHON)),)
export PATH := $(VENV)/bin:$(PATH)
PYTHON ?= $(DEV_PYTHON)
endif
PYTHON ?= python3
EMPIRICA_OBSERVE := $(PLUGINS_DIR)/empirica/adapters/observer/cli.py
EMPIRICA_GIT_ADAPTER_TESTS := $(PLUGINS_DIR)/empirica/adapters/git/tests/test_git_artifact_repo.py
EMPIRICA_GIT_IO_BOOTSTRAP_TESTS := $(PLUGINS_DIR)/empirica/adapters/git/tests/test_git_io_bootstrap.py
EMPIRICA_GOVERNANCE_TESTS := $(PLUGINS_DIR)/empirica/tests/test_governance.py
EMPIRICA_IDENTITY_TESTS := $(PLUGINS_DIR)/empirica/tests/test_identity.py
EMPIRICA_HOST_RUNTIME_TESTS := $(PLUGINS_DIR)/empirica/tests/test_host_runtime.py
EMPIRICA_IDENTITY_PI_LEVEL_TESTS := $(PLUGINS_DIR)/empirica/tests/test_identity_pi_levels.py
EMPIRICA_ARCHITECTURE_TESTS := $(SCRIPTS)/tests/test_validate_empirica_architecture.py
METHODOLOGIST_MCP_TESTS := $(PLUGINS_DIR)/methodologist/adapters/mcp/tests/test_mcp_server.py
EMPIRICA_CLAUDE_ADAPTER_TESTS := $(PLUGINS_DIR)/empirica/adapters/claude/tests/test_claude_adapter.py
EMPIRICA_CLAUDE_ADAPTER_CONFORMANCE_TESTS := $(PLUGINS_DIR)/empirica/adapters/claude/tests/test_claude_adapter_conformance.py
METHODOLOGIST_CORE_TESTS := $(PLUGINS_DIR)/methodologist/tests/test_core.py
MARKETPLACE := .claude-plugin/marketplace.json

# All plugin manifests, discovered rather than listed — a new plugin is picked up automatically.
PLUGIN_MANIFESTS := $(wildcard $(PLUGINS_DIR)/*/.claude-plugin/plugin.json)
PLUGIN_NAMES := $(notdir $(patsubst %/.claude-plugin/plugin.json,%,$(PLUGIN_MANIFESTS)))

# Colours, suppressed when not a terminal so CI logs stay readable.
ifneq (,$(findstring xterm,$(TERM)))
  BOLD := $(shell tput bold)
  DIM := $(shell tput dim)
  RESET := $(shell tput sgr0)
else
  BOLD :=
  DIM :=
  RESET :=
endif

.PHONY: help
help: ## Show this help (generated from target descriptions)
	@printf '$(BOLD)siffran$(RESET) — Claude Code and Pi plugin collection\n\n'
	@printf '$(BOLD)Usage:$(RESET) make <target>\n\n'
	@awk 'BEGIN {FS = ":.*?## "} \
		/^## ---/ { printf "\n$(BOLD)%s$(RESET)\n", substr($$0, 8); next } \
		/^[a-zA-Z0-9_-]+:.*?## / { printf "  $(BOLD)%-18s$(RESET) %s\n", $$1, $$2 }' \
		$(MAKEFILE_LIST)
	@printf '\n$(DIM)Plugins: $(PLUGIN_NAMES)$(RESET)\n'

## --- Verify

# `check` is the fast deterministic contributor gate. Expensive filesystem/host-journey matrices
# live under the explicit integration targets below; installed-host qualification is operator-led
# and never runs automatically. `check-ci` omits Pi and UI unless the runner explicitly opts in.
#
# The fast suites are declared here, once. Each is a `check-<suite>` target that runs on its own;
# `check` hands the list to scripts/run_suites.py, which runs them in parallel (one log per suite,
# one status line each, the full log only for a failure). Each test module belongs to exactly one
# fast suite or to a named integration target (guarded by scripts/tests/test_suite_ownership.py).
# `make check JOBS=<n>` caps how many run at once; the scheduling rule is owned by doc/testing.md.
FAST_SUITES := static core evidence observer claude pi ui
CI_SUITES := static core evidence observer claude
ifeq ($(PI_CHECKS),1)
CI_SUITES += pi ui
endif
RUN_SUITES = $(PYTHON) $(SCRIPTS)/run_suites.py $(foreach s,$1,$(s)='$(MAKE) --no-print-directory check-$(s)')

.PHONY: check check-ci check-static check-core check-evidence check-observer check-claude check-pi check-ui pi-governance-dialog-golden

check-core check-observer check-claude check-pi \
empirica-bridge-composition-check empirica-core-integration empirica-v2-check \
empirica-host-integration empirica-governance-bridge-check: \
export EMPIRICA_SANDBOX_HOME := $(EMPIRICA_TEST_SANDBOX_HOME)
check: ## Fast contributor gate: every fast suite, scheduled by load (JOBS=<n> caps; see doc/testing.md)
	@$(call RUN_SUITES,$(FAST_SUITES))
	@printf '\n$(BOLD)Fast contributor checks passed.$(RESET)\n'

check-ci: ## Fast contributor gate except Pi and UI (PI_CHECKS=1 includes them), scheduled like check
	@if [ "$(PI_CHECKS)" != "1" ]; then printf '$(DIM)Pi and UI suites skipped in CI (PI_CHECKS=1 to include; they need Node)$(RESET)\n'; fi
	@$(call RUN_SUITES,$(CI_SUITES))
	@printf '\n$(BOLD)CI checks passed.$(RESET)\n'

check-static: lint validate docs-check adr-check empirica-runtime-check empirica-architecture-check empirica-architecture-unit-check contract-check empirica-docker-support-contract-check empirica-manifest-check obligations-check vendor-check activation-check empirica-claude-mcp-log-unit-check empirica-run-census-unit-check empirica-context-economy-unit-check claude-subagent-models-unit-check pi-canary-unit-check lifecycle-gates-unit-check ci-unit-check workflow-check pi-validator-unit-check skills-check suites-check ## Lint, manifests, skills, suite ownership, docs, ADRs, architecture validator and its tests, contracts, Docker support contract, vendor copies, activation, canary config, the standard-library runtime at the Python floor, CI path selection, pinned tools and the workflows
	@printf '$(BOLD)==> static suite ok$(RESET)\n'

check-core: empirica-author-view-golden empirica-governance-dialog-golden empirica-bridge-composition-check empirica-sandbox-check empirica-spike-plan-draft-check empirica-generic-spike-application-check empirica-docker-planner-check empirica-generic-staging-check empirica-generic-authority-check empirica-generic-qualification-check empirica-generic-harness-check empirica-generic-execution-check empirica-run4-check empirica-preflight-check dev-python ## Fast host-neutral contracts, malformed input, state, bridge, governance, composition, and generic sandbox boundaries
	@printf '$(BOLD)==> core suite$(RESET)\n'
	@$(PYTHON) lib/obligations/tests/test_obligations.py
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_FRESHNESS_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_SPIKE_PLAN_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_OBSERVATION_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_PROTOCOL_ISOLATION_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_LOCATION_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_PUBLIC_TOOLS_TESTS)
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q test_author_view
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(DEV_PYTHON) -m unittest -q test_json_schema
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q test_context_economy
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(DEV_PYTHON) -m unittest -q test_hitl_document
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(DEV_PYTHON) -m unittest -q test_evidence_document_binding
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_AUDIT_PROTOCOL_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_IDENTITY_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_HOST_RUNTIME_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_STATE_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_HITL_SIDECAR_TESTS)
	@cd $(PLUGINS_DIR)/empirica/tests/v2 && PYTHONPATH=..:../.. $(PYTHON) -m unittest -q test_activation_route_graph test_async_children test_audit test_blocker_projection test_budget_freeze_terminal
	@$(PYTHON) $(PLUGINS_DIR)/empirica/tests/test_stale_audit_retry.py
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q test_audit_retrieval
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q \
		test_d7_transactions.D7TransactionTests.test_real_generic_docker_harness_result_is_admitted_by_plan_spike_result \
		test_d7_transactions.D7TransactionTests.test_any_valid_input_order_binds_one_canonical_draft \
		test_d7_transactions.D7TransactionTests.test_overlapping_or_duplicate_root_inputs_are_invalid_before_any_docker_read
	@$(PYTHON) $(METHODOLOGIST_CORE_TESTS)
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q \
		test_governance.StartAdmissionTests \
		test_governance.GovernanceServiceTests.test_private_exact_replay_conflict_stale_cross_run_and_cas \
		test_governance.GovernanceServiceTests.test_configuration_amendment_makes_prior_decision_stale \
		test_governance.GovernanceServiceTests.test_host_ui_final_outcome_without_submission_conflicts \
		test_governance.GovernanceServiceTests.test_configure_run_schema_rejects_reviewer_field \
		test_governance.GovernanceServiceTests.test_auto_explicit_cannot_raise_ceiling_and_graph_does_not_change_digest \
		test_governance.GovernanceServiceTests.test_distinct_bound_audit_converges_with_raw_alias_provenance \
		test_governance.GovernanceServiceTests.test_same_class_reviewer_across_bedrock_spelling_is_blocked \
		test_governance.GovernanceServiceTests.test_mixed_covered_producers_are_blocked_and_research_does_not_supersede \
		test_governance.GovernanceServiceTests.test_failed_audit_names_audit_spawn_exhaustion_and_keeps_findings_visible \
		test_governance.GovernanceServiceTests.test_required_audit_with_exhausted_budget_names_audit_spawn_exhaustion \
		test_governance.GovernanceServiceTests.test_pending_audit_is_never_converted_to_exhaustion \
		test_governance.GovernanceServiceTests.test_graphless_configure_and_private_present_are_effect_free_blocks \
		test_governance.GovernanceServiceTests.test_bootstrap_graphless_convergence_is_preparation_not_human_wait \
		test_governance.GovernanceServiceTests.test_bootstrap_contract_examples_have_real_postconditions \
		test_governance.GovernanceServiceTests.test_bootstrap_terminal_run_has_no_preparation_actions \
		test_governance.GovernanceServiceTests.test_graph_change_does_not_revoke_configuration_approval \
		test_governance.GovernanceServiceTests.test_raw_submission_conflict_and_amendment_replay \
		test_governance.GovernanceServiceTests.test_configuration_is_proposal_only_and_freeze_preserves_approval \
		test_governance.GovernanceServiceTests.test_present_reservation_replay_final_binding_and_third_completion \
		test_governance.GovernanceServiceTests.test_dismiss_receipt_replay_and_graph_changes_do_not_reset_presentation_cap \
		test_governance.GovernanceServiceTests.test_F2_a_pending_raise_with_nothing_left_to_show_or_change_names_the_stop_alone \
		test_governance.GovernanceServiceTests.test_F2_a_pending_raise_with_one_revision_left_still_offers_the_change_after_three_showings \
		test_governance.GovernanceServiceTests.test_F2_a_pending_raise_with_nobody_to_ask_offers_a_revision_within_the_ceilings_and_the_stop \
		test_governance.GovernanceServiceTests.test_F2_a_pending_raise_with_nobody_to_ask_and_no_revision_left_names_the_stop_alone \
		test_governance.GovernanceServiceTests.test_F2_before_the_first_approval_nobody_to_ask_is_still_the_stop_alone \
		test_governance.GovernanceServiceTests.test_F1_a_deliberative_raise_with_no_ingress_names_the_stop_alone \
		test_governance.GovernanceServiceTests.test_F2_a_pending_raise_with_the_run_total_spent_and_a_revision_left_offers_the_change_and_the_stop \
		test_governance.GovernanceServiceTests.test_F2_a_pending_raise_with_the_run_total_spent_and_no_revision_left_names_the_stop_alone

check-evidence: dev-python ## Fast evidence rules: citations, confirmation, scenarios, A1 boundaries, home isolation, host adapter contracts
	@printf '$(BOLD)==> evidence suite$(RESET)\n'
	@$(PYTHON) $(EMPIRICA_CITATION_TESTS)
	@cd $(PLUGINS_DIR)/empirica/tests/v2 && PYTHONPATH=..:../.. $(PYTHON) -m unittest -q test_evidence_confirmation test_evidence_freshness test_evidence_hosts test_evidence_scenarios test_evidence_write_first test_a1_boundaries test_home_isolation test_public_host_path

check-observer: dev-python ## Fast observer store, projection and server tests; its cost by operation counts at n and 2n; the stateful observer = core machine (Hypothesis, fixed seed)
	@printf '$(BOLD)==> observer suite$(RESET)\n'
	@# Four processes side by side (the filesystem cases mostly wait on git); the suite fails if any of them does.
	@cd $(PLUGINS_DIR)/empirica/tests/v2 && { \
		PYTHONPATH=..:../..:../../../../scripts $(PYTHON) -m unittest -q test_observer_fs test_observer_complexity & fs=$$!; \
		PYTHONPATH=..:../..:../../../../scripts $(PYTHON) -m unittest -q test_observer_agreement test_timeline test_observer_facts test_observer_incremental & facts=$$!; \
		PYTHONPATH=..:../..:../../../../scripts $(DEV_PYTHON) -m unittest -q test_observer_stateful & machine=$$!; \
		$(PYTHON) $(CURDIR)/$(EMPIRICA_OBSERVER_TESTS) && $(PYTHON) $(CURDIR)/$(EMPIRICA_OBSERVER_SERVER_TESTS) && \
		$(PYTHON) $(CURDIR)/$(EMPIRICA_OBSERVER_DISCOVERY_TESTS); obs=$$?; \
		wait $$fs; f=$$?; wait $$facts; g=$$?; wait $$machine; m=$$?; \
		[ $$obs -eq 0 ] && [ $$f -eq 0 ] && [ $$g -eq 0 ] && [ $$m -eq 0 ]; }

.PHONY: observer-deep ui-deps dev-python
observer-deep: dev-python ## The stateful observer = core machine with its deeper bounded profile (verify only; fixed seed, no database)
	@cd $(PLUGINS_DIR)/empirica/tests/v2 && EMPIRICA_STATEFUL_PROFILE=deep \
		PYTHONPATH=..:../..:../../../../scripts $(DEV_PYTHON) -m unittest -q test_observer_stateful.ObserverEqualsCoreTests

.PHONY: observer-smoke
observer-smoke: ## One timed smoke run of the observer at the realistic size (1,000 runs on the filesystem store, served with the background indexer): the contract's budgets (in make verify; what a pass costs is counted in check-observer)
	@printf '$(BOLD)==> observer smoke run at 1,000 runs$(RESET)\n'
	@cd $(PLUGINS_DIR)/empirica/tests/v2 && PYTHONPATH=.:..:../..:../../../../scripts $(PYTHON) -m unittest -v test_observer_smoke

check-claude: methodologist-mcp-check dev-python ## Fast Claude payload, lifecycle translation, fail-closed adapter, and Methodologist MCP tests
	@printf '$(BOLD)==> claude suite$(RESET)\n'
	@$(PYTHON) $(EMPIRICA_CLAUDE_ADAPTER_TESTS)
	@$(MAKE) --no-print-directory empirica-governance-host-check ARGS='-k host_owned'
	@$(MAKE) --no-print-directory empirica-activation-lifecycle-check ARGS='-k test_post_model_switch_updates_read_only_context_without_revoking_approval'
	@$(MAKE) --no-print-directory empirica-activation-lifecycle-check ARGS='-k ClaudeAuditorAliasTests'
	@$(MAKE) --no-print-directory empirica-activation-lifecycle-check ARGS='-k PreflightGateTests'

check-pi: dev-python pi-governance-dialog-golden pi-bundle-check methodologist-pi-check empirica-pi-check pi-auditor-resolution-unit-check empirica-identity-pi-levels-check empirica-pi-private-bridge-check ## Fast Pi package, type, unit, guard, and bounded bridge tests — needs Node
	@printf '$(BOLD)==> pi suite ok$(RESET)\n'

check-ui: ui-deps ## Fast observer-UI checks: every Vitest unit test (client, filters, layout, conventions, the elements and the page in happy-dom, properties over schema-derived rows and sheets, fixed fast-check seed; no watch, no coverage) and the audit — needs Node and make ui-install
	@printf '$(BOLD)==> ui suite$(RESET)\n'
	@cd $(EMPIRICA_UI) && node_modules/.bin/vitest run
	@cd $(EMPIRICA_UI) && node scripts/audit.mjs
	@printf '$(BOLD)==> ui suite ok$(RESET)\n'

pi-governance-dialog-golden: node_modules ## Check Pi governance screen goldens (UPDATE=1 regenerates)
	@if [ "$(UPDATE)" = "1" ]; then \
		node --experimental-strip-types $(SCRIPTS)/gen_pi_governance_dialog_golden.ts; \
	else \
		node --experimental-strip-types $(SCRIPTS)/gen_pi_governance_dialog_golden.ts --check; \
	fi

.PHONY: empirica-governance-check empirica-core-integration empirica-host-integration empirica-governance-host-check empirica-governance-service-check
empirica-governance-service-check: ## Check real-service governance transitions (ARGS="-k test_name" selects cases)
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q test_governance $(ARGS)

empirica-governance-host-check: ## Check real-service Claude form mediation (ARGS="-k test_name" selects cases)
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q test_governance_hosts $(ARGS)

empirica-governance-check: ## Diagnose full real-service governance CAS, replay, consent, and host flows
	@$(PYTHON) $(EMPIRICA_GOVERNANCE_TESTS)
	@$(PYTHON) $(PLUGINS_DIR)/empirica/tests/test_governance_hosts.py

.PHONY: empirica-transaction-check empirica-git-check empirica-run4-check empirica-bridge-composition-check
empirica-bridge-composition-check: ## Check shared production Docker composition and fail-closed authority degradation without Docker
	@$(PYTHON) $(EMPIRICA_BRIDGE_V2_TESTS)

empirica-run4-check: ## Check exact run/4 binding, v6 closed public backend projection, and non-run/4 rejection
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q test_run4_binding test_d6_strict_v2

empirica-git-check: ## Check Git artifact integrity, concurrency, and bounded bootstrap process counts
	@$(PYTHON) $(EMPIRICA_GIT_ADAPTER_TESTS)
	@$(PYTHON) $(EMPIRICA_GIT_IO_BOOTSTRAP_TESTS)

empirica-transaction-check: ## Check transaction/projection invariants (ARGS="-k test_name" selects cases)
	@cd $(PLUGINS_DIR)/empirica/tests && PYTHONPATH=.. $(PYTHON) -m unittest -q \
		test_d7_transactions test_projection_conformance $(ARGS)

empirica-core-integration: ## Diagnose governance, persistence, transaction, retry, and v2 behavior
	@$(MAKE) --no-print-directory empirica-governance-check
	@$(PYTHON) $(EMPIRICA_D6_STRICT_TESTS)
	@$(MAKE) --no-print-directory empirica-transaction-check
	@$(MAKE) --no-print-directory empirica-git-check
	@$(MAKE) --no-print-directory empirica-bridge-composition-check
	@$(PYTHON) $(PLUGINS_DIR)/empirica/tests/test_stale_audit_retry.py
	@$(MAKE) empirica-v2-check

.PHONY: empirica-v2-check
empirica-v2-check: dev-python ## Diagnose v2 behavior with unittest discovery (the observer smoke run opts out; ARGS="-k test_name" selects a regression)
	@cd $(PLUGINS_DIR)/empirica/tests/v2 && PYTHONPATH=..:../..:../../../../scripts $(DEV_PYTHON) -m unittest discover -v -p 'test_*.py' $(ARGS)

.PHONY: empirica-activation-lifecycle-check
empirica-activation-lifecycle-check: ## Check isolated Claude hook lifecycle (ARGS="-k test_name" selects cases)
	@$(PYTHON) $(EMPIRICA_ACTIVATION_TESTS) $(ARGS)

empirica-host-integration: empirica-activation-lifecycle-check empirica-governance-bridge-check ## Diagnose simulated Claude/Pi lifecycle conformance
	@$(PYTHON) $(EMPIRICA_CLAUDE_ADAPTER_CONFORMANCE_TESTS)

.PHONY: test
test: check ## Alias for the complete fast contributor gate, including validator unit tests

.PHONY: lint
lint: ## Lint Python hooks, tests, and scripts (ruff, rules from pyproject.toml: the locked one in .venv after make dev-install, else ruff on PATH; fails when ruff is missing unless EMPIRICA_ALLOW_SKIP=1)
	@printf '$(BOLD)==> lint$(RESET)\n'
	@if command -v ruff >/dev/null 2>&1; then \
		ruff check $(PLUGINS_DIR) lib $(SCRIPTS); \
	elif [ "$${EMPIRICA_ALLOW_SKIP:-}" = 1 ]; then \
		printf '$(DIM)note: ruff not installed — lint explicitly skipped (EMPIRICA_ALLOW_SKIP=1)$(RESET)\n'; \
	else \
		printf 'error: ruff not installed (install it, or set EMPIRICA_ALLOW_SKIP=1 to skip lint explicitly)\n' >&2; exit 1; \
	fi

.PHONY: fmt
fmt: ## Auto-fix what the linter can fix
	@printf '$(BOLD)==> fmt$(RESET)\n'
	@if command -v ruff >/dev/null 2>&1; then \
		ruff check --fix $(PLUGINS_DIR) lib $(SCRIPTS); \
	else \
		printf '$(DIM)ruff not installed — nothing to do$(RESET)\n'; \
	fi

.PHONY: validate
validate: ## Validate marketplace + plugin manifests (JSON, semver, cross-references), the LICENSE, the manifests' licence and the vendored licence texts (with negative controls)
	@printf '$(BOLD)==> manifests$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_manifests.py
	@if [ -f $(PLUGINS_DIR)/methodologist/scripts/validate.py ]; then \
		$(PYTHON) $(PLUGINS_DIR)/methodologist/scripts/validate.py \
			$(PLUGINS_DIR)/methodologist/skills/think; \
	fi
	@printf '$(BOLD)==> licence$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_licence.py
	@$(PYTHON) $(SCRIPTS)/tests/test_validate_licence.py

.PHONY: adr-check
adr-check: ## Check ADR link health and numbering (adrs doctor; fails when adrs is missing unless EMPIRICA_ALLOW_SKIP=1)
	@printf '$(BOLD)==> ADRs$(RESET)\n'
	@if command -v adrs >/dev/null 2>&1; then \
		adrs --ng doctor; \
	elif [ "$${EMPIRICA_ALLOW_SKIP:-}" = 1 ]; then \
		printf '$(DIM)note: adrs not installed — ADR check explicitly skipped (EMPIRICA_ALLOW_SKIP=1)$(RESET)\n'; \
	else \
		printf 'error: adrs not installed (install it, or set EMPIRICA_ALLOW_SKIP=1 to skip the ADR check explicitly)\n' >&2; exit 1; \
	fi

.PHONY: contract-check contract-fixtures contract-schemas contract-schema-generator-unit-check registry-doc empirica-docker-support-contract-check empirica-spike-limits empirica-manifest-check
contract-fixtures: ## Regenerate the Empirica wire-fixture fields (contracts/empirica/v2/fixtures, from the real service), and the observer fixtures from build_store's FIXTURE_SCENARIOS through the real service and observer, into contracts/empirica-ui-view/v1/fixtures and its byte copy plugins/empirica/vendor/contracts/empirica-ui-view/v1/fixtures (the built-in demo)
	@$(PYTHON) $(SCRIPTS)/regen_contract_fixtures.py
	@$(PYTHON) $(SCRIPTS)/regen_ui_view_fixtures.py

registry-doc: ## Rewrite the generated data regions of doc/design/empirica-host-boundary-registry.md from host-boundaries.json (contract-check fails on drift)
	@$(PYTHON) $(SCRIPTS)/registry_doc.py

contract-schemas: ## Regenerate shared Empirica schema definitions and local embeddings
	@$(PYTHON) $(SCRIPTS)/sync_schema_defs.py

contract-schema-generator-unit-check: ## Check shared-schema drift, near-match, collision, and stale-definition handling
	@$(PYTHON) -m unittest -q $(SCRIPTS)/tests/test_sync_schema_defs.py

empirica-docker-support-contract-check: dev-python ## Validate the current-only normative Docker spike support contract, its emitted refusal codes, and the public evidence/spike/limits clause against the code constants
	@$(DEV_PYTHON) scripts/validate_docker_spike_contract.py
	@$(DEV_PYTHON) -m unittest -q scripts/tests/test_validate_docker_spike_contract.py

empirica-manifest-check: ## Check that the implementation manifest (IMPLEMENTATION_SOURCE_PATHS) equals the import closure of its declared roots (doc/testing.md), and test the check against seeded trees
	@$(PYTHON) -m unittest -q scripts/tests/test_check_implementation_manifest.py
	@$(PYTHON) $(SCRIPTS)/check_implementation_manifest.py

empirica-spike-limits: dev-python ## Rewrite the public-contract evidence/spike/limits clause from the code constants (then make vendor-contracts)
	@$(DEV_PYTHON) scripts/validate_docker_spike_contract.py --write-limits

contract-check: dev-python ## Validate schemas, shared definitions, wire fixtures and conformance; the observer fixtures: both copies byte-equal, no drift from a regeneration, the UI-view validator, the schema-derived generator (every declared enum value producible), and the contract id equal to its folder
	@printf '$(BOLD)==> contracts$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/sync_schema_defs.py --check
	@$(MAKE) --no-print-directory contract-schema-generator-unit-check
	@$(PYTHON) $(SCRIPTS)/regen_contract_fixtures.py --check
	@$(PYTHON) $(SCRIPTS)/validate_contracts.py
	@$(PYTHON) $(SCRIPTS)/regen_ui_view_fixtures.py --check
	@$(PYTHON) $(SCRIPTS)/validate_ui_view.py
	@$(PYTHON) -m unittest -q $(SCRIPTS)/tests/test_validate_ui_view.py
	@$(DEV_PYTHON) -m unittest -q $(SCRIPTS)/tests/test_ui_view_generators.py
	@$(PYTHON) $(SCRIPTS)/tests/test_stored_contract_digest.py
	@$(PYTHON) $(SCRIPTS)/tests/test_contract_label.py
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) -c 'import adapters.public_tools'

.PHONY: obligations-check
obligations-check: ## Validate obligation schemas and substrate-neutral fixtures
	@printf '$(BOLD)==> obligations$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_obligations.py

.PHONY: vendor-check
vendor-check: ## Verify Empirica's obligation and runtime-contract vendor copies
	@printf '$(BOLD)==> Empirica vendor copies$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/check_vendor.py
	@$(PYTHON) $(SCRIPTS)/check_contract_vendor.py

.PHONY: activation-check
.PHONY: empirica-runtime-check
empirica-runtime-check: ## Check the runtime starts on the host python3 (BASE_PYTHON) and on a Python at the floor (FLOOR_PYTHON: stock macOS /usr/bin/python3 or a uv-managed one, found by version) with the standard library only: every module imports, every import is stdlib, every entry point starts, and below the floor one line says why (fails without a floor interpreter unless EMPIRICA_ALLOW_SKIP=1; `uv python install` the floor version to get one)
	@printf '$(BOLD)==> empirica runtime: standard library only, at the Python floor$(RESET)\n'
	@if [ -z "$(BASE_PYTHON)" ]; then \
		printf 'error: no python3 on PATH (the host interpreter the runtime check runs on; set BASE_PYTHON=)\n' >&2; exit 1; fi
	@if [ -n "$(FLOOR_PYTHON)" ]; then \
		"$(BASE_PYTHON)" $(SCRIPTS)/check_runtime_python.py --require-floor "$(BASE_PYTHON)" "$(FLOOR_PYTHON)"; \
	elif [ "$${EMPIRICA_ALLOW_SKIP:-}" = 1 ]; then \
		printf '$(DIM)note: no Python $(FLOOR_VERSION) found — floor explicitly skipped (EMPIRICA_ALLOW_SKIP=1)$(RESET)\n'; \
		"$(BASE_PYTHON)" $(SCRIPTS)/check_runtime_python.py "$(BASE_PYTHON)"; \
	else \
		printf 'error: no Python $(FLOOR_VERSION) found: neither /usr/bin/python3 nor a uv-managed one is that version (run `uv python install $(FLOOR_VERSION)`, give FLOOR_PYTHON=, or set EMPIRICA_ALLOW_SKIP=1 to skip the floor explicitly)\n' >&2; exit 1; \
	fi
	@"$(BASE_PYTHON)" $(SCRIPTS)/tests/test_check_runtime_python.py

.PHONY: floor-python-install
floor-python-install: ## Install a uv-managed Python at the runtime floor (FLOOR_VERSION, from PYTHON_FLOOR) for empirica-runtime-check, unless /usr/bin/python3 or uv already has one (stock macOS does); run it on its own, before the checks
	@if [ -n "$(FLOOR_PYTHON)" ]; then printf 'Python $(FLOOR_VERSION) found: %s\n' "$(FLOOR_PYTHON)"; \
	else uv python install $(FLOOR_VERSION); fi

activation-check: ## Verify Empirica runtime isolation and thin Claude hook activation
	@printf '$(BOLD)==> empirica activation$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_empirica_activation.py
	@$(PYTHON) $(SCRIPTS)/tests/test_validate_empirica_activation.py

# The Python dev tools. `dev-install` is an install step: it runs with the real HOME (the user's uv may be a firewall shim
# that reads its configuration there). The checks only require it (`dev-python`): they never install.
.PHONY: dev-install dev-python tools-install
dev-install: ## Install the dev Python (.python-version, uv-managed) and the locked dev tools (pyproject.toml group dev, uv.lock: Hypothesis, jsonschema, mutmut with whatthepatch, ruff) into the gitignored .venv with uv, then the pinned command-line tools (make tools-install)
	@printf '$(BOLD)==> syncing the dev environment into .venv (uv)$(RESET)\n'
	@UV_PROJECT_ENVIRONMENT=$(VENV) uv sync --quiet --locked
	@touch $(VENV)/installed
	@$(MAKE) --no-print-directory tools-install

tools-install: ## Install the pinned command-line tools the static checks run (scripts/tools.json: adrs, actionlint; one version and SHA-256 per platform, checked before extraction) into the gitignored .cache/tools/bin, first on every recipe's PATH from then on; fetches with curl, a second run fetches nothing
	@printf '$(BOLD)==> pinned command-line tools into .cache/tools/bin$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/install_tools.py

ui-deps:
	@if [ ! -d $(EMPIRICA_UI)/node_modules/fast-check ] || [ ! -x $(EMPIRICA_UI)/node_modules/.bin/vitest ]; then \
		printf 'the pinned UI dev tools are missing: run make ui-install\n' >&2; exit 1; fi

dev-python:
	@if [ ! -f $(VENV)/installed ] || [ uv.lock -nt $(VENV)/installed ] || [ .python-version -nt $(VENV)/installed ]; then \
		printf 'the dev environment is missing or older than uv.lock or .python-version: run make dev-install\n' >&2; exit 1; fi

# devDependencies (typescript, @types/node, and pi-subagents as a unit-test fixture only — never a
# runtime provisioned by this checkout) that turn the Pi adapter typecheck
# from a skipped note into an enforced gate. Rebuilt when the lockfile changes;
# Missing npm does not imply a successful typecheck: the validator fails without tsc unless
# EMPIRICA_ALLOW_SKIP=1 explicitly acknowledges a partial check.
node_modules: package-lock.json
	@if command -v npm >/dev/null 2>&1; then \
		printf '$(BOLD)==> installing pi devDependencies (npm ci)$(RESET)\n'; \
		npm ci --no-audit --no-fund; \
		touch node_modules; \
	else \
		printf '$(DIM)npm not installed — skipping devDependency install (typecheck will be skipped)$(RESET)\n'; \
	fi

.PHONY: methodologist-pi-check
methodologist-pi-check: node_modules ## Validate the Methodologist Pi adapter package (static always; typecheck + tests if node present)
	@printf '$(BOLD)==> methodologist Pi adapter$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_pi_adapter.py plugins/methodologist

.PHONY: methodologist-mcp-check
methodologist-mcp-check: ## Test the Methodologist MCP server Claude Code starts from .mcp.json (stdio JSON-RPC to the methodologist/v1 bridge)
	@printf '$(BOLD)==> methodologist MCP server$(RESET)\n'
	@$(PYTHON) $(METHODOLOGIST_MCP_TESTS)

.PHONY: pi-bundle-check
pi-bundle-check: node_modules ## Validate repository-root Pi package composition without rerunning adapter tests
	@printf '$(BOLD)==> Pi bundle$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_pi_adapter.py . --package-only

.PHONY: empirica-pi-check empirica-author-view-golden empirica-governance-dialog-golden empirica-pi-private-bridge-check

empirica-pi-private-bridge-check: ## Check the Pi private bridge binds the written configuration document (write-first, one writer, no text across the transport)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_PI_PRIVATE_BRIDGE_TESTS)

empirica-pi-check: node_modules empirica-author-view-golden ## Validate the Empirica Pi adapter package (static + bridge smoke always; typecheck + tests if node present)
	@printf '$(BOLD)==> empirica Pi adapter$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_pi_adapter.py plugins/empirica/adapters/pi

empirica-governance-dialog-golden: ## Check Claude governance dialog golden fixtures (UPDATE=1 regenerates)
	@if [ "$(UPDATE)" = "1" ]; then \
		$(PYTHON) $(SCRIPTS)/gen_governance_dialog_golden.py; \
	else \
		$(PYTHON) $(SCRIPTS)/gen_governance_dialog_golden.py --check; \
	fi

empirica-author-view-golden: ## Check author-view golden fixtures (UPDATE=1 regenerates from Python)
	@if [ "$(UPDATE)" = "1" ]; then \
		$(PYTHON) $(SCRIPTS)/gen_author_view_golden.py; \
	else \
		$(PYTHON) $(SCRIPTS)/gen_author_view_golden.py --check; \
	fi

.PHONY: empirica-governance-bridge-check
empirica-governance-bridge-check: node_modules ## Check Pi governance through the real private Python service (scripted UI, no native host)
	@$(PYTHON) $(SCRIPTS)/validate_pi_adapter.py plugins/empirica/adapters/pi --test-file live-bridge.test.ts

.PHONY: empirica-governance-ui-check empirica-pi-typecheck pi-validator-unit-check
empirica-governance-ui-check: node_modules ## Typecheck and run fast governance dialog edge-case regressions
	@$(PYTHON) $(SCRIPTS)/validate_pi_adapter.py plugins/empirica/adapters/pi --test-file governance-ui-unit.test.ts

empirica-pi-typecheck: node_modules ## Validate and typecheck the Empirica Pi adapter without running tests
	@$(PYTHON) $(SCRIPTS)/validate_pi_adapter.py plugins/empirica/adapters/pi --typecheck-only

pi-validator-unit-check: ## Test Pi validator test selection and bounded async test invocation
	@$(PYTHON) $(SCRIPTS)/tests/test_validate_pi_adapter.py

# Which auditor file does pi-subagents resolve for a project? Agents are keyed by name and the
# runtime's own precedence picks the file (at 0.75 a project agent wins over a user-level one); when it
# is not the packaged auditor the adapter blocks audits as "package identity was shadowed".
# Read-only; run before any Pi qualification.
.PHONY: empirica-pi-auditor-resolution pi-auditor-resolution-unit-check pi-subagents-inventory pi-preflight-fixture
empirica-pi-auditor-resolution: node_modules ## Report the effective Pi auditor file for DIR (default: here); STRICT=1 fails when shadowed; PACKAGE_ROOT= (installed pi-subagents, default: the devDependency) and SETTINGS= (a settings.json, default: ~/.pi/agent)
	@node $(SCRIPTS)/pi_auditor_resolution.mjs --project "$(or $(DIR),$(CURDIR))" $(if $(PACKAGE_ROOT),--package-root "$(PACKAGE_ROOT)") $(if $(SETTINGS),--settings "$(SETTINGS)") $(if $(filter 1,$(STRICT)),--require-candidate)

pi-auditor-resolution-unit-check: node_modules ## Test the Pi auditor resolution, real preflight admission, and the reviewed pi-subagents inventories in an isolated HOME (includes negative controls)
	@node --test $(SCRIPTS)/tests/pi_auditor_resolution.test.mjs $(SCRIPTS)/tests/pi_auditor_preflight.test.mjs $(SCRIPTS)/tests/pi_subagents_inventory.test.mjs $(SCRIPTS)/tests/empirica_subagents_matrix.test.mjs $(SCRIPTS)/tests/pi_api_typecheck.test.mjs $(SCRIPTS)/tests/npm_fetch.test.mjs

# Integration diagnostics (network: npm). Each proves that checked-in evidence still describes the exact
# package the registry serves; both are prerequisites of `release-check`, neither runs in `check`.
.PHONY: empirica-subagents-matrix empirica-subagents-matrix-update empirica-pi-api-typecheck
empirica-subagents-matrix: node_modules ## Integration: for each reviewed pi-subagents version, check inventory, launch schema, preflight fixture and classifier against the registry package (one JSON line per version; TMPDIR/empirica-subagents-matrix)
	@node --experimental-strip-types $(SCRIPTS)/empirica_subagents_matrix.mjs

empirica-subagents-matrix-update: node_modules ## List pi-subagents releases newer than the newest reviewed and print the exact review commands (promotes nothing)
	@node --experimental-strip-types $(SCRIPTS)/empirica_subagents_matrix.mjs --update

empirica-pi-api-typecheck: node_modules ## Integration: typecheck every Pi adapter mirror (Empirica and Methodologist) against Pi's declarations at each listed Pi version (fetched with npm pack)
	@node $(SCRIPTS)/pi_api_typecheck.mjs

pi-subagents-inventory: node_modules ## Regenerate the reviewed inventory of the pi-subagents at PACKAGE_ROOT (default: the devDependency) into adapters/pi/compat/
	@node $(SCRIPTS)/gen_pi_subagents_inventory.mjs --package-root "$(or $(PACKAGE_ROOT),$(CURDIR)/node_modules/pi-subagents)"

pi-preflight-fixture: node_modules ## Re-capture the real preflight fixture of the pi-subagents at PACKAGE_ROOT (default: the devDependency)
	@node $(SCRIPTS)/capture_pi_preflight_fixture.mjs --package-root "$(or $(PACKAGE_ROOT),$(CURDIR)/node_modules/pi-subagents)"

# Empirica target-state architecture validator. Structural-only: ownership/dependency
# direction, subtraction (forbidden files/symbols/fields/actions/protocols), thin hooks,
# public-contract/profile alignment, and Make lifecycle. ADR 0060 composes this target into
# check-static/check/check-ci. Line count is not a rule.
# Pass ARGS=--self-test to run the committed synthetic suite (GREEN) instead of validating the repo.
.PHONY: empirica-architecture-check
empirica-architecture-check: ## validate Empirica target ownership, dependencies, and subtraction
	@printf '$(BOLD)==> empirica architecture$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/validate_empirica_architecture.py $(ARGS)

.PHONY: empirica-architecture-unit-check
empirica-architecture-unit-check: ## Test the architecture validator against synthetic trees (same suite as --self-test)
	@$(PYTHON) $(EMPIRICA_ARCHITECTURE_TESTS)

.PHONY: empirica-identity-pi-levels-check
empirica-identity-pi-levels-check: ## Check the identity policy strips exactly the contract's thinking levels (shared fixture cases; no Node needed)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_IDENTITY_PI_LEVEL_TESTS)

.PHONY: empirica-claude-mcp-log-unit-check
empirica-claude-mcp-log-unit-check: ## Test native Claude MCP admission-log verification
	@printf '$(BOLD)==> Claude MCP admission-log unit checks$(RESET)\n'
	@$(PYTHON) $(EMPIRICA_CLAUDE_MCP_LOG_TESTS)

.PHONY: empirica-run-census-unit-check
empirica-run-census-unit-check: ## Test the read-only Empirica run-state census (fixed layout, no writes)
	@$(PYTHON) $(EMPIRICA_RUN_CENSUS_TESTS)

.PHONY: empirica-context-economy-unit-check
empirica-context-economy-unit-check: ## Test the model-visible context-economy counter (fixed layout, no writes)
	@$(PYTHON) $(EMPIRICA_CONTEXT_ECONOMY_TESTS)

.PHONY: empirica-context-economy-report
empirica-context-economy-report: ## Count model-visible Empirica context from a transcript slice: FILE=... [MAX=chars]
	@test -n "$(FILE)" || { printf 'FILE is required (newline-delimited Empirica tool results)\n' >&2; exit 2; }
	@$(PYTHON) $(SCRIPTS)/empirica_context_economy.py "$(FILE)" $(if $(MAX),--max-chars $(MAX),)

.PHONY: claude-subagent-models-unit-check
claude-subagent-models-unit-check: ## Test the requested-vs-served Claude subagent model report (fixed layout, no writes)
	@$(PYTHON) $(CLAUDE_SUBAGENT_MODEL_TESTS)

.PHONY: empirica-claude-mcp-log-check
empirica-claude-mcp-log-check: ## Verify one native Claude MCP log: LOG=... [ARGS="--expected-version ... --require-call ..."]
	@test -n "$(LOG)" || { printf 'LOG is required\n' >&2; exit 2; }
	@$(PYTHON) $(SCRIPTS)/check_claude_mcp_log.py "$(LOG)" $(ARGS)

.PHONY: pi-canary-unit-check
pi-canary-unit-check: ## Test that the dogfood settings and canary recipes never provision or suppress a pi-subagents runtime
	@printf '$(BOLD)==> Pi dogfood runtime boundary$(RESET)\n'
	@$(PYTHON) $(PI_CANARY_TESTS)

.PHONY: lifecycle-gates-unit-check
lifecycle-gates-unit-check: ## Test through make that lint and adr-check fail without their tool unless EMPIRICA_ALLOW_SKIP=1, and that release-check claims only automated checks (fake tools, no installs)
	@printf '$(BOLD)==> lifecycle gates$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/tests/test_lifecycle_gates.py

# GitHub Actions (.github/workflows, doc/testing.md "Continuous integration"). The PR workflow's first job pipes the
# changed paths into ci-paths and appends its output to $GITHUB_OUTPUT, so stdout carries only the job lines.
.PHONY: ci-paths ci-unit-check workflow-check
ci-paths: ## Name the extra CI jobs a change needs (platforms, pi, ui, docker): changed paths on stdin, one `job=true|false` line each; an unknown path fails closed to the code jobs, no paths (or ALL=1) to every job
	@$(PYTHON) $(SCRIPTS)/ci_paths.py $(if $(ALL),--all)

ci-unit-check: ## Test the CI path classifier (fail-closed rules, the exact make ci-paths output), the pinned tool installer (digest before extraction, closed manifest; no network) and the workflow validator (each rule against a seeded tree)
	@printf '$(BOLD)==> CI paths and pinned tools$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/tests/test_ci_paths.py
	@$(PYTHON) $(SCRIPTS)/tests/test_install_tools.py
	@$(PYTHON) $(SCRIPTS)/tests/test_check_workflows.py

workflow-check: ## Check .github: scripts/check_workflows.py (remote actions pinned to a commit, every `make` target and .github/scripts file a step runs exists, permissions and job time limits declared), then actionlint (pinned, make tools-install; shellcheck and pyflakes off, so the verdict does not depend on what else is installed; fails when actionlint is missing unless EMPIRICA_ALLOW_SKIP=1)
	@printf '$(BOLD)==> workflows$(RESET)\n'
	@$(PYTHON) $(SCRIPTS)/check_workflows.py
	@if command -v actionlint >/dev/null 2>&1; then \
		actionlint -shellcheck= -pyflakes=; \
	elif [ "$${EMPIRICA_ALLOW_SKIP:-}" = 1 ]; then \
		printf '$(DIM)note: actionlint not installed — workflow lint explicitly skipped (EMPIRICA_ALLOW_SKIP=1)$(RESET)\n'; \
	else \
		printf 'error: actionlint not installed (run make tools-install, or set EMPIRICA_ALLOW_SKIP=1 to skip the workflow lint explicitly)\n' >&2; exit 1; \
	fi

## --- Qualify

.PHONY: empirica-sandbox-check empirica-spike-plan-draft-check empirica-generic-spike-application-check empirica-docker-fixtures empirica-docker-planner-check empirica-generic-staging-check empirica-generic-authority-check empirica-generic-qualification-check generic-docker-qualify-candidate generic-docker-install-candidate empirica-generic-harness-check empirica-generic-execution-check

empirica-sandbox-check: ## Test generic workspace capture, subprocess, scaffolding, lock, and implementation-identity primitives without Docker
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_SANDBOX_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_WORKSPACE_ADAPTER_TESTS)

empirica-spike-plan-draft-check: ## Test closed generic author drafts and pure server-fact sealing
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_SPIKE_PLAN_DRAFT_TESTS)

empirica-generic-spike-application-check: ## Test one-basis generic capture and internal generic harness ports
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_SPIKE_APPLICATION_TESTS)

empirica-docker-fixtures: ## Regenerate independent Docker Engine/Desktop semantic fixtures (CHECK=1 verifies)
	@$(PYTHON) $(SCRIPTS)/generate_generic_docker_fixtures.py $(if $(CHECK),--check,)

empirica-docker-planner-check: ## Test pure generic Docker operation compilation and semantic admission without Docker or host effects
	@$(PYTHON) $(SCRIPTS)/generate_generic_docker_fixtures.py --check
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(EMPIRICA_DOCKER_PLANNER_TESTS)

empirica-generic-staging-check: ## Test secure generic snapshot materialization and no-follow revalidation
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_STAGING_TESTS)

empirica-generic-authority-check: ## Test passive Docker capability authority, record binding, and local image resolution
	@$(PYTHON) $(SCRIPTS)/generate_generic_docker_fixtures.py --check
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_AUTHORITY_TESTS)

empirica-generic-qualification-check: ## Test five-probe candidate qualification and explicit installation without Docker or publication
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_QUALIFICATION_TESTS)

generic-docker-qualify-candidate: ## QUALIFY ONLY: write a private candidate with PROFILE= IMAGE= DOCKER= OUT= WORK=; OUT= must not exist and its parent must already be your own mode-0700 directory (checked when the candidate is written, after the probes); never installs authority
	@test -n "$(PROFILE)" -a -n "$(IMAGE)" -a -n "$(DOCKER)" -a -n "$(OUT)" -a -n "$(WORK)" || { echo 'PROFILE, IMAGE, DOCKER, OUT, and WORK are required' >&2; exit 2; }
	@$(PYTHON) $(SCRIPTS)/generic_docker_qualify.py --profile "$(PROFILE)" --image "$(IMAGE)" --docker "$(DOCKER)" --output "$(OUT)" --work-root "$(WORK)"

generic-docker-install-candidate: ## EXPLICIT INSTALL: validate/publish CANDIDATE= for PROFILE= into SANDBOX_HOME=; never qualifies or acquires images
	@test -n "$(PROFILE)" -a -n "$(CANDIDATE)" -a -n "$(SANDBOX_HOME)" || { echo 'PROFILE, CANDIDATE, and SANDBOX_HOME are required' >&2; exit 2; }
	@$(PYTHON) $(SCRIPTS)/generic_docker_install.py --profile "$(PROFILE)" --candidate "$(CANDIDATE)" --sandbox-home "$(SANDBOX_HOME)"

# The Linux evidence the Docker qualification workflow uploads, and the same run on any machine: every step is one of
# the operator targets above, in a new directory, so an installed authority (~/.empirica-plugin) is never read or
# written. The first refusal stops the run; its one JSON line (the reason) is kept in DIR like every other output.
GENERIC_DOCKER_PROFILES := docker-isolated-v1 docker-networked-v1
.PHONY: generic-docker-evidence
generic-docker-evidence: ## SCRATCH QUALIFICATION: qualify both profiles (IMAGE=, default alpine:3, already local; DOCKER= the absolute CLI) into a new DIR= (created mode 0700; canonical, under the home on Colima), install them into DIR/sandbox, then run empirica-preflight per profile with EMPIRICA_HOME and EMPIRICA_SANDBOX_HOME in DIR; keeps every output there; stops at the first refusal
	@test -n "$(DIR)" -a -n "$(DOCKER)" || { echo 'DIR and DOCKER are required' >&2; exit 2; }
	@test ! -e "$(DIR)" || { echo 'DIR must not exist yet: it is created, private, for this run only' >&2; exit 2; }
	@mkdir -m 700 "$(DIR)" && mkdir -m 700 "$(DIR)/private" "$(DIR)/home"
	@for p in $(GENERIC_DOCKER_PROFILES); do printf '$(BOLD)==> qualify %s$(RESET)\n' "$$p"; \
		$(MAKE) --no-print-directory generic-docker-qualify-candidate PROFILE=$$p IMAGE="$(or $(IMAGE),alpine:3)" \
			DOCKER="$(DOCKER)" OUT="$(DIR)/private/$$p.json" WORK="$(DIR)/work-$$p" | tee "$(DIR)/qualify-$$p.json"; done
	@for p in $(GENERIC_DOCKER_PROFILES); do printf '$(BOLD)==> install %s$(RESET)\n' "$$p"; \
		$(MAKE) --no-print-directory generic-docker-install-candidate PROFILE=$$p CANDIDATE="$(DIR)/private/$$p.json" \
			SANDBOX_HOME="$(DIR)/sandbox" | tee "$(DIR)/install-$$p.json"; done
	@for p in $(GENERIC_DOCKER_PROFILES); do printf '$(BOLD)==> preflight requiring %s$(RESET)\n' "$$p"; \
		EMPIRICA_HOME="$(DIR)/home" EMPIRICA_SANDBOX_HOME="$(DIR)/sandbox" EMPIRICA_SPIKE_PROFILE=$$p \
			$(MAKE) --no-print-directory empirica-preflight ARGS=--json | tee "$(DIR)/preflight-$$p.json"; done
	@printf '$(BOLD)Both profiles qualified, installed and resolved by the preflight; evidence in %s$(RESET)\n' "$(DIR)"

empirica-generic-harness-check: ## Test the production-composed generic Docker coordinator without Docker
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_HARNESS_TESTS)

empirica-generic-execution-check: ## Test reconstructing generic Docker journals, raw admission, and bounded concrete effects without Docker
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_EXECUTION_TESTS)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica:$(PLUGINS_DIR)/empirica/tests $(PYTHON) $(EMPIRICA_GENERIC_EFFECTS_TESTS)

.PHONY: skills-check suites-check
skills-check: ## Validate every SKILL.md against the Agent Skills spec, the Claude symlink and relative links (with negative controls), and test the native-qualification census
	@$(PYTHON) $(SCRIPTS)/validate_skills.py
	@$(PYTHON) $(SCRIPTS)/tests/test_validate_skills.py
	@$(PYTHON) $(SCRIPTS)/tests/test_native_qualification_census.py

suites-check: ## Test the parallel suite runner, that every test module belongs to exactly one suite, make verify's step runner and make mutate's plan, and docs-check's README image check
	@$(PYTHON) $(SCRIPTS)/tests/test_run_suites.py
	@$(PYTHON) $(SCRIPTS)/tests/test_suite_ownership.py
	@$(PYTHON) $(SCRIPTS)/tests/test_verify.py
	@$(PYTHON) $(SCRIPTS)/tests/test_mutate.py
	@$(PYTHON) $(SCRIPTS)/tests/test_doc_review.py
	@$(PYTHON) $(SCRIPTS)/tests/test_check_generated_docs.py

.PHONY: native-qualification
native-qualification: ## Print the operator-led native qualification skill entrypoint (never launches a host)
	@printf 'Read and follow %s in a supported native host. This target launches nothing.\n' \
		'.agents/skills/native-qualification/SKILL.md'

## --- Inspect

.PHONY: status
status: ## Show plugin versions, ADR count, and working-tree state
	@printf '$(BOLD)Plugins$(RESET)\n'
	@for m in $(PLUGIN_MANIFESTS); do \
		$(PYTHON) -c "import json,sys; d=json.load(open('$$m')); print(f'  {d[\"name\"]:<16} {d[\"version\"]}')"; \
	done
	@$(PYTHON) scripts/check_installed_version.py
	@printf '$(BOLD)ADRs$(RESET)\n'
	@printf '  %s records in $(ADR_DIR)\n' "$$(ls $(ADR_DIR)/*.md 2>/dev/null | wc -l | tr -d ' ')"
	@printf '$(BOLD)Git$(RESET)\n'
	@printf '  branch %s\n' "$$(git branch --show-current)"
	@if [ -n "$$(git status --porcelain)" ]; then \
		printf '  %s file(s) modified\n' "$$(git status --porcelain | wc -l | tr -d ' ')"; \
	else \
		printf '  working tree clean\n'; \
	fi

# Read-only census of operational run state. Enumerates only the documented fixed-depth store
# layout (never a recursive walk of $$HOME, /tmp, or worktrees). Honors EMPIRICA_HOME; pass further
# options through ARGS, e.g. ARGS="--runs --status converged", ARGS="--run <id-prefix>",
# ARGS="--file <snapshot>/run.json" for one snapshot, ARGS="--qualification-root <dir>" for every
# <dir>/<candidate>/<cell>/state home, or ARGS="--json".
.PHONY: empirica-runs
empirica-runs: ## Read-only census of local Empirica run state: make empirica-runs [ARGS="--runs --status converged"]
	@$(PYTHON) $(SCRIPTS)/empirica_run_census.py $(ARGS)

# Requested vs served models for Claude Code Agent launches, joined from the parent session and
# its subagents/agent-<id> transcripts at fixed depth under ~/.claude/projects. Read-only.
# ARGS examples: "--agent empirica:empirica-auditor", "--requested-only", "<session>.jsonl", "--json".
.PHONY: claude-subagent-models
claude-subagent-models: ## Report requested vs served Claude subagent models: make claude-subagent-models [ARGS="--requested-only"]
	@$(PYTHON) $(SCRIPTS)/claude_subagent_models.py $(ARGS)

.PHONY: adr-list
adr-list: ## List all ADRs with their status
	@if command -v adrs >/dev/null 2>&1; then adrs --ng list; else ls -1 $(ADR_DIR)/*.md; fi

.PHONY: empirica-preflight-check
empirica-preflight-check: ## Test the empirica-preflight script hermetically: record, gate, spike phases, journals, project, auditor (no Docker)
	@PYTHONPATH=$(PLUGINS_DIR)/empirica $(PYTHON) $(PLUGINS_DIR)/empirica/tests/test_preflight_skill.py

.PHONY: empirica-preflight
empirica-preflight: ## Check that this machine can run Empirica, spikes included, on the python3 hooks use (PI_HOST=1 for Pi; writes only its record)
	@PATH='$(HOST_PATH)' python3 $(PLUGINS_DIR)/empirica/skills/empirica-preflight/scripts/preflight.py --host $(if $(PI_HOST),pi,claude) $(ARGS)

# Dogfooding (see docs/packages.md "Scope and Deduplication" in pi): the committed .pi/settings.json
# adds this checkout as a project-local package and applies autoload:false DELTAs that exclude the
# globally installed siffran resources; providers and unrelated packages are unchanged. siffran does
# not bundle pi-subagents: the audit runtime is the separately installed extension that registers the
# `subagent` tool (`pi install npm:pi-subagents`), which Empirica resolves at session_start and never
# installs, enables, or suppresses here. Local edits hot-reload with /reload. Pi asks to trust the
# folder once.
CLAUDE ?= claude
# Dev sessions run `make` themselves. Command-line make variables (ARGS=...) are exported to children,
# so without this an author's `make check-static` inherits the launcher's ARGS and fails.
# A launched host gets the user's PATH (HOST_PATH), not the dev venv's: its hooks, bridges and MCP servers run on the host
# python3, as they do for users (ADR-0074).
DEV_CHILD_ENV := env -u MAKEFLAGS -u MFLAGS -u MAKELEVEL -u ARGS PATH="$(HOST_PATH)"
.PHONY: claude-dev
claude-dev: ## Run interactive Claude from this checkout: CLAUDE=/path/to/claude [ARGS="--debug-file ..."]
	@command -v "$(CLAUDE)" >/dev/null 2>&1 || { printf 'claude-dev: executable not found (set CLAUDE=/path/to/claude)\n' >&2; exit 2; }
	@$(DEV_CHILD_ENV) "$(CLAUDE)" --plugin-dir "$(CURDIR)/plugins/empirica" --plugin-dir "$(CURDIR)/plugins/methodologist" $(ARGS)

PI ?= pi
.PHONY: pi-dev
pi-dev: node_modules ## Run Pi with this checkout override: PI=/path/to/pi [ARGS="..."] (other packages unchanged)
	@command -v $(PI) >/dev/null 2>&1 || { printf 'pi-dev: `$(PI)` not found on PATH (set PI=/path/to/pi)\n' >&2; exit 2; }
	@test -f .pi/settings.json || { printf 'pi-dev: .pi/settings.json is missing (it is committed; restore it)\n' >&2; exit 2; }
	@printf '$(BOLD)==> dev pi$(RESET) siffran from %s (project override); answer YES if pi asks to trust this folder\n' "$(CURDIR)"
	@$(DEV_CHILD_ENV) "$(PI)" $(ARGS)

# Canary: dogfood a pushed PR branch inside a REAL project, not inside siffran. Installs the branch
# as a project-local package there (project wins over the global install; identity is the repo URL,
# so the global entry is shadowed, not duplicated). The canary installs only siffran; the external
# pi-subagents runtime is a prerequisite of the project, never changed here. `pi update --extensions`
# reconciles the clone.
SIFFRAN_GIT ?= git:github.com/obzenner/siffran
.PHONY: pi-canary pi-canary-remove
pi-canary: ## Install a siffran branch project-locally in DIR for dogfooding: make pi-canary REF=<branch> [DIR=<project>]
	@if [ -z "$(REF)" ]; then printf 'usage: make pi-canary REF=<branch-or-tag> [DIR=<project dir, default: this checkout>]\n' >&2; exit 2; fi
	@cd "$(or $(DIR),$(CURDIR))" && $(PI) install -l "$(SIFFRAN_GIT)@$(REF)"
	@printf '$(BOLD)==> canary$(RESET) %s@%s installed project-locally in %s; run `pi` there (trust the folder when asked); `make pi-canary-remove DIR=...` to undo\n' "$(SIFFRAN_GIT)" "$(REF)" "$(or $(DIR),$(CURDIR))"

pi-canary-remove: ## Remove the project-local siffran canary from DIR: make pi-canary-remove [DIR=<project>]
	@cd "$(or $(DIR),$(CURDIR))" && $(PI) remove -l "$(SIFFRAN_GIT)"

## --- Release

.PHONY: bump
bump: ## Bump a plugin version: make bump PLUGIN=empirica PART=minor
	@if [ -z "$(PLUGIN)" ]; then \
		printf 'usage: make bump PLUGIN=<name> PART=major|minor|patch\n' >&2; \
		printf 'plugins: $(PLUGIN_NAMES)\n' >&2; exit 2; fi
	@$(PYTHON) $(SCRIPTS)/bump_version.py "$(PLUGIN)" "$(or $(PART),patch)"

.PHONY: version-set
version-set: ## Set an unreleased plugin version exactly: make version-set PLUGIN=empirica VERSION=2.0.0
	@if [ -z "$(PLUGIN)" ] || [ -z "$(VERSION)" ]; then \
		printf 'usage: make version-set PLUGIN=<name> VERSION=MAJOR.MINOR.PATCH\n' >&2; exit 2; fi
	@$(PYTHON) $(SCRIPTS)/bump_version.py "$(PLUGIN)" "=$(VERSION)"

.PHONY: docs
docs: ## Explain how to regenerate the generated plugin tables
	@printf '$(BOLD)==> generated docs$(RESET)\n'
	@printf 'The plugin tables in CLAUDE.md and README.md are generated from plugin.json.\n'
	@printf 'They are rewritten by the $(BOLD)checkup$(RESET) skill, which needs a Claude session:\n\n'
	@printf '  $(BOLD)/checkup$(RESET)\n\n'
	@printf 'Do not hand-edit between the BEGIN/END GENERATED markers.\n'
	@$(MAKE) --no-print-directory docs-check

.PHONY: docs-sync
docs-sync: ## Deterministically regenerate the marked plugin tables from manifests
	@$(PYTHON) $(SCRIPTS)/check_generated_docs.py --write

.PHONY: docs-check
docs-check: ## Verify the generated plugin tables and the skill recovery reference match their sources, and guard the UI guide (plugins/empirica/ui/CLAUDE.md: only make help targets, at most 150 lines), and print review: reminders for presentation docs whose sources changed (never fails)
	@$(PYTHON) $(SCRIPTS)/check_generated_docs.py
	@$(PYTHON) $(SCRIPTS)/gen_recovery_reference.py --check
	@$(PYTHON) $(SCRIPTS)/doc_review.py

.PHONY: empirica-recovery-reference
empirica-recovery-reference: ## Regenerate the skill's reason-code recovery reference from the public contract
	@$(PYTHON) $(SCRIPTS)/gen_recovery_reference.py

.PHONY: verify
verify: ## The one hermetic gate: the installs (node_modules, dev-install, ui-install), release-check's targets, ui-contrast, ui-browser and ui-smoke (UI=0 skips both), observer-smoke and observer-deep, under a scratch HOME, EMPIRICA_HOME, TMPDIR and npm cache removed on exit; the registry steps (the installs, empirica-subagents-matrix, empirica-pi-api-typecheck) keep the real HOME, denied writes to ~/.claude and ~/.pi; stops at the first FAIL
	@$(PYTHON) $(SCRIPTS)/verify.py $(if $(filter 0,$(UI)),--no-ui)

.PHONY: release-check
release-check: check empirica-core-integration empirica-governance-check empirica-host-integration empirica-subagents-matrix empirica-pi-api-typecheck ## Deliberate pre-release gate: fast checks, integration diagnostics, the reviewed pi-subagents and Pi API matrices
	@printf '\n$(BOLD)Automated release checks passed.$(RESET) They are not release evidence on their own; the rest is yours:\n'
	@printf '  1. native qualification in each supported host: the release smoke, plus the sections the diff triggers (make native-qualification prints the operator procedure)\n'
	@printf '  2. Docker qualification and install of each profile at this implementation digest (generic-docker-qualify-candidate, then generic-docker-install-candidate)\n'
	@printf '  3. the live cells of contracts/empirica-docker-spike/v1/support-contract.json, observed by the operator\n'
	@printf '  4. confirm the version bump is in plugin.json (make status)\n'
	@printf '  5. commit and push, then open or update the PR\n'

## --- Maintain

.PHONY: vendor-contracts
vendor-contracts: contract-schemas ## Regenerate shared schemas, then ship runtime contracts from the repository SSOT
	@$(PYTHON) $(SCRIPTS)/sync_contract_vendor.py

.PHONY: pi-lock
pi-lock: ## Refresh the root Pi package lockfile after dependency changes
	@npm install --package-lock-only --ignore-scripts

.PHONY: clean
clean: ## Remove Python caches and stray build artifacts
	@printf '$(BOLD)==> clean$(RESET)\n'
	@find . -name '__pycache__' -type d -not -path './.git/*' -prune -exec rm -rf {} + 2>/dev/null || true
	@find . -name '*.pyc' -not -path './.git/*' -delete 2>/dev/null || true
	@rm -rf .ruff_cache
	@printf '  removed __pycache__, *.pyc, .ruff_cache\n'

.PHONY: clean-runs
clean-runs: ## Remove machine-local empirica operational runs (never legacy .claude paths)
	@printf '$(BOLD)==> clean-runs$(RESET)\n'
	@home="$${EMPIRICA_HOME:-$$HOME/.empirica-plugin}"; \
	if [ -d "$$home/projects" ]; then \
		n=$$(find "$$home/projects" -name run.json -type f 2>/dev/null | wc -l | tr -d ' '); \
		rm -rf "$$home/projects"; \
		printf '  removed %s operational run(s) from %s\n' "$$n" "$$home"; \
	else \
		printf '  no operational runs to remove\n'; \
	fi

.PHONY: empirica-public-tools-sync
empirica-public-tools-sync: vendor-contracts ## Regenerate public tool schemas after canonical request edits, then sync vendor copies
	$(PYTHON) scripts/sync_empirica_public_tools.py
	$(MAKE) vendor-contracts

# --- Empirica observer UI ---------------------------------------------------------------------
# The UI ships built: plugins/empirica/ui holds its committed dist/ and vendor/. Its Node toolchain
# (plugins/empirica/ui/package.json) is dev-only and is needed only to rebuild those.
.PHONY: ui ui-demo ui-install ui-tokens ui-vendor ui-css ui-contrast ui-enums ui-browser ui-build
ui: ## Serve the observer UI for your Empirica store on 127.0.0.1 (REPO=<checkout> adds a repository for runs without a recorded location)
	@$(PYTHON) $(EMPIRICA_OBSERVE) serve --open $(if $(REPO),--repo "$(REPO)")

ui-demo: ## Serve the observer UI on a generated demo store, N=300 runs by default (N=1000, N=10000 at volume); reads no Empirica store, prints the URL
	@$(PYTHON) plugins/empirica/tests/v2/serve_generated.py --demo --runs $(or $(N),300) $(if $(OPEN),--open)

ui-install: ## Install the pinned dev-only UI toolchain (npm ci in plugins/empirica/ui)
	cd $(EMPIRICA_UI) && npm ci

ui-tokens: ## Rebuild the UI's tokens.json -> dist/tokens.css + dist/theme.css (Style Dictionary)
	cd $(EMPIRICA_UI) && node tokens/build.mjs

ui-vendor: ## Re-vendor the UI's pinned Basecoat, fonts, Lucide subset and idiomorph (records vendor/VERSIONS)
	cd $(EMPIRICA_UI) && node scripts/vendor.mjs

ui-css: ui-tokens ## Rebuild the UI's dist/ui.css (Tailwind CLI, only its token utilities) and copy tailwindcss's LICENSE beside it (dist/VERSIONS records its sha256)
	cd $(EMPIRICA_UI) && npx --no-install @tailwindcss/cli -i styles/app.css -o dist/ui.css --minify
	cd $(EMPIRICA_UI) && node scripts/tailwind-licence.mjs

.PHONY: ui-test
ui-test: ui-deps ## While building: the UI tests related to FILES=app/x.js,… (vitest related, from the imports), or to the UI files changed in the worktree; names the browser journeys that also hold them
	@cd $(EMPIRICA_UI) && node scripts/imports.mjs --related "$(FILES)"

ui-contrast: ## WCAG contrast of every semantic colour pair of the UI, in both schemes (culori)
	cd $(EMPIRICA_UI) && node scripts/contrast.mjs

ui-enums: ## Regenerate the UI's value lists (enums.json) from the observer contract
	cd $(EMPIRICA_UI) && node scripts/enums.mjs

ui-browser: ## Headless-Chrome journeys, each once at fixture size (what needs me, narrowing, one run's proof, attempts, search, keyboard, the Universe), the standing rules, and the layout invariants in both colour schemes at 1440x900 and 1024x768 (needs Chrome; integration)
	cd $(EMPIRICA_UI) && node tests/browser.journeys.mjs

.PHONY: mutate
mutate: ## Mutation testing of the changed lines (git diff HEAD, and untracked files whole), each survivor printed as file:line original → mutant: Stryker (Vitest runner, perTest, incremental) for the UI, mutmut (patch-scoped, in a scratch copy) for Python; FILES=a.py,b.js[:10-20] and LINES=10-20 override, RUNNER= replaces the tests per Python mutant; Stryker runs at most min(4, cores/2) workers (JOBS= to choose), each heap capped at 768 MB, mutmut one at a time; never edits the worktree (needs make ui-install, make dev-install)
	@$(PYTHON) $(SCRIPTS)/mutate.py

.PHONY: ui-smoke ui-shots
ui-smoke: ## One headless-Chrome smoke run at 1,000 generated runs: first render, DOM bounds, a zoom's frames (needs Chrome; in make verify)
	cd $(EMPIRICA_UI) && MODE=smoke node tests/browser.journeys.mjs

ui-shots: ## About ten deterministic PNGs of the demo (fixed clock, no motion, both schemes) for review, written outside the repository (OUT=<dir>, default $$TMPDIR/empirica-ui-shots; needs Chrome)
	cd $(EMPIRICA_UI) && MODE=shots OUT="$(OUT)" node tests/browser.journeys.mjs

ui-build: ui-vendor ui-css ui-contrast check-ui ui-browser ## Rebuild everything the UI ships, then check it (needs the toolchain and Chrome)

.PHONY: readme-image
readme-image: ## Write README's pictures: doc/images/{universe,mission-control,run}-{dark,light}.png (the Universe; Mission control; a run waiting on a human open in its sheet), the generated demo store (300 runs, --clean: no unread run or unnamed project) as of a fixed instant in UTC, no motion, 1600x1000 at DPR 1.5 (ui-shots' machinery; the same inputs give the same bytes; needs Chrome)
	cd $(EMPIRICA_UI) && MODE=readme OUT="$(CURDIR)/doc/images" node tests/browser.journeys.mjs

.PHONY: ui-dev ui-look
ui-dev: ## While building: one live demo for this worktree, N=1000 runs by default, started once and then reused (its PID in .cache/ui-dev/); prints the URL; STOP=1 stops it
	@d="$(CURDIR)/.cache/ui-dev"; mkdir -p "$$d"; [ -f "$(CURDIR)/.cache/.gitignore" ] || printf '*\n' > "$(CURDIR)/.cache/.gitignore"; \
	pid=$$(cat "$$d/pid" 2>/dev/null); \
	alive() { [ -n "$$pid" ] && ps -p "$$pid" -o command= 2>/dev/null | grep -q serve_generated.py; }; \
	if [ -n "$(STOP)" ]; then if alive; then kill "$$pid" && echo "ui-dev: stopped pid $$pid"; else echo "ui-dev: none running"; fi; rm -f "$$d/pid" "$$d/url" "$$d/runs"; exit 0; fi; \
	if alive && [ -s "$$d/url" ]; then echo "$$(cat "$$d/url")  (reused: pid $$pid, $$(cat "$$d/runs") runs; make ui-dev STOP=1 stops it)"; exit 0; fi; \
	: > "$$d/log"; \
	perl -MPOSIX -e 'my ($$d, $$n) = splice(@ARGV, 0, 2); pipe(my $$r, my $$w) or die "pipe: $$!\n"; my $$p = fork; defined $$p or die "fork: $$!\n"; if (!$$p) { close $$r; POSIX::setsid(); open STDIN, "<", "/dev/null"; open STDOUT, ">&", $$w; open STDERR, ">>", "$$d/log"; exec @ARGV or die "exec: $$!\n"; } close $$w; $$SIG{ALRM} = sub { kill "TERM", $$p; die "ui-dev: no URL within 60 s; see $$d/log\n" }; alarm 60; my $$url = <$$r>; alarm 0; defined $$url or die "ui-dev: the demo exited; see $$d/log\n"; chomp $$url; for (["pid", $$p], ["url", $$url], ["runs", $$n]) { open my $$f, ">", "$$d/$$_->[0]" or die; print $$f "$$_->[1]\n"; } print "$$url  (started: pid $$p, $$n runs; make ui-dev STOP=1 stops it)\n";' \
		"$$d" "$(or $(N),1000)" $(PYTHON) plugins/empirica/tests/v2/serve_generated.py --demo --runs "$(or $(N),1000)"

ui-look: ## While building: one PNG of URL=<page> (OUT=<file.png>, default in $$TMPDIR; SIZE=1440x900), Chrome in a scratch TMPDIR, killed after 30 s; prints the PNG's path to open with the read tool (needs Chrome)
	@test -n "$(URL)" || { printf 'usage: make ui-look URL=<page> [OUT=<file.png>] [SIZE=1440x900]\n' >&2; exit 2; }
	@out="$(or $(OUT),$${TMPDIR:-/tmp}/empirica-ui-look-$$(date +%Y%m%d-%H%M%S).png)"; \
	case "$$out" in /*) ;; *) out="$(CURDIR)/$$out" ;; esac; \
	scratch=$$(mktemp -d); trap 'rm -rf "$$scratch"' EXIT; \
	cd $(EMPIRICA_UI) && TMPDIR="$$scratch" perl -e 'my $$t = shift; my $$p = fork; defined $$p or die "fork: $$!\n"; if (!$$p) { setpgrp(0, 0); exec @ARGV or die "exec: $$!\n"; } setpgrp($$p, $$p); $$SIG{ALRM} = sub { kill "KILL", -$$p; waitpid $$p, 0; print STDERR "ui-look: timed out after $$t s\n"; exit 124 }; alarm $$t; waitpid $$p, 0; exit($$? & 127 ? 1 : $$? >> 8);' \
		30 node tests/cdp.mjs shot "$(URL)" "$$out" "$(or $(SIZE),1440x900)" > /dev/null && echo "$$out"

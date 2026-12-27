# CLAUDE.md

This is a multi-host **plugin marketplace** (`obzenner/siffran`). It contains reusable skills and methodologies distributed for Claude Code and Pi, plus the lifecycle adapters that make Empirica's gates real on supported host surfaces.

## Drive this project through the Makefile

**Agents: manage this project through `make`. Run `make help` first — it lists every lifecycle operation, and its output is generated from the targets themselves, so it cannot go stale.**

Why this is a rule and not a preference: a command that lives only in a chat message or a README snippet drifts from the command that actually works. The Makefile is the single executable definition of this project's lifecycle, so a check that passes for you passes identically in CI and for the next agent.

| Instead of | Run |
|---|---|
| running the test file by path | `make test` |
| ad-hoc `ruff` invocations | `make lint` (`make fmt` to auto-fix) |
| hand-checking manifests | `make validate` |
| dogfooding the Pi adapters from this checkout | `make pi-dev` (this tree overrides the installed siffran; nothing else changes) |
| dogfooding a pushed PR branch inside a real project | `make pi-canary REF=<branch> DIR=<project>` |
| native qualification | `make native-qualification` (prints the path of the portable operator-led skill, `.agents/skills/native-qualification`; launches nothing) |
| the skills and the test-suite layout | `make skills-check` / `make suites-check` |
| `adrs --ng doctor` | `make adr-check` |
| **everything, before you commit** | **`make check`** |
| a hand-written gate script, or `release-check` plus the UI and smoke checks one by one | `make verify` (hermetic; `UI=0` skips the browser steps) |
| `pip install hypothesis`, a system or version-manager Python, or any ad-hoc dev tool install | `make dev-install` (`uv sync --locked`: the `dev` group of `pyproject.toml`, hashed in `uv.lock`, on the uv-managed Python in `.python-version`, into `.venv`; `make ui-install` for the UI's) |
| hand-mutating code to see whether a test notices | `make mutate` (the changed lines; each survivor printed as `file:line original → mutant`; `FILES=`/`LINES=` to choose; Stryker incremental on Vitest, mutmut in a scratch copy, never in the worktree) |
| running a UI test file by hand, or guessing which tests a change touches | `make ui-test` (the tests related to the changed UI files, from the imports; `FILES=app/geometry.js` to name them) |
| a hand-driven Chrome or a screenshot script to see the UI | `make ui-look URL=<page> [OUT=x.png] [SIZE=1440x900]` (one PNG within 30 s; open it with the read tool) |
| starting a second demo server, or one in the foreground | `make ui-dev` (one demo per worktree, N=1000, reused while it runs; prints the URL; `STOP=1` stops it) |
| only the suite you touched | `make check-static` / `check-core` / `check-evidence` / `check-observer` / `check-claude` / `check-pi` / `check-ui` |
| the Python suites CI runs on Linux and macOS | `make check-ci` (`PI_CHECKS=1` adds Pi and UI; CI runs `check-pi` and `check-ui` as jobs of their own: `doc/testing.md`, "Continuous integration") |
| deciding which CI jobs a change needs, or a hand-written path filter | `make ci-paths` (changed paths on stdin; fails closed) |
| finding a Python 3.9 for the runtime floor check (Linux, CI) | `make floor-python-install` once (a no-op where stock macOS `/usr/bin/python3` already is one); `make empirica-runtime-check` finds it by version |
| installing adrs or actionlint by hand | `make tools-install` (pinned and digest-checked in `scripts/tools.json`, into `.cache/tools/bin`; `make dev-install` runs it) |
| eyeballing a workflow | `make workflow-check` (actions pinned, `make` targets real, actionlint) |
| reproducing the CI Docker qualification | `make generic-docker-evidence DIR=<new dir> DOCKER=<absolute docker>` (both profiles into a scratch home, then the preflight; never your installed authority) |
| hand-editing a `version` field | `make bump PLUGIN=<name> PART=minor` |
| guessing whether the doc tables are current | `make docs-check` |
| a hand-taken screenshot for the README | `make readme-image` (both schemes into `doc/images/`; the same inputs give the same bytes) |

**UI work: read `plugins/empirica/ui/CLAUDE.md` first.**

Rules that follow from this:

- **When `make docs-check` (or `make check`) prints `review:` lines,** read each named doc and either update it, or say in your reply that you checked it and it is current. The lines never fail the build; `scripts/doc_review.json` maps each doc to the paths it describes.
- **`make check` must be green before you commit.** It runs the seven fast suites in parallel through `scripts/run_suites.py` (about 40 s): `check-static`, `check-core`, `check-evidence`, `check-observer`, `check-claude`, `check-pi`, `check-ui`. Each test module belongs to exactly one fast suite or a named integration target (`make suites-check` guards it), and each suite also runs alone. `check-ci` omits Pi and UI unless `PI_CHECKS=1`; `make test` includes all fast deterministic tests. Expensive persistence and simulated-host matrices are explicit integration diagnostics documented in `doc/testing.md`; native qualification is operator-led and never automatic.
- **Add new lifecycle operations as targets**, with a `## description` so they appear in `make help`. If you find yourself explaining a multi-step command in prose, that command belongs in the Makefile.
- **No target commits, pushes, or rewrites history**, by design. `make release-check` verifies and then tells you what is left; publishing stays a human decision.
- **Non-obvious exception:** the generated plugin tables in `CLAUDE.md`/`README.md` are rewritten by the `checkup` skill, which needs a Claude session. `make docs-check` can *detect* drift but not fix it; `make docs` tells you what to run.
- Validators live in `scripts/` as real Python files, not Makefile heredocs — the macOS default GNU Make 3.81 runs each recipe line in its own shell, so embedded heredocs break.

## Repo structure

- `Makefile` — the project lifecycle; `make help` is the entry point
- `scripts/` — validators the Makefile calls (manifest checks, doc-drift check, version bump)
- `.github/` — CI: `workflows/pr.yml` (the fast gate, jobs selected by `make ci-paths`) and `workflows/docker-qualification.yml` (live Docker qualification on Linux); every step is a make target (`doc/testing.md`)
- `.claude-plugin/marketplace.json` — marketplace catalog listing all available plugins
- `plugins/<name>/.claude-plugin/plugin.json` — plugin manifest (name, version, description)
- `plugins/<name>/skills/<skill-name>/SKILL.md` — skill definition (frontmatter + instructions)
- `plugins/<name>/hooks/` — Python lifecycle hooks + `hooks.json` wiring them to events
- `.agents/skills/native-qualification/` — the portable Agent Skills operator procedure (`.claude/skills/native-qualification` is a relative symlink to it)
- `plugins/<name>/agents/` — subagent definitions. **Spawn these by their plugin-scoped name** (`empirica:empirica-auditor`); the bare name does not resolve.
- `plugins/<name>/tests/` — committed regressions; fast selections run by `make test`, expensive boundary matrices by the integration targets in `doc/testing.md`
- `plugins/methodologist/adapters/mcp/` — stateless MCP translation into the host-neutral bridge
- `doc/adr/` — architecture decision records (MADR, via the `adrs` CLI)

## Conventions

### Versioning

Every plugin must have a `version` field in its `plugin.json` following semver (`MAJOR.MINOR.PATCH`). Claude Code uses this to detect updates — if you change plugin code without bumping the version, users won't get the update.

- **PATCH** (0.0.1 → 0.0.2): bug fixes, wording tweaks
- **MINOR** (0.1.0 → 0.2.0): new features, new methodologies, added examples
- **MAJOR** (1.0.0 → 2.0.0): breaking changes to skill behavior or structure

Set the version in the plugin manifest, never in the marketplace catalog. `make bump` updates
`.claude-plugin/plugin.json`; a plugin's Pi `package.json` is bumped alongside it by hand.

### Adding a new plugin

1. Create `plugins/<name>/.claude-plugin/plugin.json` with name, description, version starting at `0.1.0`
2. Create `plugins/<name>/skills/<skill-name>/SKILL.md` with YAML frontmatter and skill body
3. Register in `.claude-plugin/marketplace.json` with name, source path, description, and category
4. Validate with `make validate`, then `make check` before committing

### Adding a methodology to methodologist

1. Create `plugins/methodologist/skills/think/methodologies/<name>.md`
2. Follow the existing pattern: lineage, prevents, core principle, 6 numbered phases with output formats
3. Add the methodology to the routing table in `SKILL.md`
4. Bump the version: `make bump PLUGIN=methodologist PART=minor`

### Skill quality bar

All methodologies must be rooted in computer science, mathematics, or established scientific method. No vibe-based approaches. Each methodology must cite its intellectual lineage and state what failure mode it prevents.

## Validation

```
make check          # the seven fast suites in parallel: static, core, evidence, observer, claude, pi, ui
make check-ci       # the fast gate without Pi and UI; PI_CHECKS=1 opts them in
make check-<suite>  # static | core | evidence | observer | claude | pi | ui — the one you are working in
make test           # all fast deterministic tests, including Pi
make native-qualification  # operator procedure entrypoint; launches nothing
make validate       # manifests only
/plugin validate .  # Claude Code's own manifest check, complementary to make validate
```

## Current plugins

The table below and the `## Plugins` table in `README.md` are **generated** — the `checkup` skill regenerates both from each plugin's `plugin.json` (version) and the marketplace/skill descriptions. Do not hand-edit between the markers; edit the source manifests and run `checkup`.

<!-- BEGIN GENERATED: plugins (managed by the checkup skill — do not edit by hand) -->
| Plugin | Version | Description |
|--------|---------|-------------|
| `methodologist` | 1.0.0 | Formal reasoning catalog — lets users choose and execute evidence-backed CS/math methodologies with traced phases and structured output. |
| `empirica` | 8.0.0 | Host-neutral empirical-convergence workflow — requires exact run-configuration approval (or provenance-bound auto), cited research before spikes, per-artifact producer attribution, and a current distinct host-observed audit. Unknown or mixed identity evidence fails closed. |
<!-- END GENERATED: plugins -->

## README

`README.md` is a plain file (not a symlink to this one). It carries a short user-facing description of the marketplace plus the generated plugin table. Its prose is static; only the marked plugin region is regenerated by `checkup`.

# siffran

Plugins for [Claude Code](https://docs.claude.com/en/docs/claude-code) and the [Pi coding agent](https://pi.dev): **Methodologist** for structured reasoning, and **Empirica** for evidence-backed convergence with an independent audit.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/images/universe-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="doc/images/universe-light.png">
  <img src="doc/images/universe-light.png" width="800" alt="The observer's Universe on a generated demo store of 300 runs: each project an island of run marks coloured by standing, labelled with its run count and how many need you; three callouts point at runs waiting on a human decision; the bottom bar shows the period and the failed-audit, refuted, decided and changed-since-audit counts.">
</picture>

## Install

### Claude Code

Requires Claude Code `>=2.1.278,<2.2.0` and `python3` 3.9 or newer (see [host support](doc/hosts.md#supported-surfaces)). Nothing else to install: macOS's own `/usr/bin/python3` is enough, because Empirica uses only Python's standard library.

```text
/plugin marketplace add obzenner/siffran
/plugin install methodologist@siffran
/plugin install empirica@siffran
```

### Pi

Requires Pi `>=1.0.0,<2.0.0` and an exact [`pi-subagents`](doc/hosts.md#pi-and-pi-subagents) version in `>=0.74.0,<1.0.0`, installed first.
The command below pins 0.84.0, which needs Pi `>=1.2.0`; on Pi 1.0.x or 1.1.x install `npm:pi-subagents@0.79.2` instead
(see the "Requires Pi" column in `doc/hosts.md`).

```sh
pi install npm:pi-subagents@0.84.0
pi install git:github.com/obzenner/siffran
```

Then restart Pi, or run `/reload` in an existing session.

Empirica `8.0.0` uses wire `empirica/v2` and exact `empirica.run/4` state. Deterministic spikes
are closed single-container `empirica.spike-plan-draft/2` workloads bound once to an operator-qualified
`docker-isolated-v1` or `docker-networked-v1` authority, with no command-string or ambient
host-shell fallback. Any tool can be the argv; every limit an agent sees is the public-contract clause
`evidence/spike/limits`. `/empirica` starts a run only on a machine that passes the `empirica-preflight` skill's check,
spike sandbox included; run that skill to see what is missing. See the [Empirica 8 upgrade guide](doc/upgrading-empirica-8.md), and the [7](doc/upgrading-empirica-7.md)
and [6](doc/upgrading-empirica-6.md) guides.

## Usage

- `/empirica <goal>` starts an Empirica run. You approve its budgets before it investigates; `/empirica --auto <goal>` accepts them within fixed bounds ([governance](plugins/empirica/skills/empirica/references/governance.md)).
- `/think <intent>` runs a Methodologist reasoning workflow.
- The read-only observer shows your runs: `/empirica:ui` on Claude Code, `/empirica-ui` on Pi, or `make ui` from a checkout.

See the [Empirica skill](plugins/empirica/skills/empirica/SKILL.md) for how a run works.

## Plugins

<!-- BEGIN GENERATED: plugins (managed by the checkup skill — do not edit by hand) -->
| Plugin | Version | Description |
|--------|---------|-------------|
| `methodologist` | 1.0.0 | Formal reasoning catalog — lets users choose and execute evidence-backed CS/math methodologies with traced phases and structured output. |
| `empirica` | 8.0.0 | Host-neutral empirical-convergence workflow — requires exact run-configuration approval (or provenance-bound auto), cited research before spikes, per-artifact producer attribution, and a current distinct host-observed audit. Unknown or mixed identity evidence fails closed. |
<!-- END GENERATED: plugins -->

## Documentation

- [Empirica skill](plugins/empirica/skills/empirica/SKILL.md), with its [governance](plugins/empirica/skills/empirica/references/governance.md) and [audit](plugins/empirica/skills/empirica/references/audit.md) references
- [Host support and versions](doc/hosts.md)
- [Upgrading to Empirica 8](doc/upgrading-empirica-8.md)
- [Upgrading to Empirica 7](doc/upgrading-empirica-7.md)
- [Upgrading to Empirica 6](doc/upgrading-empirica-6.md)
- [Observer UI](plugins/empirica/ui/README.md)
- [Architecture decisions](doc/adr/)
- [Testing](doc/testing.md)

## Development

Run `make help` to list every operation, and `make check` before committing. GitHub Actions runs the same targets on Linux and macOS, and qualifies Docker live on Linux nightly ([Testing](doc/testing.md#continuous-integration)).
See [CLAUDE.md](CLAUDE.md) for the repo structure and conventions.

## Licence

Licensed under the [PolyForm Internal Use License 1.0.0](./LICENSE). You are free to install and use this, including inside a company, and to change it for your own use. You may not redistribute or resell it. The full terms are in [`LICENSE`](./LICENSE). Third-party parts keep their own licences, in the `LICENSE` files beside them (`plugins/empirica/ui/vendor/`, `plugins/empirica/ui/dist/`).

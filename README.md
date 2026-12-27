# siffran

Plugins for [Claude Code](https://docs.claude.com/en/docs/claude-code) and the [Pi coding agent](https://pi.dev): **Methodologist** for structured reasoning, and **Empirica** for evidence-backed convergence with an independent audit.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/images/universe-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="doc/images/universe-light.png">
  <img src="doc/images/universe-light.png" width="800" alt="The observer's Universe on a generated demo store of 300 runs: each project an island of run marks coloured by standing, labelled with its run count and how many need you; three callouts point at runs waiting on a human decision; the bottom bar shows the period and the failed-audit, refuted, decided and changed-since-audit counts.">
</picture>

## Install

### Claude Code

Requires Claude Code `>=2.1.278,<2.2.0` and `python3` (see [host support](doc/hosts.md#supported-surfaces)).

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

Empirica `7.2.1` uses wire `empirica/v2` and exact `empirica.run/4` state. Deterministic spikes
are closed single-container `empirica.spike-plan-draft/2` workloads bound once to an operator-qualified
`docker-isolated-v1` or `docker-networked-v1` authority, with no command-string or ambient
host-shell fallback. Any tool can be the argv; every limit an agent sees is the public-contract clause
`evidence/spike/limits`. See the [Empirica 7 upgrade guide](doc/upgrading-empirica-7.md) and the
[Empirica 6 upgrade guide](doc/upgrading-empirica-6.md).

## Usage

- `/empirica <goal>` starts an Empirica run. You approve its budgets before it investigates; `/empirica --auto <goal>` accepts them within fixed bounds ([governance](plugins/empirica/skills/empirica/references/governance.md)).
- `/think <intent>` runs a Methodologist reasoning workflow.
- The read-only observer shows your runs: `/empirica:ui` on Claude Code, `/empirica-ui` on Pi, or `make ui` from a checkout.

**Mission control** lists every run by standing, with the runs that need a human first:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/images/mission-control-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="doc/images/mission-control-light.png">
  <img src="doc/images/mission-control-light.png" width="800" alt="Mission control on the same demo store: on the left the runs by standing and each project with how many are waiting and a bar of its standings; in the middle the period's counts, a 60-day calendar of runs per project, then the runs that need a human, each with its goal, what a human is asked, how many of its claims are approved, its project and host.">
</picture>

A run opens as a document beside the list: what it is waiting for, its audit, and its claims with their sources:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="doc/images/run-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="doc/images/run-light.png">
  <img src="doc/images/run-light.png" width="800" alt="A run waiting on a human, open beside Mission control: where it is (project, attempt, claims approved, last change), its goal as the heading, a Now section saying a human must approve its configuration and that an independent audit is owed, then its audit, its claims as a support graph, dropped claims, human decisions, attempts and history.">
</picture>

See the [Empirica skill](plugins/empirica/skills/empirica/SKILL.md) for how a run works.

## Plugins

<!-- BEGIN GENERATED: plugins (managed by the checkup skill — do not edit by hand) -->
| Plugin | Version | Description |
|--------|---------|-------------|
| `methodologist` | 0.10.1 | Formal reasoning catalog — lets users choose and execute evidence-backed CS/math methodologies with traced phases and structured output. |
| `empirica` | 7.2.1 | Host-neutral empirical-convergence workflow — requires exact run-configuration approval (or provenance-bound auto), cited research before spikes, per-artifact producer attribution, and a current distinct host-observed audit. Unknown or mixed identity evidence fails closed. |
<!-- END GENERATED: plugins -->

## Documentation

- [Empirica skill](plugins/empirica/skills/empirica/SKILL.md), with its [governance](plugins/empirica/skills/empirica/references/governance.md) and [audit](plugins/empirica/skills/empirica/references/audit.md) references
- [Host support and versions](doc/hosts.md)
- [Upgrading to Empirica 7](doc/upgrading-empirica-7.md)
- [Upgrading to Empirica 6](doc/upgrading-empirica-6.md)
- [Observer UI](plugins/empirica/ui/README.md)
- [Architecture decisions](doc/adr/)
- [Testing](doc/testing.md)

## Development

Run `make help` to list every operation, and `make check` before committing.
See [CLAUDE.md](CLAUDE.md) for the repo structure and conventions.

## Licence

Licensed under the [PolyForm Internal Use License 1.0.0](./LICENSE). You are free to install and use this, including inside a company, and to change it for your own use. You may not redistribute or resell it. The full terms are in [`LICENSE`](./LICENSE). Third-party parts keep their own licences, in the `LICENSE` files beside them (`plugins/empirica/ui/vendor/`, `plugins/empirica/ui/dist/`).

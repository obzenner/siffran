---
number: 75
title: Refuse to start a run on a machine that cannot finish it
status: accepted
date: 2026-12-27
tags:
- empirica
- hosts
- activation
- spikes
---

# Refuse to start a run on a machine that cannot finish it

## Context and Problem Statement

Three native qualifications of 8.0.0 on one Mac were each cut short by machine state rather than by Empirica's
behaviour:
- no spike sandbox was installed, or its record named another build after a bound file changed;
- the default auditor model (Fable) could not be served on the operator's plan;
- the host's `python3` was older than the runtime needed.

Each was found mid-run: after the configuration was approved, at the first spike or at the audit. By then the run
existed, its budget was spent, and the only honest end was a stopped report.

Spikes are not optional in a run. Whether a claim needs an experiment is decided by the graph as the evidence
arrives, so a run that starts without a working sandbox for its profile may need one later and cannot get it. The
same holds for the auditor: every converging run needs one distinct from its producers.

Nothing checked these before a run started. `adapters/claude/preflight.py` (`make doctor`) was a stub that reported
a fixed baseline and never gated. HX-ADM-01 recorded the Claude version range as "not checked".

## Decision Drivers

- A run is opened only on a machine that can finish it, spikes and audit included.
- The checks ask the code that owns each invariant: the spike authority's resolver, the journal store, the knowledge
  store's git discovery, the spawn gate's auditor choice. No parallel rules.
- The check is readiness, not authority. The core still decides every spike and audit when it happens; nothing a check
  records can grant anything.
- The gate lives at skill level, outside the implementation manifest, so a change to a check does not requalify the
  sandbox.
- No test or environment bypass in production code.

## Considered Options

* Document the prerequisites and leave the start as it was.
* A user-invoked preflight skill only, never run at start.
* A preflight skill whose script `/empirica` runs before it creates a run, refusing on any failure (chosen).
* Checks in the core's `StartRun`.

## Decision Outcome

Chosen: the preflight skill whose script `/empirica` runs before it creates a run.

The `empirica-preflight` skill (`skills/empirica-preflight/scripts/preflight.py`, standard library, Python 3.9) owns
every check and its record. Each host makes one call to it before `StartRun`:
- Claude, from `run_start_main` (`adapters/claude/lifecycle.py`, `_preflight_gate`);
- Pi, from `/empirica` after its own refusals (`adapters/pi/src/readiness-gate.ts`).

The call is `preflight.py --gate --host <host>`, which prints one JSON verdict of exactly `ok`, `reused`, `failed` and
`warnings`. Only an exactly shaped verdict with `ok` true starts the run. A failed check, no verdict or one not exactly
shaped, a timeout (22 s; the Claude hook's limit is 30 s) or a missing interpreter all refuse the start. The refusal
names up to three failed checks and the skill. On a start that goes ahead the verdict's warnings are shown: on Claude
as the hook's `systemMessage` and in the author's context, on Pi as a warning notice (information without a UI, so it
never fails the exit). An empty goal skips the gate, so it keeps the core's own refusal.

The checks:
- **The interpreter and the runtime:** the Python floor, and that the runtime imports on the standard library
  (ADR-0074).
- **The plugin:** its manifest version and its implementation manifest are complete.
- **The host version:** `claude` or `pi` against `host-profiles.json`. Out of range is a FAIL, an unreadable version a
  WARN. Claude below 2.1.345 is a WARN, because the author model then comes from a lagging transcript.
- **Node 22.6 or newer,** on Pi.
- **The MCP server,** on Claude: it starts and lists the three public tools.
- **The state home** is writable, with free space.
- **git 2.31 or newer.**
- **The project** is a git work tree the knowledge store can use (`EMPIRICA_REPO_DIR`, else the working directory),
  found the way `identity_anchor` and the artifact store find it.
- **Spikes:**
  - The sandbox for the run's own profile (`EMPIRICA_SPIKE_PROFILE`, default isolated) must resolve through
    `GenericAuthorityResolver`. The failure is classified by the resolver step that raised.
  - The other profile is a WARN only when it is qualified but broken.
  - Journals are read under the runtime lock, as the harness reads them, because reading one can repair an
    interrupted write. Unfinished journals of another Docker endpoint, or journals that cannot be read, fail. Readable
    ones of this endpoint warn. A lock held by a running spike warns, and its journals are checked at the next start.
  - A missing qualification image warns.
- **The auditor,** on Claude, when the start's payload names the author:
  - The spawn gate's `_auditor_alias` choice, excluding the author's exact identity as the core does. A start where
    the spawn would be denied is refused.
  - Fable as the chosen auditor warns.

Every full check writes `$EMPIRICA_HOME/preflight/<host>.json`. Only a passing record is reused, for at most 7 days
while its fingerprint holds. The fingerprint covers:
- the plugin version and implementation digest;
- the interpreter and its version;
- the state home;
- the host binary, git and node, by path, mtime and size;
- the run's spike profile;
- the sandbox pointers.

On reuse the gate still runs the checks that can change without touching the fingerprint: the project, the spike
authority and journals, and the auditor. A stopped engine therefore refuses even with a fresh record. A full check runs
these live checks first, so Docker is never starved by the slower host probes. Every child process takes its timeout
from one 18 s deadline.

`adapters/claude/preflight.py` and `make doctor` are removed. `make empirica-preflight` runs the skill on the
`python3` hooks use.

### Consequences

- Good, because the failures the three qualifications met are now found at the start, each with its fix, before the
  operator approves a budget. A missing sandbox, a record for another build and an old interpreter are refusals.
- Bad, because an auditor model the plan cannot serve stays a warning. Whether an account can serve a model cannot be
  known without a paid call, so the gate names the risk and the fix instead of refusing.
- Good, because the Claude version range is now checked where it can be read. HX-ADM-01 changes accordingly.
- Good, because a check reuses the owning code, so it cannot pass where the runtime would refuse.
- Bad, because every machine needs a qualified spike sandbox before its first run. Under ADR-0071 a missing authority
  was a degraded mode that still started. The upgrade guide says so.
- Bad, because a start costs one more child process: about 0.5 s with a current record, about 1 s for the full check.
- Neutral: the record is not authority. Forging it skips nothing that matters, because the live checks run on every
  start and the core still fails closed.

### Confirmation

- `make empirica-preflight-check` covers the script hermetically: record, gate, spike phases, journals, project,
  auditor.
- `PreflightGateTests` (in `check-claude`) and the Pi gate tests (`gate.test.ts`, `readiness-gate.test.ts`) cover the
  gates.
- Scenario EHB-ACT-06 and qualification ledger row `machine_ready`.

## Pros and Cons of the Options

### Document the prerequisites

- Good, because it changes no behaviour.
- Bad, because it is what failed three times: the operator learns of the gap mid-run.

### A user-invoked skill only

- Good, because nothing new can refuse a start.
- Bad, because readiness then depends on someone remembering to run it.

### Checks in the core's StartRun

- Good, because one place serves both hosts.
- Bad, because the core would run hosts, Docker and git probes. It is host-neutral and must not.
- Bad, because every change to a check would change bound code and requalify the sandbox.

## More Information

- Amends the start behaviour of ADR-0071: a missing spike authority no longer starts a degraded run.
- Amends HX-ADM-01 (ADR-0069): the Claude version range is checked by the gate where readable.
- Related: ADR-0074 (the Python floor the first check enforces) and ADR-0060 (start admission).

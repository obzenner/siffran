# Host support and versions

Which hosts and versions Empirica supports, how Pi admits its audit runtime, and what each surface can do.

## Supported surfaces

Operator-side governance facts (the review document, decision timeout, reviewer configuration) are in [governance-operations.md](governance-operations.md).

Host versions: Pi's range (`>=1.0.0,<2.0.0`) is enforced at `/empirica` start (a Pi outside it, or one whose version cannot be read, is refused with `host.version_unsupported` and nothing starts); Claude Code's range (`>=2.1.278,<2.2.0`) is checked by the readiness gate below where `claude` resolves (hook payloads carry no version, so an unreadable version is a warning and Claude is otherwise admitted by observed capability); the pi-subagents range is enforced at runtime.

Author identity on Claude: from Claude Code 2.1.345 each hook names the model serving the session, and Empirica records
that as the producer of the evidence. Older releases in the range send no model, so Empirica reads the newest assistant
message in the session transcript. Claude Code writes that file late, so there the first tool call after `/model` can still
be recorded under the model switched away from.

Machine readiness: `/empirica` runs the `empirica-preflight` skill's check before it creates a run and refuses on any
failure, naming the failed checks; a start that goes ahead shows the check's warnings ([ADR-0075](adr/0075-refuse-to-start-a-run-on-a-machine-that-cannot-finish-it.md)).
It checks:
- the Python floor and the runtime;
- the host version;
- on Claude, the MCP server; on Pi, Node 22.6;
- the state home;
- git 2.31 and the project's work tree;
- the qualified spike sandbox for the run's profile, and its journals;
- on Claude, an auditor distinct from the author.

Run the skill (`/empirica:empirica-preflight`, `/skill:empirica-preflight`, or `make empirica-preflight`) to see each
failure with its fix.

Python: every host starts the runtime with the `python3` on its `PATH`, which must be 3.9 or newer (macOS's own
`/usr/bin/python3` is). The runtime imports only the standard library, so nothing is installed for it
([ADR-0074](adr/0074-run-the-empirica-runtime-on-a-stock-python3-3-9-with-the-standard-library-only.md)); an older
interpreter stops at import with a message naming the floor and the interpreter it found.

| Surface | Deliberative | Auto, human present | Auto, delegated (`EMPIRICA_AUTO_DELEGATION=1`) |
|---|---|---|---|
| Claude Code, interactive session | Supported | Supported | n/a |
| Claude Code, non-interactive (`-p`, SDK) | Refused: nobody can approve the configuration | Refused: auto needs the delegation | **Broken** ([#103](https://github.com/obzenner/siffran/issues/103)): Claude Code's default permission mode refuses Empirica's own tools, so the run starts but cannot take a step, and the process exits 0. Use an interactive session |
| Pi TUI and RPC | Supported | Supported | Supported |
| Pi print and JSON (`pi -p`, `--mode json`) | Refused: nobody can approve | Refused: auto needs the delegation | Supported; notices go to stderr, the command waits for the run it started, a refusal exits 1; nobody can confirm evidence |

Claude Code's own *auto permission mode* (a server-side classifier reviews tool calls; `/status` shows `Auto mode server: Enabled`) is unrelated to Empirica's auto control mode above. From Empirica 7.0.2 the audit launches under it in every Claude control mode; 7.0.0 and 7.0.1 could not (see the [upgrade guide](upgrading-empirica-7.md#claude-code-auto-mode-the-audit-launch-702)).

A refusal in print mode is written to stderr and exits 1. Rows qualified only by deterministic tests (Claude Esc mid-turn,
the Pi auditor calling `contact_supervisor`, Pi compaction failure) are listed in
[`.agents/skills/native-qualification/references/scenarios.md`](../.agents/skills/native-qualification/references/scenarios.md), section C.

Pi and Claude async promotion remains separate and unsupported.

The exact Claude Code and Pi foreground profiles were promoted from installed-host observations;
release evidence is the long-running scenarios (same file).

Claude Code 2.1.304 shows only the first three lines of an elicitation message — the rest is
folded — while rendering field descriptions in full, so every Claude form front-loads the
heading, the bound document's `Details:` line and its copy surface, and each field's
description repeats what is being decided in full: the quote, the decision claim's text and the
terminal consent's residual count ([ADR-0072](adr/0072-bind-human-decisions-to-a-core-owned-immutable-hitl-document.md), PR 19); Pi is unchanged.

## Empirica 8 spike authority

Empirica **8.0.0** is the plugin major; its public wire remains `empirica/v2`, current run storage is
`empirica.run/4`, and the observer model remains `empirica-ui-view/v1`. On macOS the qualified authority is a Colima
profile only; Docker Desktop is refused. See the
[upgrade guide](upgrading-empirica-8.md) (and the [7](upgrading-empirica-7.md) and [6](upgrading-empirica-6.md) guides), [ADR-0071](adr/0071-bind-spikes-to-qualified-docker-authority-per-run.md), and the
[normative Docker support contract](../contracts/empirica-docker-spike/v1/README.md). The support contract's internal `/1` does not add a legacy runtime surface.

An operator separately qualifies one exact local Unix Docker authority after the final tree is clean and committed.
`StartRun` binds either an exact qualified `docker-isolated-v1` or `docker-networked-v1`
qualification and execution digest pair, or
`spikes_unavailable`; existing runs never adopt a later current record. Qualified means bound, not live health. At host
session launch, `EMPIRICA_SPIKE_PROFILE` may be omitted (the core selects isolated) or set exactly to
`docker-isolated-v1` or `docker-networked-v1`; malformed configured values refuse before `StartRun`. This is
host-process launch authority only: author actions, prompts, tool payloads, plans, and children cannot select or
change it, and the chosen profile is retained in the immutable run binding. Pi's `GetArgument` author view and the
loopback observer expose the committed generic request/result evidence as explicitly read-only data: sealed plan and
input identities, bounded flat process/resource facts, model attribution, one natural exit and independent stream digests,
uppercase verdict, cleanup and postflight binding, but never raw output, credentials, host/staging paths, endpoints or
runtime/container identifiers. A closed
unavailable request admits no spike result: narrow or redesign the probe, continue research, or let an operator
requalify for a future new run. Never repeat blindly or use an ambient host-shell fallback. Empirica performs no Docker
installation, pull, daemon/VM start or repair, context/configuration switch, or permission change.

That containment is the inner spike's: the harness enforces it for the one verdict container it starts, and nothing
else. It is not whole-agent isolation. The host agent's own shell, Docker CLI and other tool bridges stay outside the
harness, and the skill's and this page's prohibitions on using them for experiments (the contract's
`evidence/spike/isolation` and `evidence/spike/outcomes` clauses) are guidance to the agent, not a security
boundary. Running the whole agent inside a VM is not a feature of this release: there is no reusable launcher, and
Empirica neither needs nor depends on Lima or any other VM.

The public `spike_request` carries exactly `kind`, `claim_id`, and a closed
`empirica.spike-plan-draft/2`; it contains exactly a familiar already-local image reference, exact
nonempty argv, repository-relative file/directory inputs, and a bounded environment map. It carries
no profile, resource, timeout, user, workdir, network, topology, service, alias, command string, host
path, Docker option, or framework policy. The host resolves immutable image ID and the Docker server's canonical native
platform (host-Python architecture is not an authority predicate), expands one captured `/inputs` tree, and owns the single verdict container plus every
security/resource/network decision. Never put credentials or secrets in environment values: request
artifacts persist values internally, and content-addressed plan identities can confirm guessed
low-entropy values although public views expose names only. Natural exit zero is `PASS`; nonzero is
`FAIL` except 137, which is unavailable. Timeout, output limit, OOM, identity, cleanup, or postflight
ambiguity also admits no result. The framework seals the exact 210-second whole-operation bound into
every immutable request artifact; historical projection reads that persisted fact rather than a
later framework constant.

The local-image resolver, capability authority, single-container Docker compiler, semantic static and terminal admission, immutable snapshot staging, bounded effects, reconstructing journal, exact-ID cleanup/recovery, production harness, and five-probe qualification are `/2`-native. Qualification and installation are deliberately separate operator commands. Ordinary production execution only reads a current exact `siffran.empirica.docker-spike-qualification-record/2` record through an exact `siffran.empirica.docker-spike-qualification-pointer/2`; an absent, legacy, malformed, or drifted record freezes spikes unavailable and is never repaired or migrated.

After Docker is already running and the operator has acquired a suitable local server-native Linux image, `make generic-docker-qualify-candidate PROFILE=<docker-isolated-v1|docker-networked-v1> IMAGE=<local-ref> DOCKER=<absolute-cli> OUT=<absolute-private-candidate.json> WORK=<absolute-private-work-root>` runs the five bounded probes and writes only the selected mode-0600 candidate. `DOCKER=` may name a symlink (a Homebrew or Nix profile `docker`); it is accepted only when it resolves to a canonical regular executable. `OUT=`, `WORK=`, and `SANDBOX_HOME=` must be canonical owner-controlled absolute paths and cannot contain comma or quote characters because Docker's mount input is CSV. `OUT=` names a new file: it must not exist yet, and its parent must already exist as a real directory (not a symlink) that you own with mode exactly `0700`; the command does not create it. The check runs when the candidate is written, after all five probes, so create the private directory first or a full qualification ends without a candidate. It never installs a record or pointer. Review that result, then separately run `make generic-docker-install-candidate PROFILE=<same-profile> CANDIDATE=<absolute-candidate.json> SANDBOX_HOME=<absolute-private-sandbox-home>` to revalidate the candidate against current semantic capabilities and implementation identity and atomically publish only the new `/2` record and pointer. The install command never qualifies, acquires an image, or touches a legacy namespace.

Qualification is explicit and profile-specific. Isolated uses Docker network
`none`; networked creates one private non-internal bridge for the single verdict container, allowing
outbound egress while publishing no ports or permitting host ingress. Production proves the exact owned bridge has no endpoints before start and the container is configured to it; qualification alone also proves sole membership while the probe is running. Qualification has five
mandatory probes: sandbox-realization PASS, natural-125 FAIL, output-overflow unavailable,
qualification-only five-second timeout unavailable, and profile networking. A networked `wget` failure has the specific `network-egress-unavailable` reason; OOM qualification is
optional. It requires memory, swap, CPU, and PID enforcement and an already-local server-native Linux image with `/bin/sh`, `cat`, `chmod`, `command`, `head`, `id`, `printf`, `sleep`, `test`, `touch`, and `wget`; it never pulls, installs, repairs, switches
context, or starts/stops the daemon or VM. Implementation, policy, endpoint, semantic capability,
platform, selected profile, image evidence, all five observations, scoped cleanup proof, execution
binding, and record identity are sealed; Docker patch/cgroup diagnostic strings, host-Python architecture, NCPU/MemTotal, optional security options, and CLI/Python bytes
are not installed semantic authority. Discovery scrubs `DOCKER_HOST`, so a rootless operator selects the rootless daemon with `docker context use rootless` (not `export DOCKER_HOST=unix:///run/user/$UID/docker.sock`) before qualifying and running; the qualified endpoint is the context's local Unix socket. A changed bound fact requires an explicit new candidate and install, and the new
record applies only to future runs. On macOS, Colima is the only supported engine: Docker Desktop is refused since Empirica 8.0.0, whatever its identity or socket. Finish every Empirica run with spikes in flight before you upgrade from a Docker Desktop install or switch Colima profiles, because a journal from another endpoint makes every new spike unavailable, and a Docker Desktop journal can then only be resolved by the exact-ID operator procedure below. Select Colima's context (`colima`, or `colima-<profile>`; its endpoint must be `~/.colima/<profile>/docker.sock` in the account's user-database home, which must equal `$HOME`). Keep `WORK=` and `SANDBOX_HOME=` under that home, because Colima shares only the home with its VM by default. Load the qualification and spike images into Colima's own image store. An endpoint with whitespace is refused on every host, so a home with a space cannot be used. A Homebrew or Nix `docker` CLI resolves to a versioned path, so qualify again after an upgrade removes the old one. The profile-owned `DOCKER_CONFIG` directory must remain empty; if a Docker CLI release writes metadata there, ordinary execution refuses with an instruction to inspect and remove the foreign entries, and the affected profile must be qualified and installed again. Whether any supported live Docker release writes such metadata remains a live-only qualification question.

An unavailable spike returns a Fault whose closed `reason` (for example `lifecycle-unavailable` or `cleanup-unavailable`) is explained, with every other agent-visible limit, in public-contract clause `evidence/spike/limits` (GetContract section `evidence/spike`). An unfinished operation is recovered automatically before the next spike on the same Docker daemon (same endpoint, server OS, and architecture), from the data its owner-only journal persisted, even after a plugin or engine upgrade or a requalification. A journal recorded under another endpoint fails closed, because its IDs belong to another daemon: after an endpoint switch every spike returns `cleanup-unavailable` until that journal is recovered on its own endpoint or resolved by the procedure below. When recovery stays stuck, follow the exact-ID operator procedure in the [support contract](../contracts/empirica-docker-spike/v1/README.md#private-stuck-operation-diagnosis), which covers recorded-ID, cidfile-only, and no-ID journals; nothing private is logged. Never clean by Docker name or label alone.

## Pi and pi-subagents

Empirica's independent audit runs through the external
[`pi-subagents`](https://www.npmjs.com/package/pi-subagents) extension; this package does **not**
bundle or load it. The Pi adapter is POSIX-only (macOS and Linux) because runtime provenance records
POSIX paths; Windows is not supported. Qualified spikes execute through the exact generic Docker backend
and preserve the plan's declared executable/argv without ambient host-shell fallback. Pi's 300-second
stdio deadline for an exact public spike request is only an outer transport margin around the
backend's 210-second operation; it does not extend the 120-second workload hard limit. Install the
runtime first, then the repository (which carries Empirica, the Methodologist, and the Empirica auditor
role):

```sh
pi install npm:pi-subagents@0.84.0
pi install git:github.com/obzenner/siffran
```

At `session_start` the Empirica adapter resolves the single extension that registered the `subagent`
tool from Pi's own tool inventory, reads that package's exact version, and binds its launch preflight.
It refuses to start or configure a run (with a `host.subagents_*` reason) when there is no `subagent`
tool, when the session's slash commands show more than one loaded `pi-subagents` package (Pi reports
only the first `subagent` registration, so a second copy is seen through its commands, not its tool),
or when the owner's package or version cannot be verified. A second copy is detected only while its
extension registers commands; Pi runs and reports the first registrant, and that is the one bound.
Supported `pi-subagents` versions are a range, `>=0.74.0,<1.0.0`, under the policy
`pi-subagents-foreground-audit-v1` (Pi `>=1.0.0,<2.0.0`). A version outside the supported range fails closed:
`/empirica` and `configure_run` are refused with `host.subagents_version_unsupported` before any run is
created. Inside the range a version is admitted by what the adapter observes of it, not by a list: its own
parameter schema must declare every field the audit launch sends (flat, as before 0.77.0; or compact, as from 0.77.0: `agent`, `task`, `model` and `async` at the top level and an `options` object that carries the rest), and its live launch preflight must resolve
the packaged auditor, the configured model and a fresh context, and its tool allowlist may hold only the tools the profile's `audit_child_tools` allows. A version in the table below has a checked-in
compat record and is *reviewed*. Any other version in the range is admitted by observation, recorded as `reviewed: false`
and shown on every run view while it stays unreviewed (`host: pi-subagents <version> (not reviewed; preflight passed)`);
because nobody has reviewed its actions, a `subagent` action runs during a run only if some reviewed version has that
name and the classifier calls it read-only (`list`, `status`, `models`, ...); launches are classified as usual. `make empirica-subagents-matrix-update` lists releases newer than the newest
reviewed one; reviewing one means adding its compat record, preflight fixture and classifier cases.

From 0.77.0 `pi-subagents` publishes the compact `subagent` schema: `agent, task, workflow, args, async, model, cwd, worktree, output, action, id, message`
at the top level and every other field inside one `options` object. For a package that does, the record names where each audit-launch parameter is declared
(`launch_parameter_placement`, read from the package's own `SUBAGENT_OPTION_KEYS`), and the audit launch writes each parameter in that one place and never
in both: `task`, `model`, `async` at the top level, `agentScope`, `context`, `acceptance`, `timeoutMs` and `toolBudget` inside `options`. An author-supplied
`options`, or a launch form hidden in `options` (`script`, `workflowScript`, `resume`, ...), is refused during a run. Versions `0.74.0`-`0.76.1` are unchanged.

| `pi-subagents` | Pi floor (supported) | Status |
|---|---|---|
| `0.74.0` | `>=1.0.0` | reviewed |
| `0.75.0` | `>=1.0.0` | reviewed |
| `0.76.1` | `>=1.0.0` | reviewed; the repository's development pin |
| `0.77.0` | `>=1.0.0` | reviewed |
| `0.78.0` | `>=1.0.0` | reviewed |
| `0.79.0` | `>=1.0.0` | reviewed |
| `0.79.1` | `>=1.0.0` | reviewed |
| `0.79.2` | `>=1.0.0` | reviewed |
| `0.80.0` | `>=1.2.0` | reviewed |
| `0.81.0` | `>=1.2.0` | reviewed |
| `0.82.0` | `>=1.2.0` | reviewed |
| `0.82.1` | `>=1.2.0` | reviewed |
| `0.83.0` | `>=1.2.0` | reviewed |
| `0.83.1` | `>=1.2.0` | reviewed |
| `0.84.0` | `>=1.2.0` | reviewed |

"Requires Pi" is each release's own declared `@earendil-works/pi-ai` peer, raised to the floor of the supported Pi interval (1.0.0, which every reviewed release's peer is below). It is
recorded in [`plugins/empirica/adapters/pi/compat/`](../plugins/empirica/adapters/pi/compat/) and checked against this table.

Install the newest reviewed version and pin the exact
version, as in the commands above; an unpinned install may resolve to a release outside the range, which is
refused, or to an unreviewed one inside it, which runs with only the reviewed read-only `subagent` actions allowed during a run.

## Pi commands and tools

Restart Pi after installation, or run `/reload` in an existing session. Available commands include:

```text
/think <intent>                 # structured Methodologist workflow
/think --simple <intent>        # original single-prompt Methodologist mode
/empirica <goal>                # start a durable Empirica v2 workflow
/empirica-ui                    # open the observer UI for your store
empirica_observe                 # tool: route, graph, configure_run, investigate, research, spike_request, freeze
empirica_read                    # tool: complete RunView, argument, contract
report_convergence               # tool: guarded terminal decision
```

The Pi adapter binds `empirica.empirica-auditor` as a foreground child, correlates
its `tool_result`, and admits trusted facts through non-model-callable private ingress.
It ignores requested result-model metadata and binds identity to the final native assistant
record in the exact host-generated child session when that record produced the admitted verdict.
Missing or ambiguous session evidence blocks. Pi also has no native completion veto; call
`report_convergence` before any status claim.

To update later:

```sh
pi update --extensions
```

For local development, install the checkout instead:

```sh
pi install "$(pwd)"
```

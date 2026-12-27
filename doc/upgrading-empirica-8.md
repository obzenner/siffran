# Upgrading to Empirica 8

Empirica `8.0.0` keeps public wire `empirica/v2`, persisted state `empirica.run/4`, observer view
`empirica-ui-view/v1` and the human-decision document kind `empirica.hitl/1`. Nothing about runs, their
state or their forms changes. The major version is for three changes to where Empirica runs:

* on macOS, the spike sandbox supports **Colima only**; Docker Desktop is refused;
* the runtime needs **only `python3` 3.9 or newer and its standard library**; nothing is installed for it;
* **Codex is removed** from both plugins. Methodologist moves to `1.0.0` for the same reason.

Install the matching Claude or Pi package as a unit; do not mix plugin sources or vendored contracts from
different builds.

## Who is affected

* **Every operator with an installed spike qualification.** It was made by 7.x code, and the qualification
  record is bound to the implementation it was made with. Under 8.0.0 it no longer resolves.
* **macOS operators who qualified Docker Desktop.** That authority is not supported any more, so it cannot be
  qualified again.
* Anyone who installed Python packages (`jsonschema`, `referencing`) for Empirica: they can be removed.
* Anyone using either plugin from Codex: there is no Codex package any more.

* **Every operator, including those who never ran a spike.** `/empirica` now checks the machine before it creates a
  run and refuses when the spike sandbox for the run's profile is missing or does not resolve (ADR-0075). Spikes are
  decided by the evidence as a run goes, so a run that starts without one cannot finish if it needs one. Qualify the
  profile your runs launch with (below), then run the `empirica-preflight` skill (`make empirica-preflight` in a
  checkout) to see every remaining failure and its fix.

## Qualify the spike sandbox again

A spike binding is resolved and revalidated at every use against the qualification record it was bound to.
Because 8.0.0 is a different implementation, every 7.x record fails that check with *implementation identity
drifted*. A run already in progress therefore keeps its state and its claims, but its spikes are unavailable
(an unavailable fault, never a fallback to the host shell). The run never adopts a later record, so finish it
without spikes or start a new one.

After installing 8.0.0 and committing your tree, qualify and install each profile you use, as before:

```sh
make generic-docker-qualify-candidate PROFILE=docker-isolated-v1 IMAGE=<image> DOCKER=<docker cli> OUT=<new file> WORK=<dir>
make generic-docker-install-candidate PROFILE=docker-isolated-v1 CANDIDATE=<that file> SANDBOX_HOME="$HOME/.empirica-plugin/sandbox"
```

Repeat with `PROFILE=docker-networked-v1` if your runs launch with `EMPIRICA_SPIKE_PROFILE=docker-networked-v1`; only the profile a run launches with is required. The operator steps and their arguments are unchanged; see [hosts](hosts.md#empirica-8-spike-authority) and
the [normative Docker support contract](../contracts/empirica-docker-spike/v1/README.md). The new
installation applies to runs started after it.

From 8.0.0 a record is bound only to the code that drives Docker: the sandbox modules and the contracts they read,
not the Claude or Pi adapters, the MCP server or the observer (ADR-0071 amendment). An update that leaves the sandbox
unchanged keeps your records; one that changes it shows *made for another Empirica build* in `empirica-preflight`,
and you qualify again.

## Check the machine before the first run

`/empirica` runs the `empirica-preflight` skill's check before it starts. It refuses on any `FAIL` and names the failed
checks. Run the skill yourself to see all of them with their fixes: `/empirica:empirica-preflight` on Claude,
`/skill:empirica-preflight` on Pi, or `make empirica-preflight` (`PI_HOST=1` for Pi) in a checkout. It checks:
- the Python floor and the runtime;
- the host version;
- on Claude, the MCP server; on Pi, Node 22.6;
- the state home;
- git and the project's work tree;
- the spike sandbox for the run's profile, and its journals;
- on Claude, an auditor distinct from the author.

A passing result is reused for up to seven days while nothing it depends on changes. The spike sandbox, the project
and the auditor are checked again at every start.

## macOS: Colima instead of Docker Desktop

On macOS the qualified authority must be a Colima profile socket in the operator's own home
(`~/.colima/<profile>/docker.sock`, with Docker context `colima` for the default profile and
`colima-<profile>` for any other), serving a genuine Docker Engine. Qualification refuses Docker Desktop by its server identity and by its socket, including Docker
Desktop reached through a Colima-named socket. Linux rootful and rootless Docker Engine are unchanged.

To move a Mac from Docker Desktop:

0. **Before upgrading, let every spike running against Docker Desktop finish.** An unfinished spike operation
   from an older build is recovered by the new build only on the same endpoint, and 8.0.0 refuses Docker
   Desktop's, so Empirica cannot recover it. If one is left, resolve it by the exact-ID operator procedure in
   the [support contract](../contracts/empirica-docker-spike/v1/README.md). Unfinished operations on Colima
   or Linux are recovered as before.
1. Install Colima and a Docker CLI, start a Colima profile and select its context (`docker context use colima`).
   Empirica does none of this: it never installs, starts, switches or repairs Docker.
2. Make the image your probes use available in that engine (`docker pull …`). Images in Docker Desktop's
   engine are not shared with Colima's.
3. Qualify and install again, as above.

Apple-silicon (arm64) Colima is the tier-1 cell. Intel (amd64) Colima is tier 2: it is checked against
representative fixtures, not qualified on hardware for every release. [ADR-0071](adr/0071-bind-spikes-to-qualified-docker-authority-per-run.md)
records the decision and the release qualification.

## Python: nothing to install

Empirica's hooks, MCP server and Pi bridges start a bare `python3`. 7.x imported `jsonschema` and `referencing`
when it loaded, which a stock interpreter does not have. 8.0.0 validates its contracts with its own Draft 2020-12
validator for the schema keywords Empirica's contracts use, and imports nothing outside the standard library
([ADR-0074](adr/0074-run-the-empirica-runtime-on-a-stock-python3-3-9-with-the-standard-library-only.md)).

The floor is Python 3.9, so macOS's own `/usr/bin/python3` is enough. A `python3` older than 3.9 is not
supported. Packages you installed for 7.x are no longer used and can be removed.

## Codex is removed (Empirica 8.0.0, Methodologist 1.0.0)

Empirica had not been available on Codex since 5.0.0. Its Codex package, adapter, hooks and host profile were
still in the tree, unused, and are now deleted. Methodologist's Codex package and the Codex marketplace
(`.agents/plugins/marketplace.json`) are deleted too. Methodologist on Claude Code and Pi is unchanged: its MCP
server moved from `adapters/codex/` to `adapters/mcp/`, and the plugin's `.mcp.json` points there.

The `codex-cli` host profile no longer exists in `host-profiles.json` or `public-tools.json`. A run with no human
to ask (a delegated, non-interactive run) behaves as before. See the
[ADR-0069 amendment](adr/0069-admit-hosts-and-audit-runtimes-by-range-and-observed-capability.md).

## The observer UI is redesigned

8.0.0 also carries the observer redesign: Mission control rows, a rail and a run sheet beside the Universe,
readable type and the Catppuccin palette, plus the UI fixes prepared as 7.2.1 (which was not released on its own).
Each page line now carries its run's claim progress (`progress` in `empirica-ui-view/v1`); the observer and the
UI ship together, so nothing needs to be done.

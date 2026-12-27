---
number: 71
title: Bind single-container spikes to qualified Docker authority per run
status: accepted
date: 2026-10-16
tags:
- empirica
- sandbox
- docker
- security
- state
links:
- target: 30
  kind: Amends
- target: 67
  kind: Amends
---

# Bind single-container spikes to qualified Docker authority per run

## Context and Problem Statement

Empirica needs deterministic experiments without granting model-authored text host-shell or Docker authority. Mutable image tags, runtime/profile changes, capture drift, ambiguous cleanup, and controller crashes must not create false evidence. The unreleased multi-container candidate was too complex for a broad-adoption MVP and was directly replaced before Empirica 6 release.

Empirica `6.0.0` keeps public wire `empirica/v2`, state `empirica.run/3`, and observer `empirica-ui-view/v1` as independent version axes.

## Decision Drivers

* Authors need a familiar local image reference, exact argv, optional repository inputs, and environment overrides—not Docker concepts.
* Every privilege, mount, resource, network, timeout, lifecycle, and destructive action must remain host-owned.
* Tags and ID prefixes must resolve once to immutable local daemon identity before effects.
* Security-relevant Docker semantics matter; cosmetic or unknown serialized fields do not.
* Timeout, exit 137, OOM, output overflow, capture/authority drift, and cleanup ambiguity must produce unavailable, never PASS/FAIL.
* Qualification must be capability-based and usable on local Linux Engine and Docker Desktop macOS hosts.

## Considered Options

* Host-shell execution (rejected: no sandbox or immutable authority).
* Command-string or authored Docker options (rejected: ambient privilege and parsing authority).
* Multi-container authored topology (deferred: excessive author surface and qualification complexity for MVP).
* One host-sealed verdict container under a run-bound qualified profile (chosen).

## Decision Outcome

The authoritative detailed decision is [Empirica 6 single-container Docker spike MVP](../design/specs/empirica-6-docker-spike-mvp.md). It directly replaces the unreleased multi-container plan; there is no old-draft loader, schema, translation, compatibility, or migration path.

The public spike action contains exactly `kind`, `claim_id`, and `empirica.spike-plan-draft/2`, whose five fields are `schema`, `image`, `argv`, `inputs`, and `environment`. The host resolves local immutable image identity and native canonical platform, expands and captures declared repository paths, seals framework policy/profile/runtime facts, and commits the request before mutating effects.

One verdict container runs as uid/gid 65534 in `/work`, receives one read-only `/inputs` tree, framework-owned `/work`, `/tmp`, and shm storage, `min(2, NCPU)` CPU, 2-GiB memory/no extra swap, 256 PIDs, fixed ulimits, independent 1-MiB streams, and a 120-second production deadline. Isolated uses network none; networked uses one private non-internal bridge without host ingress. The author controls none of these facts.

Natural zero is PASS; natural nonzero except 137 is FAIL. Exit 137 and every substrate ambiguity are unavailable. Only recorded full IDs grant cleanup authority, and only their exact absence is required; unrelated Docker activity is irrelevant.

`StartRun` still selects one exact qualified host profile or freezes spikes unavailable. Runtime never pulls, builds, loads, logs in, changes Docker configuration/permissions, or silently changes a run's authority. Qualification uses an operator-supplied already-local capability image and five fast profile-specific probes, and publishes authority only after exact owned-resource cleanup.

Development probes informed this amendment but are not qualification or release evidence; their local bundle manifest has SHA-256 `7ac2c9d9a37c2afa71967a9f65124c613bdb9b7748ee65a1bc066e4405acd575`. The accepted requirement source digest is `0c5c438e35794d74e6b94950a529e915fbbcb0a0c8aafb12af979eeaf4d1da0f`; the repository-owned design record carries the durable decision.

## Consequences

* Good, because the author surface is five familiar fields with no Docker authority.
* Good, because immutable image resolution prevents tag movement between sealing and execution.
* Good, because semantic admission tolerates harmless Docker representation differences while retaining security invariants.
* Good, because unrelated Docker activity no longer invalidates a spike or qualification.
* Bad, because multi-container/service experiments are deferred.
* Bad, because cross-architecture images and declared image volumes are unavailable in the MVP.
* Bad, because broad support still requires the documented Tier-1 host/store acceptance matrix.

## Confirmation

Pure draft/plan tests prove exact closure, local-reference syntax, canonical path/environment handling, fixed policy, host-sealed image/platform/capture facts, exit-137 semantics, and source rejection of the removed multi-container surface. Later checkpoints must implement and qualify image resolution, transaction integration, semantic Docker effects, five-probe authority, recovery, and public observer/UI projections before release acceptance.

## Amendment (2026-10-22): the later checkpoints are implemented and qualified

This amendment records the current state; the Confirmation above is left as written. The checkpoints it names as later work are implemented, and each is held by a Make target that needs no Docker daemon: image resolution and local authority (`make empirica-generic-authority-check`), transaction integration (`make empirica-transaction-check`), semantic Docker effects, admission and staging (`make empirica-docker-planner-check`, `make empirica-generic-staging-check`, `make empirica-generic-harness-check`), recovery from the reconstructing journal (`make empirica-generic-execution-check`, whose tests crash at every effect and recover in every cidfile and create form), five-probe authority (`make empirica-generic-qualification-check`), production composition (`make empirica-bridge-composition-check`), and the public observer/UI projections (`make check-observer`, `make contract-check`, `make check-ui`). `doc/testing.md` lists them: `check-observer`, `contract-check` and `check-ui` under "Fast contributor gate", the others under "Targeted integration diagnostics".

Live qualification stays operator-led (`make generic-docker-qualify-candidate`, then `make generic-docker-install-candidate`). On 2026-10-21 both profiles, `docker-isolated-v1` and `docker-networked-v1`, passed the five probes on Docker Desktop 4.90.0 / Engine 29.7.2, arm64, with `alpine:3`. A qualification binds the implementation digest it ran against, so a later change to any source in the authority implementation manifest invalidates it and requires requalifying before release acceptance.

## Amendment (2026-12-18): a Colima-shaped endpoint on macOS is admitted, not yet qualified

The macOS identity check admitted only Docker Desktop. It now also admits an endpoint with Colima's shape: exactly `unix://<account home>/.colima/<profile>/docker.sock`, with context `colima` for profile `default`, else `colima-<profile>`, where the account home comes from the user database (the lookup the Docker CLI makes when discovery runs it without `HOME`), never `$HOME`. The gate checks that shape, not which engine serves the socket; a Docker-branded engine behind a Colima-shaped socket is admitted, and only the five qualification probes are evidence for what it does. Every other macOS endpoint is refused, including `COLIMA_HOME`, an XDG config directory, a home of `/`, an account with no user-database entry, and profile names outside the gate's grammar (alphanumeric runs joined by single `.`, `_` or `-`). That grammar is a shape rule, not Lima's naming rule: it admits some names Colima never creates, such as `x.yml`. Linux hosts are unchanged. `test_generic_authority.py` holds both directions. Each of nine guard mutations (the user-database lookup, its failure without a `$HOME` fall-back, no home, root home, socket name, depth, profile grammar, context mapping, the Darwin condition) fails a test. If `$HOME` differs from the user-database home, the gate refuses Colima, because Colima places its socket under the `$HOME` it started with; this fails closed.

This is an admission rule, not support evidence. The two `colima-macos` release cells (arm64 and amd64) stay `live-qualification-required` until an operator runs both profiles' five probes on Colima. The gate does not check architecture, so an emulated x86_64 VM on Apple Silicon is admitted too; only qualification shows whether it meets the probe timeouts.

The change touches `generic_authority.py`, which is in the authority implementation manifest, so every installed record (Docker Desktop and Linux included) must be qualified and installed again before spikes run.

A pending journal from another endpoint makes every new spike unavailable (`cleanup-unavailable`). This holds from Docker Desktop to Colima, from one Colima profile to another, and from Colima back to Docker Desktop. Recovery runs only after the current endpoint's own record resolves, so Docker Desktop must first be qualified and installed again (the digest changed) and run one spike before it recovers its journals. No documented procedure recovers them once Docker Desktop is removed, so finish spike runs before removing it.

Colima shares only `$HOME` with its VM by default (older Colima also mounted `/tmp/<profile id>`), over virtiofs with `vmType: vz` and over sshfs with `qemu`. Qualification's `WORK=` root and `SANDBOX_HOME=` must therefore lie under the home.

## Amendment (2026-12-27): macOS supports Colima only

Docker Desktop is no longer a supported macOS host (Empirica 8.0.0, a breaking change). The macOS gate admits only the Colima endpoint shape of the 2026-12-18 amendment; Docker Desktop's identity (`PlatformName`/`OperatingSystem` naming Docker Desktop) admits nothing, and its default sockets (`~/.docker/run/docker.sock`, `/var/run/docker.sock`) are refused like any other non-Colima macOS endpoint. Linux hosts are unchanged. The refusal reads `macOS support requires a Colima profile socket in the account's home`.

The reason is operator cost: qualifying two macOS engines doubles the live matrix (Docker Desktop had three cells and two image stores) for no difference in the sandbox guarantees, which come from the five probes, not from the engine's brand. Colima on arm64 becomes the tier-1 macOS cell and Colima on amd64 stays tier 2; both remain `live-qualification-required`: every installation qualifies its own engine with both profiles' five probes. The 2026-10-21 Docker Desktop qualification is historical evidence only.

The change touches `generic_authority.py`, so every installed record must be qualified and installed again. A Docker Desktop record can no longer resolve, so its pending journals cannot be recovered by Empirica: finish every Docker Desktop spike run before upgrading, or resolve its journals by the exact-ID operator procedure in the support contract. The pinned `docker info` fixture is now a live Colima 0.10.3 capture (vz, Engine 29.5.2, CLI 29.10.2, arm64, containerd store).

Release qualification (8.0.0, 2026-12-27, commit cb5c115, implementation digest `sha256:679b402e…`): the tier-1 cell, Colima 0.10.3 (vz) default profile on arm64, Engine 29.5.2, CLI 29.10.2, containerd store, image `alpine:3`. Both profiles qualified and installed: `docker-isolated-v1` record `sha256:25d7639f…`, `docker-networked-v1` record `sha256:723b3fa1…`. In each, all five probes (realization PASS, natural-125 FAIL, output-overflow UNAVAILABLE_OUTPUT_LIMIT, timeout UNAVAILABLE_TIMEOUT, network-profile PASS) returned the expected outcome with cleanup proven, and no container remained. The amd64 cell was not run on hardware.

## Amendment (2026-12-27): a missing spike authority refuses the start

A run no longer starts on a machine without a working spike sandbox for its profile (ADR-0075). The resolver's
degraded mode (`GenericSpikesUnavailable`, spikes refused as unavailable) is unchanged inside a run, where an engine can
still stop or drift. But `/empirica` first runs the empirica-preflight gate, which resolves the run's profile through
`GenericAuthorityResolver` and refuses the start when it does not resolve. Every installation therefore qualifies the
profile its runs launch with before the first run. The other profile is qualified only for runs that use it.

## Amendment (2026-12-27): a record binds the code that drives Docker, not the host transport

The implementation manifest used to be the closure of every host entry point (`.mcp.json`, the MCP server, the bridge,
the Claude transport, the Pi bridge and extension) plus the qualification module and every vendored contract: 109 files.
Its rationale was that the whole `ObserveAction` path, including the Pi response guard, is part of what a spike result
means. But the five probes never run through that path: they run `generic_qualification.py` and the sandbox modules.
So a record vouched for transport code it had not exercised, and every edit to a Pi UI module or a Claude hook
translator invalidated every installed record. In one day of 8.0.0 work, Colima was qualified three times for changes
that could not alter what reaches Docker.

The manifest is now the closure of `adapters/sandbox/generic_qualification.py` (the probes),
`adapters/sandbox/generic_harness.py` (the coordinator every production spike runs through; the probes reach the same
planner, execution, effects, journal, staging and authority modules), and the five vendored contracts the runtime
protocol reads by path, among them the spike plan draft schema and the spike limits: 50 files. The rule is in
`doc/testing.md` and `make empirica-manifest-check` derives it.

The invariant is unchanged: a spike runs only when an installed record resolves against the exact sandbox code and
contracts that will drive Docker, and a change to any of them still invalidates every record. What leaves the binding is
the host side: the MCP server and its ceiling in `.mcp.json`, the bridge (whose sandbox wiring
`make empirica-bridge-composition-check` pins), the Claude and Pi adapters and the observer. They stay guarded by the
deterministic suites and the native qualification smoke, which are the checks that exercise them.

The narrowing changes the implementation digest, so every installed record must be qualified and installed again once.

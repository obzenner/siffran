---
number: 74
title: Run the Empirica runtime on a stock python3 3.9 with the standard library only
status: proposed
date: 2026-12-27
tags:
- empirica
- runtime
- hosts
- python
---

# Run the Empirica runtime on a stock python3 3.9 with the standard library only

## Context and Problem Statement

Every host starts Empirica as a bare `python3`: the Claude Code hooks (`hooks/hooks.json`), the Codex hooks, the Pi
extension's two bridges and the MCP server. Nothing installs packages for Empirica's users. Yet the runtime imported
the third-party `jsonschema` and `referencing` at module load (`application/protocol.py`, `application/run_state.py`,
`adapters/governance.py`, `adapters/public_tools.py`). Only the repository's own `.venv` had them, through
`make dev-install`. On a clean interpreter every one of the 15 entry points exited 1 with
`ModuleNotFoundError: No module named 'jsonschema'`, which each host swallowed or garbled. That is the unexplained
failure users reported.

Under it sat a second trap. On macOS a host started from the Dock, Finder or Spotlight does not read the shell
profile that puts nix, brew or pyenv on `PATH`, so its bare `python3` is `/usr/bin/python3`, Python 3.9.6. The runtime
also needed 3.10 at run time, although it compiled as 3.9: a module-level `Present[T] | Absent | Corrupt` in
`core/records.py`, `@dataclass(slots=True)`, `zip(strict=True)` in the vendored obligations, and the one-argument
`traceback.print_exception` in the observer.

Which Python, and which packages, may Empirica's runtime assume?

## Decision Drivers

* It must work on a clean machine on every host, with no `pip install` and no network.
* It fails closed (ADR-0060), so validation may not become weaker or optional when a package is missing.
* The floor is the interpreter most users actually get: stock macOS `/usr/bin/python3`, 3.9.
* Any remaining failure must be one actionable sentence, never a traceback.
* The check must be executable (`make`), so it holds for the next author too.

## Considered Options

* Install at run time: `uvx`/`uv run --with`, or a `SessionStart` venv in `$CLAUDE_PLUGIN_DATA`, as Anthropic's
  `security-guidance` plugin does for its optional agent SDK.
* Vendor a validator package: current `jsonschema` (needs `referencing` → `rpds-py`, a compiled Rust extension),
  `jsonschema` 4.17.x (pure Python, but with `attrs` and `pyrsistent`, on an unmaintained line), or `fastjsonschema`.
* A small in-tree Draft 2020-12 validator for exactly the keywords the shipped schemas use, with `jsonschema` kept as
  the dev-time reference it is compared against (chosen).

## Decision Outcome

Chosen: the runtime imports the Python standard library only, and runs on Python 3.9 or newer.

* `core/json_schema.py` validates Draft 2020-12 for a closed vocabulary: the keywords the run-time schemas use, plus
  a few neighbours (the exclusive bounds, `patternProperties`, `minProperties`, `dependentRequired`). It follows
  `jsonschema`'s semantics: `pattern` is `re.search`, booleans never equal numbers, an integral float is an integer,
  and `unevaluatedProperties` collects annotations from valid applicators only. A schema with any other keyword, a
  `$ref` that is not a local JSON pointer, a nested `$id` or another draft is refused when the validator is built
  (`SchemaError`). So a keyword nobody implemented can never pass silently. The `referencing` registry is gone: no
  run-time schema refers outside itself.
* `jsonschema` stays a pinned dev tool. `tests/test_json_schema.py` (in `check-core`) validates every schema the
  runtime validates against (the vendored v2 request, response and state schemas, each of their `$defs`, and the
  public-tool schemas) against every JSON fixture in the repository, and fixed-seed mutations of each accepted one,
  with both validators. Random schemas over the whole supported vocabulary (fixed seed) cover the combinations those
  schemas do not contain. Any disagreement fails. Unit cases pin each keyword and each refusal against the reference.
  Contract schemas only scripts read (with `jsonschema`), such as those with cross-file `$ref`, are out of scope.
* `core/__init__.py` declares `PYTHON_FLOOR = (3, 9)`. Below it, every entry point prints one line naming the
  interpreter and its version and exits 1. Every entry point reaches `core` first (`adapters/__init__.py` imports it
  first).
* `make empirica-runtime-check` (in `check-static`, `scripts/check_runtime_python.py`) runs on `BASE_PYTHON` and on
  `FLOOR_PYTHON` (default `/usr/bin/python3`), each under `-I -S`. It imports every run-time module, resolves every
  name any of them imports (lazy imports too) to the plugin or that interpreter's standard library, starts all 15
  entry points without a traceback, and checks the one-line message below the floor. It fails when no interpreter
  at the floor is given, unless `EMPIRICA_ALLOW_SKIP=1`. Its own negative controls live in
  `scripts/tests/test_check_runtime_python.py`.
* `scripts/check_implementation_manifest.py` admits no third-party distribution (`PYTHON_EXTERNAL` is empty).
* The tests are dev code. They run on the dev interpreter, which may use `jsonschema` and Hypothesis. The suites that
  need it require `dev-python`. That the runtime needs nothing else is the gate's job, not an accident of which
  interpreter the tests ran on.

### Consequences

* Good, because Empirica works on a stock Mac with nothing installed, on every host. The failure users saw cannot
  recur without failing `make check`.
* Good, because validation stays strict and fail-closed, offline, with no first-run fetch and no compiled code.
* Bad, because the project owns a validator of about 450 lines. It is bounded by a closed vocabulary that refuses
  growth by accident, and pinned to the reference by the differential test. A schema author who needs a new keyword
  must implement it there, with its reference case.
* Bad, because the runtime may not use 3.10+ language or library features. The gate catches 3.10+ syntax, anything
  evaluated at import time and 3.10+ standard-library modules on the floor interpreter. It does not catch a 3.10+
  call or argument inside a function body that the entry points' `{}` start does not reach (`zip(strict=)`,
  `bisect(key=)`, `isinstance(x, A | B)`): those rely on review, and no behaviour test runs on 3.9.
* Neutral, because the first error message is `jsonschema`-like but not byte-identical. Only `public_tools` shows it,
  to the model.

### Confirmation

`make check` (which runs `empirica-runtime-check` and `test_json_schema`) green on a machine with `/usr/bin/python3`
3.9.6.

## Pros and Cons of the Options

### Install at run time

* Good, because it uses the real `jsonschema`.
* Bad, because it needs uv (or pip) and the network on first run, and each host would need its own bootstrap. If the
  bootstrap fails, a fail-closed gate is down entirely, not degraded. Fine for an optional feature, wrong for a gate.

### Vendor a validator package

* Good, because it reuses maintained code, where a maintained candidate exists.
* Bad, because current `jsonschema` needs `rpds-py`, a compiled extension that cannot be vendored as source.
  `jsonschema` 4.17.x pulls in `attrs` and `pyrsistent` on a line that gets no fixes.
* Bad, because `fastjsonschema` (maintained, BSD-3-Clause) implements drafts 4, 6 and 7, with only part of 2019-09:
  no `unevaluatedProperties`, which the identity schemas close with, and no `prefixItems`. Its current release needs
  Python ≥ 3.10. Using it would reshape the public contracts to suit a library.

### In-tree validator (chosen)

* Good, because it has no dependency, a 3.9 floor and a closed, refused-by-default vocabulary.
* Bad, because the project maintains it (see Consequences).

## More Information

ADR-0043 vendors the runtime contracts into the plugin. This record makes their validator travel with them.
Anthropic's `claude-security` plugin takes the same stance for its hooks: `-IS`, a 3.9 floor, and a one-line banner.

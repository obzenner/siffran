# Host capabilities

Read this file only after the `investigate` witness is admitted and a capability failure needs
diagnosis. Capability claims come from the registered profile, its qualified compatibility range,
and the live adapter surface—not generic host documentation or exact equality with one
qualification build. The registry owns compatibility numbers; exact observed versions are recorded
in the run.

The registered host profile defines the required surfaces, and Pi's start refusals and the audit-time `host.*`
reasons name what is missing. Dated-snapshot
simulated tests do not establish installed support. Hosted WebSearch may be invisible to
`PreToolUse`; that sensor gap never proves research ordering.

## Machine readiness

`/empirica` starts a run only on a machine that passes the `empirica-preflight` skill's check: the Python floor, the
runtime, the host version, the MCP server (Claude), the state home, git and the project's work tree, the qualified spike
sandbox for the run's profile with its journals, and an auditor distinct from the author. A refused start
names the failed checks; the skill prints each with its fix. Applying a fix is the user's decision.

## Fail-closed project identity boundary

If a `.git` directory/file marker exists but Git project identity cannot be resolved (including
`safe.directory` / dubious ownership refusal, unavailable Git, or empty/error output), hooks
block even an apparently inactive session. Without stable project identity they cannot safely
rule out an active Empirica run. This accepted fail-closed behavior is not a `no_run` fallback;
repair project access outside the governed author session. No global Git setting change is part
of approval or qualification.

## Capability failure output

```text
Empirica cannot execute on <exact host profile>.
Missing capability: <typed operation or lifecycle>.
Observed surface: <tools/events actually available>.
Run status: <none | active handle that cannot progress>.
No convergence claim was made.
```

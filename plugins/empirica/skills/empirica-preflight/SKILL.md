---
name: empirica-preflight
description: "Check that this machine can run Empirica, spikes included, and print each failed invariant with its fix. /empirica runs the same check before it starts and refuses on a failure; use this to see why, or to get ready before a run."
allowed-tools: Bash Read
compatibility: Claude Code >=2.1.278,<2.2.0; Pi >=1.0.0,<2.0.0; python3 3.9 or newer.
---

# Empirica pre-flight

Run the check with the `python3` your host gives its hooks, from the project directory, naming the host:

```sh
python3 <this skill's directory>/scripts/preflight.py --host claude   # or: --host pi
```

On Claude the skill's directory is `${CLAUDE_PLUGIN_ROOT}/skills/empirica-preflight`.

Report the output to the user as it is: one line per invariant (`PASS`, `WARN`, `FAIL`, or `SKIP` when the host checks it at start), with the fix under each `WARN` and `FAIL`, and the last line saying whether Empirica can run here.

- Do not apply a fix yourself. Installing software, starting Colima, qualifying a sandbox or changing settings is the user's decision; name the fix and stop.
- Do not edit or delete the record the check writes under `$EMPIRICA_HOME/preflight/`. It grants nothing; `/empirica` rechecks the live invariants on every start.
- Once every line is `PASS`, `WARN` or `SKIP`, the user can start a run with `/empirica <goal>`.

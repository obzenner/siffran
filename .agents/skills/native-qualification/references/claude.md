# Claude Code

- Launch (after explicit go): `make claude-dev CLAUDE=/absolute/supported/claude ARGS="--debug-file /absolute/evidence/claude.debug.log"`.
- Claude needs native MCP form elicitation; that is how the human is asked inside `report_convergence`.
- Activation is the user command `/empirica:empirica <goal>`. A model-invoked skill or read, or ordinary pasted chat,
  does not activate.
- Auto (every mode): nobody is asked about evidence, so the Stop blocks (exit 2) with the core's real reason, an evidence wait included. Deliberative: when the only blocker is a human confirmation, the turn ends with `paused_for_evidence`; any other reason pauses.
- A Stop continuation (`stop_hook_active: true`) is ended by control mode (ADR-0068, `HX-STOP-03`). Claude's own cap of
  eight continuations is a host limit, never the plan. Ledger rows: `stop_flag_reset`, `stop_pause_rendering`,
  `stop_unattended_directive`, `stop_host_cap`.
- Reviewer configuration: see the [operator facts](../../../../doc/governance-operations.md) and the [governance guide](../../../../plugins/empirica/skills/empirica/references/governance.md).
- `restore_after_compaction`: the Stop hook converges a run with nothing left to do at any turn end, so ask the author to
  run `sleep 600` after the passing audit; the human presses Esc while it runs, then `/compact`. A sleep that ends on its
  own ends the turn and converges the run first (Q4).
- Settings to snapshot and restore: `/model` rewrites `model` in `~/.claude/settings.json`. Settings `env` must reach
  hooks and MCP; the recorded entrypoint is `cli`.
- Retained admission log: `make empirica-claude-mcp-log-check LOG=/absolute/evidence/claude.debug.log`.
- Methodologist sanity: `/methodologist:think`.
- `reviewer_preflight_refusal` cannot be induced on Claude without changing user settings while another Claude family is
  pinned; record it `NOT_REACHED` with that reason.

// The readiness gate's verdict reading (ADR-0075): only an exact `ok: true` lets /empirica start.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import * as path from "node:path";

import { READINESS_ADVICE, readinessReason, readinessScript, scriptReadinessGate } from "../src/readiness-gate.ts";

test("an ok verdict is ready; a failed one names up to three checks and the skill", () => {
  assert.equal(readinessReason(JSON.stringify({ ok: true, failed: [], warnings: [] })), null);
  assert.equal(readinessReason("log line\n" + JSON.stringify({ ok: true }) + "\n"), null, "the last line is the verdict");
  const failed = [1, 2, 3, 4].map((n) => ({ id: `c${n}`, detail: `d${n}`, status: "FAIL", fix: "" }));
  const reason = readinessReason(JSON.stringify({ ok: false, failed }));
  assert.equal(reason, `this machine is not ready (c1: d1; c2: d2; c3: d3). ${READINESS_ADVICE}`);
  assert.match(readinessReason(JSON.stringify({ ok: false, failed: "x" })) ?? "", /a check failed/);
});

test("no verdict, a malformed one, or a non-boolean ok refuses", () => {
  for (const stdout of ["", "not json", "[true]", "null", JSON.stringify({ ok: "yes" }), JSON.stringify({ failed: [] })]) {
    assert.match(readinessReason(stdout) ?? "", /gave no verdict/, JSON.stringify(stdout));
  }
});

function skillsWith(program: string): string {
  const skills = mkdtempSync(path.join(tmpdir(), "readiness-"));
  mkdirSync(path.dirname(readinessScript(skills)), { recursive: true });
  writeFileSync(readinessScript(skills), program);
  return skills;
}

test("the script gate runs the skill's script with --gate --host pi --cwd and reads its verdict", async () => {
  const skills = skillsWith("import json, sys\nprint(json.dumps({'ok': sys.argv[1:] == ['--gate', '--host', 'pi', '--cwd', '/work']}))\n");
  assert.equal(await scriptReadinessGate(skills)("/work"), null);
  assert.match(await scriptReadinessGate(skills)("/elsewhere") ?? "", /not ready/);
});

test("a missing interpreter or a crashing script refuses", async () => {
  const skills = skillsWith("raise SystemExit(3)\n");
  assert.match(await scriptReadinessGate(skills, "/nonexistent/python3")("/work") ?? "", /could not run \(\/nonexistent\/python3 was not found\)/);
  assert.match(await scriptReadinessGate(skills)("/work") ?? "", /could not run/);
});

// The readiness gate's verdict reading (ADR-0075): only an exactly shaped `ok: true` verdict lets /empirica start.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import * as path from "node:path";

import { READINESS_ADVICE, readinessOf, readinessScript, scriptReadinessGate } from "../src/readiness-gate.ts";

const check = (id: string, status: string, detail: string) => ({ id, status, detail, fix: "" });
const verdict = (fields: Record<string, unknown> = {}) =>
  JSON.stringify({ ok: true, reused: false, failed: [], warnings: [], ...fields });

test("an ok verdict is ready and carries its warnings; a failed one names up to three checks and the skill", () => {
  assert.deepEqual(readinessOf(verdict()), { refusal: null, warnings: [] });
  assert.deepEqual(readinessOf("log line\n" + verdict({ warnings: [check("auditor", "WARN", "fable")] }) + "\n"),
    { refusal: null, warnings: ["auditor: fable"] }, "the last line is the verdict");
  const failed = [1, 2, 3, 4].map((n) => check(`c${n}`, "FAIL", `d${n}`));
  assert.equal(readinessOf(verdict({ ok: false, failed })).refusal,
    `this machine is not ready (c1: d1; c2: d2; c3: d3). ${READINESS_ADVICE}`);
});

test("no verdict, or one not exactly shaped, refuses", () => {
  const malformed = ["", "not json", "[true]", "null", verdict({ ok: "yes" }), verdict({ granted: true }),
    JSON.stringify({ ok: true, failed: [], warnings: [] }), verdict({ failed: "x" }), verdict({ warnings: [{ id: "x" }] }),
    verdict({ ok: false }), verdict({ failed: [check("x", "FAIL", "no")] })];
  for (const stdout of malformed) {
    assert.match(readinessOf(stdout).refusal ?? "", /gave no verdict/, JSON.stringify(stdout));
  }
});

function skillsWith(program: string): string {
  const skills = mkdtempSync(path.join(tmpdir(), "readiness-"));
  mkdirSync(path.dirname(readinessScript(skills)), { recursive: true });
  writeFileSync(readinessScript(skills), program);
  return skills;
}

test("the script gate runs the skill's script with --gate --host pi --cwd and reads its verdict", async () => {
  const skills = skillsWith("import json, sys\nok = sys.argv[1:] == ['--gate', '--host', 'pi', '--cwd', '/work']\n"
    + "print(json.dumps({'ok': ok, 'reused': False, 'warnings': [], 'failed': [] if ok else [{'id': 'a', 'status': 'FAIL', 'detail': 'b', 'fix': ''}]}))\n");
  assert.equal((await scriptReadinessGate(skills)("/work")).refusal, null);
  assert.match((await scriptReadinessGate(skills)("/elsewhere")).refusal ?? "", /not ready \(a: b\)/);
});

test("a missing interpreter or a crashing script refuses", async () => {
  const skills = skillsWith("raise SystemExit(3)\n");
  assert.match((await scriptReadinessGate(skills, "/nonexistent/python3")("/work")).refusal ?? "", /could not run \(\/nonexistent\/python3 was not found\)/);
  assert.match((await scriptReadinessGate(skills)("/work")).refusal ?? "", /could not run/);
});
